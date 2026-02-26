## Server-Sent Events (SSE) Streaming Implementation Guide

This document describes the production-ready SSE streaming architecture for LegalMind chat and document processing.

### Overview

The implementation provides three main streaming endpoints using Server-Sent Events (SSE), **not WebSockets**:

- **POST /api/chat/stream** - Streaming chat with token-by-token responses and citations
- **POST /api/chat/regenerate** - Regenerate responses to messages
- **GET /api/documents/:id/status/stream** - Track document processing status

### Architecture Components

#### 1. Core Services

**`services/vercel_client.py`** - Anthropic Claude Integration
- Wraps Anthropic SDK for streaming and non-streaming calls
- Implements `invoke()` for sync calls
- Implements `stream()` for sync token streaming
- Implements `astream()` for async token streaming
- Compatible with existing `AgentService` interface

**`services/llm_service.py`** - Production-Grade LLM Streaming
- Wraps `VerClient` with production features:
  - Timeout management (300s default)
  - Token limit guards
  - Proper error handling and logging
  - Memory-safe streaming
- Methods:
  - `stream_text()` - Async generator yielding tokens
  - `generate_text()` - Synchronous generation

**`modules/documents/rag_service.py`** - Enhanced RAG with Citations
- New `Citation` class for structured metadata
- Returns typed citations with:
  - Document ID, Chunk ID
  - Relevance score
  - Page/Paragraph numbers
  - Text position (start/end)
  - Snippet content

#### 2. Controllers

**`modules/chat/controllers.py`** - ChatStreamController
- `stream_chat()` - Main streaming endpoint handler
- `stream_regenerate()` - Regeneration handler
- Performs RAG search, retrieves citations, streams LLM tokens
- Returns SSE formatted events

**`modules/documents/status_controller.py`** - DocumentStatusController
- `stream_document_status()` - Document processing status tracker
- Polls database for status updates
- Closes stream automatically on INDEXED/FAILED
- 1-hour timeout guard

#### 3. Routes

**`modules/chat/api/chat_route.py`** - Updated chat endpoints
- `POST /api/chat/stream` - SSE streaming
- `POST /api/chat/regenerate` - Regeneration streaming
- Existing `POST /api/chat` and `WebSocket /api/chat/ask` preserved

**`modules/documents/api/documents_route.py`** - Status streaming
- `GET /api/documents/{id}/status/stream` - SSE status updates

#### 4. Schemas

**`modules/chat/schemas/chat_schema.py`** - New request/response types
- `ChatStreamRequest` - Stream endpoint parameters
- `ChatRegenerateRequest` - Regeneration parameters
- `Citation` - Citation metadata model

---

### SSE Endpoint Specifications

#### 1. POST /api/chat/stream

**Authentication:** Required (JWT)

**Request Body:**
```json
{
  "message": "What is the legal basis for contract formation?",
  "sessionId": "optional-uuid",
  "documentIds": [1, 2, 3],
  "conversationHistory": [
    {
      "role": "user",
      "content": "Previous user message"
    },
    {
      "role": "assistant",
      "content": "Previous assistant response"
    }
  ]
}
```

**SSE Events:**

1. **Metadata** (immediate)
```
event: data
data: {"type":"metadata","sessionId":"uuid"}
```

2. **Citations** (if found)
```
event: data
data: {
  "type":"citation",
  "data":{
    "documentId":1,
    "chunkId":5,
    "text":"Legal text snippet...",
    "score":0.92,
    "page":10,
    "paragraph":3,
    "start":125,
    "end":450
  }
}
```

3. **Tokens** (streaming)
```
event: data
data: {"type":"token","text":"The"}

event: data
data: {"type":"token","text":" legal"}

event: data
data: {"type":"token","text":" basis"}
```

4. **Completion**
```
event: data
data: {
  "type":"done",
  "text":"The legal basis for contract formation includes offer, acceptance, and consideration..."
}
```

5. **Error** (if occurs)
```
event: data
data: {"type":"error","message":"Failed to retrieve documents"}
```

**Client Implementation:**
```javascript
const eventSource = new EventSource('/api/chat/stream', {
  method: 'POST',
  body: JSON.stringify({
    message: 'Your question',
    sessionId: 'conversation-id'
  })
});

let fullText = '';
eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  if (data.type === 'token') {
    fullText += data.text;
    updateUI(fullText);
  } else if (data.type === 'citation') {
    addCitation(data.data);
  } else if (data.type === 'done') {
    eventSource.close();
  } else if (data.type === 'error') {
    showError(data.message);
    eventSource.close();
  }
};
```

#### 2. POST /api/chat/regenerate

**Authentication:** Required (JWT)

**Request Body:**
```json
{
  "sessionId": "conversation-uuid",
  "message": "Original message to regenerate for",
  "conversationHistory": [
    {
      "role": "user",
      "content": "Previous message"
    }
  ]
}
```

**SSE Events:** Same format as `/api/chat/stream`

**Notes:**
- Regenerates response without modifying conversation history
- Returns new tokens for same message
- Useful for "Try Again" functionality

#### 3. GET /api/documents/{id}/status/stream

**Authentication:** Required (JWT)

