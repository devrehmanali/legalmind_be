"""Chat Service - Business logic for chat operations with RAG integration."""

import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional

from loguru import logger

from commons.streaming_utils import stream_agent_response
from core.config import settings
from modules.documents.rag_service import RAGService
from services.agent_service import AgentService


async def search_documents(
    query: str,
    user_id: int,
) -> Dict[str, Any]:
    """Search documents using RAG to ground the response."""
    try:
        rag_service = RAGService(api_key=settings.mistral_api_key)
        result = await rag_service.search(query=query, top_k=5, user_id=user_id)
        return result
    except Exception as e:
        logger.error(f"RAG search failed: {e}")
        return {"citations": [], "context": "", "query": query, "error": str(e)}


def process_chat_message(
    message: str,
    mode: str,
    agent_service: AgentService,
    conversation_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    request_id: Optional[str] = None,
    user_id: Optional[int] = None,
    rag_results: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Process a chat message using the agent service with RAG context.

    Args:
        message: User's message
        mode: Agent mode ('simple' or 'deep')
        agent_service: Agent service instance
        conversation_id: Optional conversation ID
        history: Optional message history
        request_id: Request ID for correlation logging
        user_id: User ID for audit tracking
        rag_results: Results from RAG search (citations + context)
    """
    # Generate conversation ID if not provided
    conv_id = conversation_id or str(uuid.uuid4())

    # Build message history
    messages = []
    if history:
        for msg in history[-5:]:  # Keep last 5 messages for context
            messages.append({"role": msg.get("role"), "content": msg.get("content")})

    # Add current message with RAG context if available
    if rag_results and rag_results.get("context"):
        rag_context = f"\n[Documents Retrieved from Legal Database]\n{rag_results['context']}\n"
        messages.append({"role": "user", "content": f"{message}{rag_context}"})
    else:
        messages.append({"role": "user", "content": message})

    logger.info(f"Chat service processing request in {mode} mode: {message[:100]}...")
    if request_id:
        logger.debug(
            f"Request ID: {request_id}, User: {user_id}, Citations: {len(rag_results.get('citations', []))}"
        )

    # Invoke agent
    result = agent_service.invoke_agent(mode, messages)

    # Extract response
    if result.get("messages"):
        response_content = result["messages"][-1].content
    else:
        response_content = "I apologize, but I couldn't generate a response. Please try again."

    return {
        "response": response_content,
        "conversation_id": conv_id,
        "mode": mode,
        "sources": rag_results.get("citations", []) if rag_results else [],
    }


async def stream_chat_message(
    message: str,
    mode: str,
    agent_service: AgentService,
    conversation_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    request_id: Optional[str] = None,
    user_id: Optional[int] = None,
    rag_results: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[str, None]:
    """Stream a chat message response using the agent service with RAG context.

    Args:
        message: User's message
        mode: Agent mode ('simple' or 'deep')
        agent_service: Agent service instance
        conversation_id: Optional conversation ID
        history: Optional message history
        request_id: Request ID for correlation logging
        user_id: User ID for audit tracking
        rag_results: Results from RAG search (citations + context)
    """
    # Generate conversation ID if not provided
    conv_id = conversation_id or str(uuid.uuid4())

    # Build message history
    messages = []
    if history:
        for msg in history[-5:]:  # Keep last 5 messages for context
            messages.append({"role": msg.get("role"), "content": msg.get("content")})

    # Add current message with RAG context if available
    if rag_results and rag_results.get("context"):
        rag_context = f"\n[Documents Retrieved from Legal Database]\n{rag_results['context']}\n"
        messages.append({"role": "user", "content": f"{message}{rag_context}"})
    else:
        messages.append({"role": "user", "content": message})

    logger.info(f"Chat service streaming request in {mode} mode: {message[:100]}...")
    if request_id:
        logger.debug(
            f"Request ID: {request_id}, User: {user_id}, Citations: {len(rag_results.get('citations', []))}"
        )

    # Use common streaming utility with citations
    async for chunk in stream_agent_response(
        agent_service=agent_service,
        mode=mode,
        messages=messages,
        metadata={"conversationId": conv_id, "mode": mode},
        completion_data={"conversationId": conv_id},
        stream_name="chat",
        citations=rag_results.get("citations", []) if rag_results else [],
    ):
        yield chunk
