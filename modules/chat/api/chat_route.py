"""Chat API routes."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import StreamingResponse
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.dependencies import AgentServiceDep, CurrentUserWithStatusCheck
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.audit.models import DocumentAccessLog
from modules.audit.service import AuditLogService
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from modules.chat.controllers import ChatStreamController
from modules.chat.schemas import ChatRegenerateRequest, ChatRequest, ChatResponse, ChatStreamRequest
from modules.chat.services.chat_service import (
    process_chat_message,
    search_documents,
    stream_chat_message,
)
from modules.documents.rag_service import RAGService
from modules.history.models.history_model import Conversation, ConversationMessage

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", response_model=SuccessResponse[ChatResponse])
async def chat(
    request: ChatRequest,
    agent_service: AgentServiceDep,
    current_user: CurrentUserWithStatusCheck,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    stream: Optional[bool] = Query(default=False, description="Enable streaming response"),
    db: AsyncSession = Depends(get_db),
):
    """
    Main chat endpoint - handles both simple and deep mode queries.
    Requires authentication and policy check.

    - **message**: User's question about legal documents and legal matters
    - **mode**: 'simple' (30-60s response) or 'deep' (comprehensive research)
    - **conversationId**: Optional ID for conversation continuity
    - **history**: Previous messages for context
    - **stream**: Enable streaming response (query parameter)
    """
    # Enforce policy check
    await enforce_policy(
        user_id=current_user.id,
        action="message",
        resource_type="chat",
        resource_id=request.conversationId,
        db=db,
        required_permission="create:message:owned",
    )

    logger.info(
        f"Chat request: user={current_user.id}, mode={request.mode}, "
        f"ip={audit.ip_address}, request_id={audit.request_id}"
    )

    # Perform RAG search to ground the response
    rag_results = await search_documents(query=request.message, user_id=current_user.id)

    # Handle streaming response
    if stream:
        return StreamingResponse(
            stream_chat_message(
                message=request.message,
                mode=request.mode,
                agent_service=agent_service,
                conversation_id=request.conversationId,
                request_id=audit.request_id,
                user_id=current_user.id,
                history=[
                    {"role": msg.role, "content": msg.content} for msg in (request.history or [])
                ],
                rag_results=rag_results,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Handle non-streaming response
    result = process_chat_message(
        message=request.message,
        mode=request.mode,
        agent_service=agent_service,
        conversation_id=request.conversationId,
        request_id=audit.request_id,
        user_id=current_user.id,
        history=[{"role": msg.role, "content": msg.content} for msg in (request.history or [])],
        rag_results=rag_results,
    )
    chat_resp = ChatResponse(
        message=result["response"],
        conversationId=result["conversation_id"],
        mode=result["mode"],
        sources=result["sources"],
    )
    return SuccessResponse(data=chat_resp, requestId=audit.request_id)


@router.post("/stream")
async def chat_stream(
    request: ChatStreamRequest,
    current_user: CurrentUserWithStatusCheck,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
):
    """
    Streaming chat endpoint using Server-Sent Events (SSE).

    Requires authentication and returns text tokens as they are generated.
    Includes structured citation events.

    **Request:**
    - message: User's message
    - sessionId: Optional session ID (generated if not provided)
    - documentIds: Optional document IDs to include in RAG search
    - conversationHistory: Previous messages for context

    **SSE Events:**
    - metadata: Session information
    - citation: Citation data
    - token: Individual text token
    - done: Final response text
    - error: Error message
    """
    # Enforce policy
    await enforce_policy(
        user_id=current_user.id,
        action="message",
        resource_type="chat",
        db=db,
        required_permission="create:message:owned",
    )

    logger.info(
        f"Chat stream request: user={current_user.id}, req={audit.request_id}"
    )

    controller = ChatStreamController(db=db)

    return StreamingResponse(
        controller.stream_chat(
            message=request.message,
            session_id=request.sessionId,
            document_ids=request.documentIds,
            conversation_history=request.conversationHistory,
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


@router.post("/regenerate")
async def chat_regenerate(
    request: ChatRegenerateRequest,
    current_user: CurrentUserWithStatusCheck,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
):
    """
    Regenerate chat response using Server-Sent Events (SSE).

    Generates a new response for an existing message in a session.
    Previous assistant message is not persisted.

    **Request:**
    - sessionId: Session ID for the conversation
    - message: Original message to regenerate for
    - conversationHistory: Conversation history (excluding last assistant message)

    **SSE Events:**
    - metadata: Session information
    - citation: Citation data
    - token: Individual text token
    - done: Final response text
    - error: Error message
    """
    # Enforce policy
    await enforce_policy(
        user_id=current_user.id,
        action="message",
        resource_type="chat",
        resource_id=request.sessionId,
        db=db,
        required_permission="create:message:owned",
    )

    logger.info(
        f"Chat regenerate request: user={current_user.id}, session={request.sessionId}, req={audit.request_id}"
    )

    controller = ChatStreamController(db=db)

    return StreamingResponse(
        controller.stream_regenerate(
            session_id=request.sessionId,
            message=request.message,
            conversation_history=request.conversationHistory,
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


@router.websocket("/ask")
async def websocket_ask(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
    agent_service=Depends(AgentServiceDep),
    current_user=Depends(CurrentUserWithStatusCheck),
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



@router.post("", response_model=SuccessResponse[ChatResponse])
async def chat(
    request: ChatRequest,
    agent_service: AgentServiceDep,
    current_user: CurrentUserWithStatusCheck,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    stream: Optional[bool] = Query(default=False, description="Enable streaming response"),
    db: AsyncSession = Depends(get_db),
):
    """
    Main chat endpoint - handles both simple and deep mode queries.
    Requires authentication and policy check.

    - **message**: User's question about legal documents and legal matters
    - **mode**: 'simple' (30-60s response) or 'deep' (comprehensive research)
    - **conversationId**: Optional ID for conversation continuity
    - **history**: Previous messages for context
    - **stream**: Enable streaming response (query parameter)
    """
    # Enforce policy check
    await enforce_policy(
        user_id=current_user.id,
        action="message",
        resource_type="chat",
        resource_id=request.conversationId,
        db=db,
        required_permission="create:message:owned",
    )

    logger.info(
        f"Chat request: user={current_user.id}, mode={request.mode}, "
        f"ip={audit.ip_address}, request_id={audit.request_id}"
    )

    # Perform RAG search to ground the response
    rag_results = await search_documents(query=request.message, user_id=current_user.id)

    # Handle streaming response
    if stream:
        return StreamingResponse(
            stream_chat_message(
                message=request.message,
                mode=request.mode,
                agent_service=agent_service,
                conversation_id=request.conversationId,
                request_id=audit.request_id,
                user_id=current_user.id,
                history=[
                    {"role": msg.role, "content": msg.content} for msg in (request.history or [])
                ],
                rag_results=rag_results,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Handle non-streaming response
    result = process_chat_message(
        message=request.message,
        mode=request.mode,
        agent_service=agent_service,
        conversation_id=request.conversationId,
        request_id=audit.request_id,
        user_id=current_user.id,
        history=[{"role": msg.role, "content": msg.content} for msg in (request.history or [])],
        rag_results=rag_results,
    )
    chat_resp = ChatResponse(
        message=result["response"],
        conversationId=result["conversation_id"],
        mode=result["mode"],
        sources=result["sources"],
    )
    return SuccessResponse(data=chat_resp, requestId=audit.request_id)


@router.websocket("/ask")
async def websocket_ask(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
    agent_service=Depends(AgentServiceDep),
    current_user=Depends(CurrentUserWithStatusCheck),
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
