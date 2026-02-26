"""AgentService - neutral agent orchestration for LegalMind.

This module provides a lightweight AgentService that delegates to a pluggable
client. Previously the code imported the `islamic_ai` package; that dependency
has been removed. Use `services.vercel_client.VerClient` to integrate Vercel AI
SDK or replace with another provider.
"""

from typing import Any, AsyncGenerator, List

from loguru import logger

from services.vercel_client import VerClient, get_vercel_client


class AgentService:
    """Service responsible for managing an AI client for streaming and sync calls."""

    def __init__(self, client: VerClient | None = None):
        self._client = client or get_vercel_client()
        self._initialized = False

    @property
    def initialized(self) -> bool:
        return self._initialized

    def initialize(self) -> None:
        """Initialize underlying client resources if needed."""
        try:
            if hasattr(self._client, "initialize"):
                self._client.initialize()
            self._initialized = True
            logger.info("AgentService initialized")
        except Exception as e:
            logger.error(f"Failed to initialize AgentService: {e}")
            self._initialized = False
            raise

    def get_agent(self, mode: str) -> Any:
        """Return the underlying client object (modes are provider-specific)."""
        return self._client

    def invoke_agent(self, mode: str, messages: List[dict]) -> dict:
        """Synchronous invoke; provider-specific."""
        return self._client.invoke(mode=mode, messages=messages)

    def stream_agent(self, mode: str, messages: List[dict]):
        """Synchronous generator for providers exposing streaming."""
        for chunk in self._client.stream(mode=mode, messages=messages):
            yield chunk

    async def astream_agent(self, mode: str, messages: List[dict]) -> AsyncGenerator[Any, None]:
        """Async streaming wrapper expected by streaming utilities."""
        if hasattr(self._client, "astream"):
            async for event in self._client.astream(mode=mode, messages=messages):
                yield event
            return

        # Fallback: if client only supports sync stream, run it in loop
        if hasattr(self._client, "stream"):
            for chunk in self._client.stream(mode=mode, messages=messages):
                yield chunk
            return

        # If no streaming supported, return single final message
        result = self.invoke_agent(mode, messages)
        yield {
            "event": "on_chain_end",
            "data": {"output": {"messages": result.get("messages", [])}},
        }
