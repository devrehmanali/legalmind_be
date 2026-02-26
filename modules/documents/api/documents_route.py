"""Documents API routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.dependencies import CurrentUser
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from modules.audit.models import DocumentAccessLog
from modules.documents import models as doc_models
from modules.documents import schemas as doc_schemas
from modules.documents.rag_service import RAGService
from modules.documents.service import DocumentService, S3Service, get_s3_service
from modules.documents.validators import DocumentValidator


class UploadProgressUpdate(BaseModel):
    upload_id: str
    bytes_received: int


class UploadCompleteRequest(BaseModel):
    upload_id: str


router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/search", response_model=dict)
async def search_documents(
    current_user: CurrentUser,
    query: str = Query(..., description="Search query"),
    top_k: int = Query(5, ge=1, le=20, description="Number of results"),
    document_id: Optional[int] = Query(None, description="Filter by document_id"),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Search documents using RAG.

    Returns matching chunks with citations.
    Only searches user's own documents unless admin.
    """
    try:
        rag_service = RAGService(api_key=settings.mistral_api_key)

        # Restrict to user's documents unless admin
        user_id = current_user.id if not current_user.is_superuser else None

        result = await rag_service.search(
            query=query,
            top_k=top_k,
            user_id=user_id,
            document_id=document_id,
        )

        # Log search action
        log = DocumentAccessLog(
            user_id=current_user.id,
            document_id=document_id,
            action_type="search",
            ip_address=audit.ip_address,
            user_agent=audit.user_agent,
        )
        db.add(log)
        await db.commit()

        return result

    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail="Search failed")


@router.post("/upload", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_upload(
    current_user: CurrentUser,
    filename: str = Query(..., description="Filename for the upload"),
    content_type: str | None = Query(None),
    size: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    s3_service: S3Service = Depends(get_s3_service),
):
    """Create a presigned S3 URL for chunked upload and track progress.

    Requires permission: `create:documents:owned` (Users can upload their own documents).
    Validates file size and content type before accepting upload.
    """
    # enforce policy using engine instead of dependency
    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="documents",
        db=db,
        required_permission="create:documents:owned",
    )

    # Validate input
    is_valid, error_msg = DocumentValidator.validate_document_upload(filename, content_type, size)
    if not is_valid:
        logger.warning(f"Invalid document upload attempt: {error_msg} user={current_user.id}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)

    try:
        doc_service = DocumentService(db=db, s3_service=s3_service)

        # create local document record (indexing_status=PENDING)
        document = await doc_service.create_document_record(
            owner_id=current_user.id, filename=filename, content_type=content_type, size=size
        )

        upload_id = doc_service.generate_upload_id()
        await doc_service.create_upload_progress(
            upload_id=upload_id, document_id=document.id, total_bytes=size
        )

        # generate presigned s3 key and url
        s3_key = f"documents/{document.id}/{upload_id}/{filename}"
        presigned = s3_service.create_presigned_put(key=s3_key, content_type=content_type)

        # update document with s3_key
        document.s3_key = s3_key
        await db.flush()

        # Log upload action to document_access_log
        log = DocumentAccessLog(
            user_id=current_user.id,
            document_id=document.id,
            action_type="upload",
            ip_address=audit.ip_address,
            user_agent=audit.user_agent,
        )
        db.add(log)
        await db.flush()

        # enqueue indexing - implementation detail: enqueueing will be handled by background worker watching DB rows or explicit task triggered elsewhere
        logger.info(
            f"Upload created: doc={document.id} upload_id={upload_id} user={current_user.id}"
        )

        return {
            "upload_id": upload_id,
            "presigned_url": presigned["url"],
            "s3_key": s3_key,
            "document_id": document.id,
        }

    except Exception as e:
        logger.error(f"Failed to create upload: {e}")
        raise HTTPException(status_code=500, detail="Failed to create upload")


@router.post("/upload/progress", response_model=doc_schemas.UploadProgressOut)
async def update_progress(
    body: UploadProgressUpdate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    s3_service: S3Service = Depends(get_s3_service),
):
    """Update upload progress (bytes_received)."""
    ds = DocumentService(db=db, s3_service=s3_service)
    try:
        prog = await ds.update_upload_progress(
            upload_id=body.upload_id, bytes_received=body.bytes_received
        )
        return prog
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        logger.error(f"Failed to update progress: {e}")
        raise HTTPException(status_code=500, detail="Failed to update progress")


@router.post("/upload/complete", response_model=doc_schemas.JobOut)
async def complete_upload(
    body: UploadCompleteRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    s3_service: S3Service = Depends(get_s3_service),
):
    """Mark an upload as complete; create processing job and enqueue indexing."""
    # make sure caller may create documents
    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="documents",
        db=db,
        required_permission="create:documents:owned",
    )

    ds = DocumentService(db=db, s3_service=s3_service)
    try:
        job = await ds.complete_upload(upload_id=body.upload_id)

        # Log upload completion
        db.add(
            DocumentAccessLog(
                user_id=current_user.id,
                document_id=job.document_id,
                action_type="upload_complete",
                ip_address=audit.ip_address,
                user_agent=audit.user_agent,
            )
        )
        await db.commit()
        return job
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        logger.error(f"Failed to complete upload: {e}")
        raise HTTPException(status_code=500, detail="Failed to complete upload")


