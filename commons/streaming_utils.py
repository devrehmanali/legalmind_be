"""Streaming utilities for agent responses with citation support."""

import json
from typing import Any, AsyncGenerator, Dict, List, Optional

from loguru import logger

from services.agent_service import AgentService


async def stream_agent_response(
    agent_service: AgentService,
    mode: str,
    messages: list,
    metadata: Dict[str, Any],
    completion_data: Dict[str, Any],
    stream_name: str = "agent",
    citations: Optional[List[Dict]] = None,
) -> AsyncGenerator[str, None]:
    """
    Generic streaming function for agent responses with citation support.

    Args:
        agent_service: The agent service instance
        mode: Agent mode ('simple' or 'deep')
        messages: List of messages to send to the agent
        metadata: Initial metadata to send (e.g., {'conversationId': 'xxx', 'mode': 'simple'})
        completion_data: Data to send on completion (e.g., {'conversationId': 'xxx'})
        stream_name: Name for logging purposes
        citations: Optional list of citations to include in response

    Yields:
        SSE formatted data chunks
    """
    # Send initial metadata
    yield f"data: {json.dumps({'type': 'metadata', **metadata})}\n\n"

    # Stream agent responses
    accumulated_content = ""
    chunk_count = 0

    try:
        logger.info(f"Starting {stream_name} stream with token-level streaming...")
        async for event in agent_service.astream_agent(mode, messages):
            chunk_count += 1

            try:
                # Handle different event formats
                logger.debug(f"Event {chunk_count}: type={type(event)}")

                # Try to access as tuple/named tuple (event, data) format from astream_events
                if isinstance(event, tuple) and len(event) >= 2:
                    event_type, event_data = event[0], event[1]
                    logger.debug(f"Tuple format event: {event_type}")

                    # Token streaming from chat model
                    if "chat_model" in str(event_type) and "stream" in str(event_type):
                        if isinstance(event_data, dict):
                            chunk_obj = event_data.get("chunk")
                        else:
                            chunk_obj = getattr(event_data, "chunk", None)

                        if chunk_obj:
                            # Extract text from Anthropic content block
                            token = extract_token_from_chunk(chunk_obj)
                            if token:
                                logger.debug(f"Token: {len(token)} chars")
                                accumulated_content += token
                                yield f"data: {json.dumps({'type': 'content', 'content': token})}\n\n"

                # Try to access as dictionary
                elif hasattr(event, "get"):
                    event_type = event.get("event")

                    # Token streaming from chat model
                    if event_type == "on_chat_model_stream":
                        chunk_data = event.get("data", {})
                        chunk_content = chunk_data.get("chunk")

                        if chunk_content:
                            token = extract_token_from_chunk(chunk_content)
                            if token:
                                logger.debug(f"Token: {len(token)} chars")
                                accumulated_content += token
                                yield f"data: {json.dumps({'type': 'content', 'content': token})}\n\n"

                    # Final output
                    elif event_type == "on_chain_end":
                        output = event.get("data", {}).get("output", {})
                        if "messages" in output:
                            messages_list = output["messages"]
                            if messages_list:
                                last_message = messages_list[-1]
                                if hasattr(last_message, "content"):
                                    final_content = last_message.content
                                    if not accumulated_content and final_content:
                                        logger.info(
                                            f"Complete response: {len(final_content)} chars"
                                        )
                                        yield f"data: {json.dumps({'type': 'content', 'content': final_content})}\n\n"
                                        accumulated_content = final_content

                # Fallback: try as regular message with messages key
                elif "messages" in event:
                    messages_list = event["messages"]
                    logger.debug(f"Dict format: {len(messages_list)} messages")
                    if messages_list and len(messages_list) > 0:
                        last_message = messages_list[-1]
                        if hasattr(last_message, "content"):
                            content = last_message.content
                            if content and len(content) > len(accumulated_content):
                                new_content = content[len(accumulated_content) :]
                                accumulated_content = content
                                logger.debug(f"New content: {len(new_content)} chars")
                                yield f"data: {json.dumps({'type': 'content', 'content': new_content})}\n\n"

            except Exception as chunk_error:
                logger.warning(f"Error processing event {chunk_count}: {chunk_error}")
                continue

        logger.info(
            f"{stream_name.capitalize()} stream completed. Total events: {chunk_count}, final content length: {len(accumulated_content)}"
        )

        # Send completion message with structured response including citations
        completion_payload = {
            "type": "done",
            "text": accumulated_content,
            "citations": citations or [],
            **completion_data,
        }
        yield f"data: {json.dumps(completion_payload)}\n\n"

    except Exception as e:
        logger.error(f"Error during {stream_name} streaming: {e}", exc_info=True)
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"


def extract_token_from_chunk(chunk_obj: Any) -> str:
    """
    Extract token text from Anthropic content block.

    Handles:
    - ContentBlock objects with content attribute
    - AIMessage objects with content list
    - Plain strings

    Args:
        chunk_obj: The chunk object to extract text from

    Returns:
        Extracted text string
    """
    if chunk_obj is None:
        return ""

    # If it's a string, return as-is
    if isinstance(chunk_obj, str):
        return chunk_obj

    # If it's a list (Anthropic content blocks)
    if isinstance(chunk_obj, list):
        text_parts = []
        for block in chunk_obj:
            if isinstance(block, dict):
                # Extract text from content block dict
                if block.get("type") == "text" and "text" in block:
                    text_parts.append(block["text"])
            elif hasattr(block, "text"):
                text_parts.append(block.text)
        return "".join(text_parts)

    # If it has a content attribute (could be list or string)
    if hasattr(chunk_obj, "content"):
        content = chunk_obj.content
        if isinstance(content, list):
            return extract_token_from_chunk(content)
        elif isinstance(content, str):
            return content

    # If it has a text attribute
    if hasattr(chunk_obj, "text"):
        return chunk_obj.text

    # Otherwise convert to string
    return str(chunk_obj) if chunk_obj else ""
