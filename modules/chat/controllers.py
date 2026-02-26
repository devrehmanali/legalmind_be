"""Chat Streaming Controller - SSE endpoints for streaming chat and document status."""

import json
import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from modules.documents.rag_service import RAGService
from services.llm_service import LLMService


class ChatStreamController:
    """Controller for streaming chat operations using SSE."""

    def __init__(self, db: AsyncSession, llm_service: Optional[LLMService] = None):
        """Initialize chat stream controller.

        Args:
            db: Database session
            llm_service: LLM service instance (defaults to new one)
        """
        self.db = db
        self.llm_service = llm_service or LLMService()
        self.rag_service = RAGService(api_key=settings.mistral_api_key)

    async def stream_chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        document_ids: Optional[List[int]] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        user_id: Optional[int] = None,
        request_id: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream chat response using SSE.

        Args:
            message: User's chat message
            session_id: Chat session ID (optional, will be generated)
            document_ids: List of document IDs to include in RAG search
            conversation_history: Previous messages for context
            user_id: Current user ID for access control
            request_id: Request ID for logging

        Yields:
            SSE formatted strings
        """
        session_id = session_id or str(uuid.uuid4())
        accumulated_text = ""

        try:
            # Log request
            logger.info(
                f"Chat stream: session={session_id}, user={user_id}, "
                f"docs={document_ids}, req={request_id}"
            )

            # RAG search for citations
            logger.debug("Performing RAG search...")
            rag_results = await self.rag_service.search(
                query=message,
                top_k=5,
                user_id=user_id,
                document_id=document_ids[0] if document_ids else None,
            )

            citations = rag_results.get("citations", [])
            context = rag_results.get("context", "")

            logger.debug(f"RAG returned {len(citations)} citations")

            # Send metadata event
            yield f'data: {json.dumps({"type": "metadata", "sessionId": session_id})}\n\n'

            # Send citations as events
            for citation in citations:
                yield f'data: {json.dumps({"type": "citation", "data": citation})}\n\n'

            # Stream LLM tokens
            logger.debug("Starting LLM stream...")
            async for llm_event in self.llm_service.stream_text(
                prompt=message,
                conversation_history=conversation_history,
            ):
                event_type = llm_event.get("type")

                if event_type == "token":
                    token = llm_event.get("token", "")
                    accumulated_text += token
                    yield f'data: {json.dumps({"type": "token", "text": token})}\n\n'

                elif event_type == "completion":
                    logger.info(f"Chat stream completed: {len(accumulated_text)} chars")
                    yield f'data: {json.dumps({"type": "done", "text": accumulated_text})}\n\n'
                    return

                elif event_type == "error":
                    error = llm_event.get("error", "Unknown error")
                    logger.error(f"LLM streaming error: {error}")
                    yield f'data: {json.dumps({"type": "error", "message": error})}\n\n'
                    return

            logger.warning("LLM stream ended unexpectedly")
            yield f'data: {json.dumps({"type": "done", "text": accumulated_text})}\n\n'

        except Exception as e:
            logger.error(f"Chat stream error: {e}", exc_info=True)
            yield f'data: {json.dumps({"type": "error", "message": str(e)})}\n\n'

    async def stream_regenerate(
        self,
        session_id: str,
        message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        user_id: Optional[int] = None,
        request_id: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """Regenerate response for a chat message using SSE.

        Args:
            session_id: Chat session ID
            message: Original message to regenerate for
            conversation_history: Conversation history (excluding last assistant message)
            user_id: Current user ID for access control
            request_id: Request ID for logging

        Yields:
            SSE formatted strings
        """
        accumulated_text = ""

        try:
            logger.info(
                f"Chat regenerate: session={session_id}, user={user_id}, req={request_id}"
            )

            # RAG search for citations
            rag_results = await self.rag_service.search(
                query=message,
                top_k=5,
                user_id=user_id,
            )

            citations = rag_results.get("citations", [])

            # Send metadata
            yield f'data: {json.dumps({"type": "metadata", "sessionId": session_id})}\n\n'

            # Send citations
            for citation in citations:
                yield f'data: {json.dumps({"type": "citation", "data": citation})}\n\n'

            # Stream LLM tokens
            async for llm_event in self.llm_service.stream_text(
                prompt=message,
                conversation_history=conversation_history,
            ):
                event_type = llm_event.get("type")

                if event_type == "token":
                    token = llm_event.get("token", "")
                    accumulated_text += token
                    yield f'data: {json.dumps({"type": "token", "text": token})}\n\n'

                elif event_type == "completion":
                    logger.info(f"Regenerate completed: {len(accumulated_text)} chars")
                    yield f'data: {json.dumps({"type": "done", "text": accumulated_text})}\n\n'
                    return

                elif event_type == "error":
                    error = llm_event.get("error", "Unknown error")
                    logger.error(f"Regenerate error: {error}")
                    yield f'data: {json.dumps({"type": "error", "message": error})}\n\n'
                    return

            yield f'data: {json.dumps({"type": "done", "text": accumulated_text})}\n\n'

        except Exception as e:
            logger.error(f"Chat regenerate error: {e}", exc_info=True)
            yield f'data: {json.dumps({"type": "error", "message": str(e)})}\n\n'
