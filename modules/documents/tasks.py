"""Document vectorization and indexing Celery tasks."""

from __future__ import annotations

import asyncio
from typing import Any

import boto3
from loguru import logger
from sqlalchemy import select, update

from celery_app import celery_app
from core.config import settings
from core.database import AsyncSessionLocal
from modules.documents import models as doc_models
from modules.documents.vectorization import DocumentChunker, QdrantVectorStore, VectorizerClient


@celery_app.task(bind=True, max_retries=3)
def vectorize_document(self: Any, document_id: int) -> dict:
    """
    Celery task that vectorizes a document and updates DB status.

    This task:
    1. Fetches document from S3
    2. Chunks the document
    3. Generates embeddings for each chunk
    4. Stores vectors in Qdrant
    5. Updates document status in database

    Args:
        document_id: ID of document to vectorize

    Returns:
        Dictionary with task result
    """

    async def _vectorize():
        """Async vectorization logic."""
        async with AsyncSessionLocal() as session:
            try:
                # Fetch document
                stmt = select(doc_models.Document).where(doc_models.Document.id == document_id)
                result = await session.execute(stmt)
                document = result.scalar_one_or_none()

                if not document:
                    raise ValueError(f"Document {document_id} not found")

                # Fetch processing job
                job_stmt = select(doc_models.ProcessingJob).where(
                    doc_models.ProcessingJob.document_id == document_id
                )
                job_result = await session.execute(job_stmt)
                job = job_result.scalar_one_or_none()

                if not job:
                    raise ValueError(f"Processing job for document {document_id} not found")

                try:
                    logger.info(
                        f"Starting vectorization for document {document_id}: {document.filename}"
                    )

                    # Update job status
                    await session.execute(
                        update(doc_models.ProcessingJob)
                        .where(doc_models.ProcessingJob.id == job.id)
                        .values(status="running", attempts=job.attempts + 1)
                    )
                    await session.commit()

                    # 1. Download from S3
                    logger.info(f"Downloading document from S3: {document.s3_key}")
                    s3_client = boto3.client(
                        "s3",
                        endpoint_url=settings.s3_endpoint_url,
                        region_name=settings.s3_region,
                    )

                    response = s3_client.get_object(Bucket=settings.s3_bucket, Key=document.s3_key)
                    file_content = response["Body"].read()

                    # Convert to text (simplified)
                    if document.content_type == "application/pdf":
                        try:
                            import PyPDF2

                            pdf_reader = PyPDF2.PdfReader(file_content)
                            text = "\n".join([page.extract_text() for page in pdf_reader.pages])
                        except ImportError:
                            logger.warning("PyPDF2 not available, using file content as-is")
                            text = file_content.decode("utf-8", errors="ignore")
                    else:
                        text = file_content.decode("utf-8", errors="ignore")

                    if not text or len(text.strip()) < 10:
                        raise ValueError("Document has no readable text")

                    logger.info(f"Document content length: {len(text)} characters")

                    # 2. Chunk document
                    logger.info("Chunking document...")
                    chunker = DocumentChunker(chunk_size=1024, overlap=200)
                    chunks = chunker.chunk_text(
                        text,
                        metadata={
                            "document_id": document_id,
                            "filename": document.filename,
                        },
                    )
                    logger.info(f"Created {len(chunks)} chunks")

                    # 3. Generate embeddings
                    logger.info("Generating embeddings...")
                    vectorizer = VectorizerClient(api_key=settings.mistral_api_key)
                    embeddings = []

                    for i, chunk in enumerate(chunks):
                        embedding = await vectorizer.embed(chunk["text"])
                        if embedding:
                            embeddings.append(embedding)
                            if (i + 1) % 10 == 0:
                                logger.debug(f"Generated {i + 1}/{len(chunks)} embeddings")
                        else:
                            # Use zero vector if embedding fails
                            embeddings.append([0.0] * 1024)

                    logger.info(f"Generated {len(embeddings)} embeddings")

                    # 4. Store in Qdrant
                    logger.info("Storing vectors in Qdrant...")
                    vector_store = QdrantVectorStore(collection_name="documents")
                    await vector_store.ensure_collection(vector_size=1024)

                    success = await vector_store.index_chunks(
                        document_id, chunks, embeddings, owner_id=document.owner_id
                    )

                    if not success:
                        raise ValueError("Failed to index chunks in Qdrant")

                    # 5. Update database status
                    logger.info("Updating document status in database...")
                    await session.execute(
                        update(doc_models.Document)
                        .where(doc_models.Document.id == document_id)
                        .values(indexing_status=doc_models.IndexingStatus.INDEXED.value)
                    )

                    await session.execute(
                        update(doc_models.ProcessingJob)
                        .where(doc_models.ProcessingJob.id == job.id)
                        .values(status="completed")
                    )

                    # Log indexing event for audit/notification purposes
                    try:
                        from modules.audit.models import DocumentAccessLog

                        log = DocumentAccessLog(
                            user_id=getattr(document, "owner_id", None),
                            document_id=document_id,
                            action_type="indexed",
                        )
                        session.add(log)
                        await session.flush()
                    except Exception:
                        logger.warning("Failed to write indexing audit log")

                    await session.commit()

                    logger.success(f"✅ Vectorization completed for document {document_id}")
                    return {
                        "status": "completed",
                        "document_id": document_id,
                        "chunks": len(chunks),
                    }

                except Exception as e:
                    logger.error(f"Vectorization failed: {e}")

                    # Update job with error
                    await session.execute(
                        update(doc_models.ProcessingJob)
                        .where(doc_models.ProcessingJob.id == job.id)
                        .values(status="failed", error=str(e))
                    )

                    await session.execute(
                        update(doc_models.Document)
                        .where(doc_models.Document.id == document_id)
                        .values(indexing_status=doc_models.IndexingStatus.FAILED.value)
                    )

                    await session.commit()
                    raise

            except Exception as e:
                logger.error(f"Database error during vectorization: {e}")
                await session.rollback()
                raise

    try:
        # Run async task in event loop
        result = asyncio.run(_vectorize())
        return result

    except Exception as exc:
        # Retry with exponential backoff
        logger.error(
            f"Vectorization task failed for document {document_id}, attempt {self.request.retries + 1}/3: {exc}"
        )
        raise self.retry(exc=exc, countdown=2**self.request.retries)
