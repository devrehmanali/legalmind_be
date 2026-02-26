"""LLM Service - Production-grade streaming with Vercel AI SDK integration.

Provides streaming text generation with proper token handling,
timeout management, and memory safety.
"""

import asyncio
from typing import Any, AsyncGenerator, Dict, List, Optional

from loguru import logger

from core.config import settings
from services.agent_service import AgentService


class LLMService:
    """Production-grade LLM service using AgentService + Vercel AI SDK."""

    def __init__(self, agent_service: Optional[AgentService] = None):
        """Initialize LLM service with agent service.

        Args:
            agent_service: Agent service instance (defaults to new one)
        """
        self.agent_service = agent_service or AgentService()
        self._max_tokens = 4096
        self._timeout_seconds = 300  # 5-minute timeout for streaming

    async def stream_text(
        self,
        prompt: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        abort_signal: Optional[asyncio.CancelledError] = None,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream text generation with proper token and timeout handling.

        Args:
            prompt: The user prompt/query
            conversation_history: Previous messages for context
            abort_signal: CancelledError to support early termination
            max_tokens: Maximum tokens to generate (defaults to 4096)

        Yields:
            Structured events with token data
        """
        max_tokens = max_tokens or self._max_tokens
        accumulated_content = ""

        try:
            # Build message list for agent
            messages = []

            # Add history if provided
            if conversation_history:
                for msg in conversation_history[-10:]:  # Keep last 10 messages
                    messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})

            # Add current prompt
            messages.append({"role": "user", "content": prompt})

            logger.info(f"LLM streaming: prompt_len={len(prompt)}, history={len(conversation_history or [])}")

            # Stream from agent service
            try:
                async with asyncio.timeout(self._timeout_seconds):
                    async for event in self.agent_service.astream_agent(mode="simple", messages=messages):
                        # Check for abort signal
                        if abort_signal:
                            logger.info("LLM stream aborted by client")
                            break

                        try:
                            # Extract token from event
                            if isinstance(event, dict):
                                event_type = event.get("event")

                                # Process token
                                if event_type == "on_chat_model_stream":
                                    chunk = event.get("data", {}).get("chunk")
                                    if chunk:
                                        accumulated_content += chunk
                                        # Check token limit
                                        if len(accumulated_content) > max_tokens * 4:  # Rough estimate
                                            logger.warning(
                                                f"Token limit exceeded: {len(accumulated_content)} chars"
                                            )
                                            break
                                        yield {
                                            "type": "token",
                                            "token": chunk,
                                        }

                                # Final completion
                                elif event_type == "on_chain_end":
                                    logger.debug(
                                        f"LLM stream completed: {len(accumulated_content)} chars total"
                                    )
                                    yield {
                                        "type": "completion",
                                        "text": accumulated_content,
                                        "finish_reason": "stop",
                                    }
                                    return

                        except Exception as e:
                            logger.error(f"Error processing LLM event: {e}")
                            continue

                logger.info(f"LLM stream finished: total={len(accumulated_content)} chars")

            except asyncio.TimeoutError:
                logger.warning(f"LLM streaming timeout after {self._timeout_seconds}s")
                yield {
                    "type": "error",
                    "error": "Streaming timeout",
                    "accumulated": accumulated_content,
                }
                return

        except Exception as e:
            logger.error(f"LLM streaming error: {e}")
            yield {
                "type": "error",
                "error": str(e),
                "accumulated": accumulated_content,
            }

    async def generate_text(
        self,
        prompt: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """Non-streaming text generation.

        Args:
            prompt: The user prompt/query
            conversation_history: Previous messages for context

        Returns:
            Generated text
        """
        try:
            messages = []

            if conversation_history:
                for msg in conversation_history[-10:]:
                    messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})

            messages.append({"role": "user", "content": prompt})

            logger.info(f"LLM invoke: prompt_len={len(prompt)}")

            result = self.agent_service.invoke_agent(mode="simple", messages=messages)

            if result.get("messages"):
                return result["messages"][-1].content
            else:
                return ""

        except Exception as e:
            logger.error(f"LLM invoke error: {e}")
            raise


def get_llm_service(agent_service: Optional[AgentService] = None) -> LLMService:
    """Get a configured LLM service instance.

    Args:
        agent_service: Optional agent service to use

    Returns:
        LLMService instance
    """
    return LLMService(agent_service=agent_service)
