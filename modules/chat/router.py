from __future__ import annotations

import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.dependencies import AgentServiceDep, CurrentUser
from modules.audit.models import DocumentAccessLog
from modules.audit.service import AuditLogService
from modules.documents.rag_service import RAGService
from modules.history.models.history_model import Conversation, ConversationMessage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.websocket("/ask")
async def websocket_ask(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
    agent_service=Depends(AgentServiceDep),
    current_user=Depends(CurrentUser),
):
    """WebSocket endpoint for streaming AI responses with RAG grounding.

    The client should send a JSON payload: {"query": "...", "session_id": "optional"}
    The server streams back messages as JSON: {"text": "...", "citations": [...], "done": bool}
    """
    await websocket.accept()
    try:
        data = await websocket.receive_text()
        payload = json.loads(data)
        query = payload.get("query")
        session_id = payload.get("session_id") or str(uuid.uuid4())

        # Create conversation record
        conv = Conversation(conversation_id=session_id, user_id=current_user.id, title=query[:100])
        db.add(conv)
        await db.flush()

        # Log chat query in audit logs
        try:
            audit_service = AuditLogService(db)
            await audit_service.log_chat_query(
                user_id=current_user.id, conversation_id=conv.conversation_id, mode="simple"
            )
        except Exception:
            logger.warning("Failed to write chat query audit log")

        # Perform RAG search to ground response
        rag_service = RAGService(api_key=settings.mistral_api_key)
        rag_results = await rag_service.search(query=query, top_k=5, user_id=current_user.id)

        # Get citations from RAG
        citations = rag_results.get("citations", [])

        # Persist user message
        user_msg = ConversationMessage(conversation_id=conv.id, role="user", content=query)
        db.add(user_msg)
        await db.flush()

        # Prepare messages for the agent with RAG context
        messages = [{"role": "user", "content": query}]
        if rag_results.get("context"):
            messages[0]["content"] = (
                f"{query}\n\n[Legal Documents Retrieved]\n{rag_results['context']}"
            )

        # Stream response from agent service using astream_agent
        last_assistant_msg: Optional[ConversationMessage] = None
        accumulated_text = ""

        async for event in agent_service.astream_agent("simple", messages=messages):
            # event may be string or dict depending on agent implementation
            if isinstance(event, str):
                chunk_text = event
            elif isinstance(event, dict):
                chunk_text = event.get("text") or event.get("content") or ""
            else:
                chunk_text = str(event)

            accumulated_text += chunk_text

            await websocket.send_json({"text": chunk_text, "citations": citations, "done": False})

        # Create and persist final message
        last_assistant_msg = ConversationMessage(
            conversation_id=conv.id,
            role="assistant",
            content=accumulated_text,
            message_metadata={"citations": citations},
        )
        db.add(last_assistant_msg)
        await db.flush()

        # log document accesses if any citations were present in the conversation messages
        try:
            # collect cited document ids from the last assistant message
            cited_docs = set()
            if last_assistant_msg and last_assistant_msg.message_metadata:
                md = last_assistant_msg.message_metadata
                for c in md.get("citations") or []:
                    doc_id = c.get("document_id") or c.get("documentId")
                    if doc_id:
                        try:
                            cited_docs.add(int(doc_id))
                        except Exception:
                            continue

            for did in cited_docs:
                db.add(
                    DocumentAccessLog(user_id=current_user.id, document_id=did, action_type="query")
                )
            await db.flush()
        except Exception:
            pass

        await db.commit()

        await websocket.send_json({"text": "", "citations": citations, "done": True})

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        except Exception:
            pass
