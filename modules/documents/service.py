from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, Optional

from botocore.client import BaseClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.documents import models as doc_models
from modules.documents.tasks import vectorize_document
from fastapi import Request

logger = logging.getLogger(__name__)


class S3Service:
    """Simple S3 service wrapper for presigned urls.

    The actual boto3 client is injected by the application when creating DI.
    """

    def __init__(self, client: BaseClient, bucket: str):
        self.client = client
        self.bucket = bucket

    def create_presigned_put(
        self, key: str, content_type: Optional[str] = None, expires_in: int = 3600
    ) -> Dict[str, Any]:
        params = {"Bucket": self.bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type

        # boto3 generate_presigned_url is blocking; called from sync context in route
        url = self.client.generate_presigned_url("put_object", Params=params, ExpiresIn=expires_in)
        return {"url": url, "s3_key": key}


class DocumentService:
    def __init__(self, db: AsyncSession, s3_service: S3Service):
        self.db = db
        self.s3 = s3_service

    async def create_document_record(
        self,
        owner_id: int,
        filename: str,
        content_type: Optional[str],
        size: Optional[int],
        s3_key: Optional[str] = None,
    ) -> doc_models.Document:
        doc = doc_models.Document(
            owner_id=owner_id,
            filename=filename,
            content_type=content_type,
            size=size,
            s3_key=s3_key,
        )
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def create_upload_progress(
        self, upload_id: str, document_id: Optional[int], total_bytes: Optional[int]
    ) -> doc_models.DocumentUploadProgress:
        prog = doc_models.DocumentUploadProgress(
            upload_id=upload_id, document_id=document_id, total_bytes=total_bytes
        )
        self.db.add(prog)
        await self.db.flush()
        await self.db.refresh(prog)
        return prog

    def generate_upload_id(self) -> str:
        return str(uuid.uuid4())

    async def update_upload_progress(
        self, upload_id: str, bytes_received: int
    ) -> doc_models.DocumentUploadProgress:
        """Update bytes_received for an in-progress upload.

        Returns the updated DocumentUploadProgress record.
        """
        stmt = select(doc_models.DocumentUploadProgress).where(
            doc_models.DocumentUploadProgress.upload_id == upload_id
        )
        res = await self.db.execute(stmt)
        prog = res.scalars().first()
        if not prog:
            raise ValueError("Upload ID not found")

        prog.bytes_received = bytes_received
        await self.db.flush()
        await self.db.refresh(prog)
        return prog

    async def complete_upload(self, upload_id: str) -> doc_models.ProcessingJob:
        """Mark upload complete, set document to processing and enqueue vectorization.

        Creates a ProcessingJob and triggers Celery task.
        """
        stmt = select(doc_models.DocumentUploadProgress).where(
            doc_models.DocumentUploadProgress.upload_id == upload_id
        )
        res = await self.db.execute(stmt)
        prog = res.scalars().first()
        if not prog:
            raise ValueError("Upload ID not found")

        if not prog.document_id:
            raise ValueError("Upload is not associated with a document")

        # load document
        doc_stmt = select(doc_models.Document).where(doc_models.Document.id == prog.document_id)
        dres = await self.db.execute(doc_stmt)
        document = dres.scalars().first()
        if not document:
            raise ValueError("Associated document not found")

        # update indexing status
        document.indexing_status = doc_models.IndexingStatus.PROCESSING.value

        # create processing job
        job_id = str(uuid.uuid4())
        job = doc_models.ProcessingJob(
            job_id=job_id, document_id=document.id, task_type="vectorize", status="pending"
        )
        self.db.add(job)
        await self.db.flush()
        await self.db.refresh(job)

        # commit the changes before enqueuing (so worker can read DB state)
        await self.db.commit()

        # enqueue vectorization task
        try:
            vectorize_document.delay(document.id)
        except Exception as e:
            # If enqueue fails, mark job failed
            job.status = "failed"
            job.error = str(e)
            await self.db.commit()
            raise

        # mark job running
        job.status = "running"
        await self.db.commit()

        return job


def get_s3_service(request: Request) -> S3Service:
    """FastAPI dependency to return the configured S3Service from app.state."""
    svc = getattr(request.app.state, "s3_service", None)
    if svc is None:
        raise RuntimeError("S3 service is not configured on app.state")
    return svc
