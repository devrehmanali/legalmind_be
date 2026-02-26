"""
Vercel AI client wrapper (stub).

This module provides a small wrapper class `VerClient` that acts as the integration
point for the Vercel AI SDK. It's implemented as a minimal stub so the rest of the
backend can run without the `islamic_ai` dependency. To integrate the real Vercel
SDK:

1. Install the Vercel Python SDK (or call the Vercel HTTP API):
   - If an official SDK is available, add it to `pyproject.toml` and replace the
     stub implementations below with actual SDK calls.
2. Implement `initialize()`, `invoke()`, and streaming methods to map to the
   provider's streaming API.

The wrapper API:
- `invoke(mode, messages) -> dict` : synchronous call returning a dict with `messages`.
- `stream(mode, messages) -> Iterator[dict]` : synchronous iterator of chunks/events.
- `astream(mode, messages) -> AsyncIterator[dict]` : async iterator for token-level streaming.

This file intentionally contains minimal logic to avoid runtime errors until a
Vercel SDK is integrated.
"""

from typing import AsyncGenerator, Dict, Iterator, List

from loguru import logger


class VerClient:
    """Minimal Vercel AI client stub.

    Replace methods with real Vercel SDK integration.
    """

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key
        self._initialized = False

    def initialize(self) -> None:
        # Placeholder for any client initialization
        logger.info("VerClient: initialized (stub)")
        self._initialized = True

    def invoke(self, mode: str, messages: List[Dict]) -> Dict:
        """Synchronous call.

        Return a dict with a `messages` key where each message has `content` attribute
        or similar structure expected by streaming utilities.
        """
        logger.debug(f"VerClient.invoke(mode={mode}) called with {len(messages)} messages")
        # Simple echo stub
        return {"messages": [{"content": "[vercel-stub] response"}]}

    def stream(self, mode: str, messages: List[Dict]) -> Iterator[Dict]:
        """Synchronous generator that yields chunk dicts for compatibility.

        Each chunk should be in a format consumed by `commons/streaming_utils.py`.
        """
        logger.debug("VerClient.stream called (stub)")
        # Yield a couple of content chunks then final event
        yield {"event": "on_chat_model_stream", "data": {"chunk": "Hello "}}
        yield {"event": "on_chat_model_stream", "data": {"chunk": "from VerClient stub."}}
        yield {
            "event": "on_chain_end",
            "data": {"output": {"messages": [{"content": "Hello from VerClient stub."}]}},
        }

    async def astream(self, mode: str, messages: List[Dict]) -> AsyncGenerator[Dict, None]:
        """Async generator for token-level streaming (stub)."""
        logger.debug("VerClient.astream called (stub)")
        # Simple async yielding
        yield {"event": "on_chat_model_stream", "data": {"chunk": "Hello "}}
        yield {"event": "on_chat_model_stream", "data": {"chunk": "from VerClient stub."}}
        yield {
            "event": "on_chain_end",
            "data": {"output": {"messages": [{"content": "Hello from VerClient stub."}]}},
        }


# Factory to get a configured client instance
def get_vercel_client() -> VerClient:
    # For now read API key from environment via settings if needed. Keep simple stub.
    return VerClient(api_key=None)