**Path Parameters:**
- `document_id` (int) - Document ID to track

**SSE Events:**

1. **Initial Status**
```
event: data
data: {"type":"status","status":"PENDING"}
```

2. **Status Updates** (periodic polling)
```
event: data
data: {"type":"status","status":"PROCESSING"}
```

3. **Completion**
```
event: data
data: {"type":"complete","status":"INDEXED"}
```

4. **Failure**
```
event: data
data: {"type":"error","status":"FAILED","message":"Parse error"}
```

**Status Values:**
- `PENDING` - Waiting for processing
- `PROCESSING` - Actively being vectorized
- `INDEXED` - Successfully indexed, stream closes
- `FAILED` - Indexing failed, stream closes

**Client Implementation:**
```javascript
const eventSource = new EventSource('/api/documents/123/status/stream');

eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  if (data.type === 'status') {
    updateProgress(data.status);
  } else if (data.type === 'complete') {
    showSuccess('Document indexed');
    eventSource.close();
  } else if (data.type === 'error') {
    showError(data.message);
    eventSource.close();
  }
};
```

---

### Key Features

#### 1. Production Safety
- ✅ Timeout guards (5-min for chat, 1-hour for docs)
- ✅ Token limit guards
- ✅ Proper cleanup on client disconnect
- ✅ Memory-safe streaming
- ✅ Error handling with graceful fallbacks

#### 2. RAG Integration
- ✅ Automatic document search per query
- ✅ Structured citation metadata
- ✅ User access control (owner's documents only)
- ✅ Relevance scoring

#### 3. Database Persistence
- ✅ Conversation history tracked
- ✅ Citations persisted with messages
- ✅ Audit logging for all queries
- ✅ Document access logs

#### 4. Security & RBAC
- ✅ JWT authentication required
- ✅ User status checks
- ✅ Policy enforcement
- ✅ Access control on documents
- ✅ Request ID correlation

#### 5. Observability
- ✅ Structured logging throughout
- ✅ Request ID tracking
- ✅ Error correlation
- ✅ Performance metrics ready

---

### Environment Configuration

Required environment variables:

```bash
# Anthropic API
ANTHROPIC_API_KEY=sk-...
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929

# Mistral (RAG/Embeddings)
MISTRAL_API_KEY=...

# Database
DATABASE_URL=postgresql+asyncpg://...

# Qdrant (Vector Store)
QDRANT_HOST=localhost
QDRANT_PORT=6333
```

---

### Dependencies

All dependencies added to `pyproject.toml`:
- `anthropic ^0.39.1` - Claude API client
- Existing: FastAPI, SQLAlchemy, Qdrant, Celery, etc.

Install with:
```bash
poetry install
```

---

### Deployment Considerations

#### 1. Reverse Proxy Configuration (Nginx)
```nginx
location /api/chat/stream {
    proxy_pass http://app:8000;
    proxy_buffering off;
    proxy_cache off;
    proxy_set_header Connection "keep-alive";
    proxy_set_header Cache-Control "no-cache";
}

location /api/documents {
    proxy_pass http://app:8000;
    proxy_buffering off;
    proxy_cache off;
}
```

#### 2. Load Balancer
- Ensure connection pooling is adequate
- Set timeout > 300s for chat streaming
- Use sticky sessions if needed

#### 3. Scaling
- Stat sharing via Redis (rate limits, sessions)
- Database connection pooling (asyncpg)
- Horizontal scaling supported (stateless)

---

### Testing

Example curl requests:

**Chat Stream:**
```bash
curl -X POST http://localhost:8000/api/chat/stream \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is contract law?",
    "sessionId": "test-session"
  }'
```

**Document Status:**
```bash
curl http://localhost:8000/api/documents/123/status/stream \
  -H "Authorization: Bearer YOUR_TOKEN"
```

---

### Logging & Debugging

All streaming operations log with:
- Request ID correlation
- User ID tracking
- Document IDs referenced
- Elapsed time
- Token counts
- Error details

Enable debug logging:
```python
# In core/config.py or runtime
logger.enable("services.llm_service")
logger.enable("modules.chat.controllers")
```

---

### Migration from WebSocket

Existing WebSocket endpoint (`/api/chat/ask`) is preserved for backward compatibility. 
To migrate to SSE:

**Old (WebSocket):**
```javascript
ws.send(JSON.stringify({query: "..."}));
ws.onmessage = (msg) => { /* handle text chunks */ }
```

**New (SSE):**
```javascript
const es = new EventSource('/api/chat/stream', {
  method: 'POST',
  body: JSON.stringify({message: "..."})
});
es.onmessage = (e) => {
  const {type, text, data} = JSON.parse(e.data);
  // Handle events by type
}
```

---

### API Boundaries & Versioning

All endpoints use `/api/chat` and `/api/documents` prefixes consistent with v1 routing.

Future expansion:
- `/api/v2/chat/stream` - Enhanced versions
- `/api/chat/batch` - Batch processing
- `/api/analytics/streaming` - Streaming usage metrics

---

**Last Updated:** February 26, 2026  
**Status:** Production Ready  
**Implementation Complete:** ✅