@router.get("/{document_id}/status", response_model=dict)
async def get_document_status(
    document_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Get document indexing status.

    Returns current vectorization/indexing progress for a document.
    Only document owner or admins can view.
    """
    from modules.documents import models as doc_models

    try:
        # Fetch document
        stmt = select(doc_models.Document).where(doc_models.Document.id == document_id)
        result = await db.execute(stmt)
        document = result.scalar_one_or_none()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        # verify via policy engine (owner/admin or explicit permission)
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="documents",
            resource_id=str(document_id),
            db=db,
            resource_owner_id=document.owner_id,
            required_permission="read:documents:owned",
        )

        # Fetch processing job
        job_stmt = select(doc_models.ProcessingJob).where(
            doc_models.ProcessingJob.document_id == document_id
        )
        job_result = await db.execute(job_stmt)
        job = job_result.scalar_one_or_none()

        # Log access
        log = DocumentAccessLog(
            user_id=current_user.id,
            document_id=document_id,
            action_type="status_check",
            ip_address=audit.ip_address,
            user_agent=audit.user_agent,
        )
        db.add(log)
        await db.commit()

        return {
            "document_id": document_id,
            "filename": document.filename,
            "indexing_status": document.indexing_status,
            "processing_job": {
                "job_id": job.job_id if job else None,
                "status": job.status if job else None,
                "attempts": job.attempts if job else 0,
                "error": job.error if job else None,
                "created_at": job.created_at.isoformat() if job else None,
                "updated_at": job.updated_at.isoformat() if job else None,
            }
            if job
            else None,
            "created_at": document.created_at.isoformat(),
            "updated_at": document.updated_at.isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get document status: {e}")
        raise HTTPException(status_code=500, detail="Failed to get status")


@router.get("/{document_id}/chunks/{chunk_id}", response_model=dict)
async def get_chunk_metadata(
    document_id: int,
    chunk_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Retrieve chunk metadata (start/end/text) by document and chunk id.

    Requires read permission on documents. Returns chunk payload from Qdrant.
    """
    from modules.documents.vectorization import QdrantVectorStore

    try:
        # Fetch document to validate ownership or admin
        from modules.documents import models as doc_models

        stmt = select(doc_models.Document).where(doc_models.Document.id == document_id)
        result = await db.execute(stmt)
        document = result.scalar_one_or_none()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        # make sure caller may read document
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="documents",
            resource_id=str(document_id),
            db=db,
            resource_owner_id=document.owner_id,
            required_permission="read:documents:owned",
        )

        vector_store = QdrantVectorStore(collection_name="documents")
        payload = await vector_store.get_chunk(document_id=document_id, chunk_id=chunk_id)

        if not payload:
            raise HTTPException(status_code=404, detail="Chunk not found")

        return payload

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get chunk metadata: {e}")
        raise HTTPException(status_code=500, detail="Failed to get chunk metadata")


@router.get("/{document_id}/status/stream")
async def stream_document_status(
    document_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Stream document processing status using Server-Sent Events (SSE).

    Polls the database for status updates and streams events until the document
    reaches a final state (INDEXED or FAILED).

    **Path Parameters:**
    - document_id: Document ID to track

    **SSE Events:**
    - metadata: Initial connection metadata
    - status: Current processing status (PENDING, PROCESSING, INDEXED, FAILED)
    - complete: Document indexing completed successfully
    - error: Indexing failed or access denied

    **Status Values:**
    - PENDING: Waiting to be processed
    - PROCESSING: Actively being vectorized
    - INDEXED: Successfully indexed and ready to search
    - FAILED: Indexing failed
    """
    try:
        from modules.documents.status_controller import DocumentStatusController

        # Verify document ownership
        stmt = select(doc_models.Document).where(doc_models.Document.id == document_id)
        result = await db.execute(stmt)
        document = result.scalars().first()

        if not document:
            return StreamingResponse(
                (
                    async_generator_error("Document not found")
                    async for _ in [None]
                ),
                media_type="text/event-stream",
                status_code=404,
            )

        if document.owner_id != current_user.id and not current_user.is_superuser:
            return StreamingResponse(
                (
                    async_generator_error("Access denied")
                    async for _ in [None]
                ),
                media_type="text/event-stream",
                status_code=403,
            )

        # Create controller and stream status
        controller = DocumentStatusController(db=db)

        return StreamingResponse(
            controller.stream_document_status(
                document_id=document_id,
                user_id=current_user.id,
                request_id=audit.request_id,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to stream document status: {e}")
        raise HTTPException(status_code=500, detail="Failed to stream document status")


async def async_generator_error(message: str):
    """Helper to stream error as SSE."""
    yield f'data: {{"type": "error", "message": "{message}"}}\n\n'

