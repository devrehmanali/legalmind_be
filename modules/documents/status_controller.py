"""Document Status Stream Controller - SSE endpoint for document processing status."""

import json
import asyncio
from typing import AsyncGenerator, Optional

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.documents import models as doc_models


class DocumentStatusController:
    """Controller for streaming document processing status using SSE."""

    def __init__(self, db: AsyncSession):
        """Initialize document status controller.

        Args:
            db: Database session
        """
        self.db = db
        self._poll_interval = 1  # Poll every 1 second
        self._max_wait_time = 3600  # 1 hour max wait

    async def stream_document_status(
        self,
        document_id: int,
        user_id: int,
        request_id: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream document processing status using SSE.

        Polls the database for status updates and streams events.
        Closes automatically when status reaches INDEXED or FAILED.

        Args:
            document_id: Document ID to track
            user_id: Current user ID for access control
            request_id: Request ID for logging

        Yields:
            SSE formatted strings
        """
        elapsed_time = 0

        try:
            logger.info(
                f"Document status stream: doc={document_id}, user={user_id}, req={request_id}"
            )

            # Verify user has access to document
            stmt = select(doc_models.Document).where(
                doc_models.Document.id == document_id,
                doc_models.Document.owner_id == user_id,
            )
            result = await self.db.execute(stmt)
            document = result.scalars().first()

            if not document:
                logger.warning(f"Document {document_id} not found or access denied for user {user_id}")
                yield f'data: {json.dumps({"type": "error", "status": "FORBIDDEN"})}\n\n'
                return

            # Initial status
            logger.debug(f"Document initial status: {document.indexing_status}")
            yield f'data: {json.dumps({"type": "status", "status": document.indexing_status})}\n\n'

            # If already indexed/failed, close immediately
            if document.indexing_status in ["INDEXED", "FAILED"]:
                logger.info(f"Document already in final state: {document.indexing_status}")
                return

            # Poll for status updates
            while elapsed_time < self._max_wait_time:
                await asyncio.sleep(self._poll_interval)
                elapsed_time += self._poll_interval

                # Refresh document status
                await self.db.refresh(document)
                current_status = document.indexing_status

                logger.debug(f"Document status check: {current_status} (elapsed: {elapsed_time}s)")

                # Stream status update
                yield f'data: {json.dumps({"type": "status", "status": current_status})}\n\n'

                # Check for completion
                if current_status == "INDEXED":
                    logger.info(f"Document indexing complete: {document_id}")
                    yield f'data: {json.dumps({"type": "complete", "status": "INDEXED"})}\n\n'
                    return

                elif current_status == "FAILED":
                    logger.warning(f"Document indexing failed: {document_id}")
                    error_msg = getattr(document, "error_message", "Unknown error")
                    yield f'data: {json.dumps({"type": "error", "status": "FAILED", "message": error_msg})}\n\n'
                    return

            # Timeout
            logger.warning(f"Document status stream timeout: {document_id}")
            yield f'data: {json.dumps({"type": "error", "status": "TIMEOUT"})}\n\n'

        except Exception as e:
            logger.error(f"Document status stream error: {e}", exc_info=True)
            yield f'data: {json.dumps({"type": "error", "message": str(e)})}\n\n'
