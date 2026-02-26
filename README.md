# Islamic AI Backend (FastAPI)

FastAPI backend that integrates with the islamic_ai-main system to provide:

- Quran Tafsir analysis
- Hadith research
- Simple and Deep research modes
- REST API for frontend integration

## Setup

1. **Install dependencies using Poetry:**

```bash
poetry install
```

2. **Configure environment:**

```bash
cp .env.example .env
# Edit .env and add your API keys
```

3. **Configure Anthropic API:**

```bash
# In .env file:
ANTHROPIC_API_KEY=your_anthropic_api_key_here
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929
```

Get your API key from: <https://console.anthropic.com/>

4. **Run the server:**

```bash
# Development with Poetry
poetry run python main.py

# Or with uvicorn via Poetry
poetry run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

5. **Access API documentation:**

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>

## Code Quality & Pre-commit Hooks

### Setup Pre-commit Hooks

Pre-commit hooks automatically run code quality checks before each commit, mirroring the CI/CD pipeline:

```bash
# Install pre-commit (if not already installed)
pip install pre-commit

# Install git hooks
pre-commit install

# Run hooks manually on all files
pre-commit run --all-files
```

### Pre-commit Checks

The project uses the following automated checks:

- **Ruff Linting**: Python code linting with auto-fixes enabled
- **Ruff Format**: Code formatting to ensure consistent style
- **Python AST**: Validates Python syntax
- **YAML Check**: Validates YAML files
- **Trailing Whitespace**: Removes trailing whitespace
- **End of File Fixer**: Ensures files end with a newline
- **Merge Conflict Check**: Detects unresolved merge conflicts
- **Large Files Check**: Prevents files >1MB from being committed
- **JSON Validation**: Validates JSON syntax
- **Poetry Check**: Validates poetry.lock consistency

### Manual Code Quality Checks

```bash
# Check code with Ruff (linting)
poetry run ruff check .

# Auto-fix linting issues
poetry run ruff check . --fix

# Check code formatting
poetry run ruff format --check .

# Auto-format code
poetry run ruff format .

# Run all checks (lint + format)
poetry run ruff check . && poetry run ruff format --check .
```

## API Endpoints

### Health Check

```
GET /health
```

Returns the health status and service availability.

### Chat (Main Endpoint)

```
POST /api/chat
{
  "message": "What does Islam teach about patience?",
  "mode": "simple",  // or "deep"
  "conversationId": "optional-uuid",
  "history": []
}
```

### Quran Tafsir

```
POST /api/quran
{
  "query": "Explain Ayatul Kursi",
  "surah": 2,
  "ayah": 255,
  "scholars": ["ibn_kathir", "al_tabari"]
}
```

### Hadith Search

```
POST /api/hadith
{
  "query": "teachings about patience",
  "narrator": "Abu Huraira",
  "topic": "patience"
}
```

### Get Available Modes

```
GET /api/modes
```

### Get Available Scholars

```
GET /api/scholars
```

## Modes

### Simple Mode (30-60 seconds)

- Fast responses
- Minimal tool calls
- Concise answers
- Best for quick lookups

### Deep Mode (1-3 minutes)

- Comprehensive research
- Multi-step planning
- Cross-referencing
- Multi-scholar analysis
- Best for complex topics

## Environment Variables

### Required

- `ANTHROPIC_API_KEY`: Your Anthropic API key (get from <https://console.anthropic.com/>)
- `MISTRAL_API_KEY`: Required for text embeddings (get from <https://console.mistral.ai/>)

### Anthropic API Configuration

- `ANTHROPIC_MODEL`: Claude model to use (default: claude-sonnet-4-5-20250929)
  - Available models:
    - `claude-sonnet-4-5-20250929` (recommended - balanced performance)
    - `claude-opus-4-5-20251101` (highest intelligence)
    - `claude-haiku-4-5-20251001` (fastest)

### Qdrant Vector Database

- `QDRANT_HOST`: Qdrant server host (default: localhost)
- `QDRANT_PORT`: Qdrant server port (default: 6333)

### Server Settings

- `HOST`: Server host (default: 0.0.0.0)
- `PORT`: Server port (default: 8000)

## Integration with islamic_ai-main

The backend automatically initializes:

- Simple and Deep agents using Anthropic's Claude models
- Quran Tafsir client with multi-scholar support
- Hadith client for hadith research
- Vector search via Qdrant

## CORS

Configured to allow requests from:

- <http://localhost:3000>
- <http://localhost:3001>

Add more origins in `main.py` as needed.
