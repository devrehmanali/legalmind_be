"""Chat API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import AgentServiceDep, CurrentUserWithStatusCheck
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from modules.chat.schemas import ChatRequest, ChatResponse
from modules.chat.services.chat_service import (
    process_chat_message,
    search_documents,
    stream_chat_message,
)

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

    - **message**: User's question about Islamic knowledge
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
