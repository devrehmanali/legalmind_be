"""
Vercel AI client wrapper using Anthropic Claude.

This module provides a wrapper class `VerClient` that integrates with the Anthropic API
to provide streaming chat completions compatible with the Vercel AI SDK pattern.

The wrapper API:
- `invoke(mode, messages) -> dict` : synchronous call returning a dict with `messages`.
- `stream(mode, messages) -> Iterator[dict]` : synchronous iterator of chunks/events.
- `astream(mode, messages) -> AsyncIterator[dict]` : async iterator for token-level streaming.
"""

from typing import Any, AsyncGenerator, Dict, Iterator, List

from anthropic import Anthropic, AsyncAnthropic
from loguru import logger

from core.config import settings


class SimpleMessage:
    """Simple message wrapper for compatibility with streaming utilities."""

    def __init__(self, content: str):
        self.content = content


class VerClient:
    """Vercel-like AI client wrapper for Anthropic Claude."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or settings.anthropic_api_key
        self.model = model or settings.anthropic_model
        self._client = None
        self._async_client = None
        self._initialized = False

    def initialize(self) -> None:
        """Initialize the Anthropic clients."""
        try:
            if not self.api_key:
                raise ValueError("ANTHROPIC_API_KEY not set in environment")
            self._client = Anthropic(api_key=self.api_key)
            self._async_client = AsyncAnthropic(api_key=self.api_key)
            self._initialized = True
            logger.info(f"VerClient initialized with model: {self.model}")
        except Exception as e:
            logger.error(f"Failed to initialize VerClient: {e}")
            self._initialized = False
            raise

    def _ensure_initialized(self) -> None:
        """Ensure client is initialized before use."""
        if not self._initialized:
            self.initialize()

    def invoke(self, mode: str, messages: List[Dict]) -> Dict:
        """Synchronous call to Claude with full response.

        Returns a dict with a `messages` key containing the response.
        """
        self._ensure_initialized()
        logger.debug(f"VerClient.invoke(mode={mode}) called with {len(messages)} messages")

        try:
            # Filter out system messages for the API call, keep them if mixed
            filtered_messages = [m for m in messages if m.get("role") != "system"]

            response = self._client.messages.create(
                model=self.model,
                max_tokens=4096,
                messages=filtered_messages,
            )

            # Extract text from response
            content = ""
            for block in response.content:
                if hasattr(block, "text"):
                    content += block.text

            # Return in expected format
            return {
                "messages": [SimpleMessage(content)],
                "stop_reason": response.stop_reason,
                "usage": {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                },
            }

        except Exception as e:
            logger.error(f"VerClient.invoke failed: {e}")
            return {"messages": [SimpleMessage("")], "error": str(e)}

    def stream(self, mode: str, messages: List[Dict]) -> Iterator[Dict]:
        """Synchronous streaming generator.

        Yields events in format compatible with streaming utilities.
        """
        self._ensure_initialized()
        logger.debug("VerClient.stream called")

        try:
            filtered_messages = [m for m in messages if m.get("role") != "system"]

            with self._client.messages.stream(
                model=self.model,
                max_tokens=4096,
                messages=filtered_messages,
            ) as stream:
                accumulated_text = ""

                for event in stream:
                    # Handle content block delta (token streaming)
                    if hasattr(event, "delta") and hasattr(event.delta, "text"):
                        token = event.delta.text
                        accumulated_text += token
                        yield {
                            "event": "on_chat_model_stream",
                            "data": {"chunk": token},
                        }

                # Yield final message
                yield {
                    "event": "on_chain_end",
                    "data": {
                        "output": {"messages": [SimpleMessage(accumulated_text)]},
                    },
                }

        except Exception as e:
            logger.error(f"VerClient.stream failed: {e}")
            yield {
                "event": "error",
                "data": {"message": str(e)},
            }

    async def astream(self, mode: str, messages: List[Dict]) -> AsyncGenerator[Dict, None]:
        """Async streaming generator for token-level streaming.

        Yields events in format compatible with streaming utilities.
        """
        self._ensure_initialized()
        logger.debug("VerClient.astream called")

        try:
            filtered_messages = [m for m in messages if m.get("role") != "system"]

            accumulated_text = ""
            async with self._async_client.messages.stream(
                model=self.model,
                max_tokens=4096,
                messages=filtered_messages,
            ) as stream:
                async for event in stream:
                    # Handle content block delta (token streaming)
                    if hasattr(event, "delta") and hasattr(event.delta, "text"):
                        token = event.delta.text
                        accumulated_text += token
                        yield {
                            "event": "on_chat_model_stream",
                            "data": {"chunk": token},
                        }

                # Yield final message
                yield {
                    "event": "on_chain_end",
                    "data": {
                        "output": {"messages": [SimpleMessage(accumulated_text)]},
                    },
                }

        except Exception as e:
            logger.error(f"VerClient.astream failed: {e}")
            yield {
                "event": "error",
                "data": {"message": str(e)},
            }


# Factory to get a configured client instance
def get_vercel_client(api_key: str | None = None, model: str | None = None) -> VerClient:
    """Get a configured Vercel client instance."""
    return VerClient(api_key=api_key, model=model)
