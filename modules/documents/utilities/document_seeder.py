"""Seeders for documents and audit logs for testing/development."""

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from modules.audit.models import DocumentAccessLog
from modules.auth.utilities.seeders.base_seeder import BaseSeeder
from modules.documents.models import Document, DocumentUploadProgress


class DocumentSeeder(BaseSeeder):
    @staticmethod
    async def seed_sample_document(db: AsyncSession, owner_id: int) -> Document:
        """Create a small sample document metadata record for testing."""
        # Use upsert_single for idempotency based on filename and owner
        filename = "sample_contract.pdf"
        doc = await BaseSeeder.upsert_single(
            db=db,
            model=Document,
            unique_fields={"owner_id": owner_id, "filename": filename},
            update_fields={
                "content_type": "application/pdf",
                "size": 1024,
                "indexing_status": "pending",
            },
        )

        # Create a sample upload progress record
        await BaseSeeder.upsert_single(
            db=db,
            model=DocumentUploadProgress,
            unique_fields={"upload_id": f"seed-{doc.id}"},
            update_fields={
                "document_id": doc.id,
                "bytes_received": doc.size or 0,
                "total_bytes": doc.size or 0,
            },
        )

        # Log access
        await BaseSeeder.upsert_single(
            db=db,
            model=DocumentAccessLog,
            unique_fields={"user_id": owner_id, "document_id": doc.id, "action_type": "seeded"},
            update_fields={"ip_address": "127.0.0.1", "user_agent": "seeder"},
        )

        logger.success(f"Seeded sample document for user {owner_id}: {doc.filename}")
        return doc
