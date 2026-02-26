# Use Python 3.12 slim image
FROM python:3.12-slim

# Build arguments for versioning
ARG VERSION=dev
ARG BUILD_DATE
ARG VCS_REF

# Labels for metadata
LABEL org.opencontainers.image.title="LegalMind Backend" \
    org.opencontainers.image.description="FastAPI backend for LegalMind document and chat services" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${VCS_REF}" \
    org.opencontainers.image.vendor="LegalMind Project" \
    org.opencontainers.image.source="https://github.com/your-org/legalmind"

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
RUN pip install --no-cache-dir poetry==2.2.1

# Copy pyproject.toml and poetry.lock
COPY pyproject.toml poetry.lock ./

# Install Python dependencies with optional GitHub auth secret
RUN --mount=type=secret,id=gh_token \
    if [ -f /run/secrets/gh_token ]; then \
      GH_TOKEN=$(cat /run/secrets/gh_token) && \
      git config --global url."https://x-access-token:${GH_TOKEN}@github.com/".insteadOf "https://github.com/" ; \
    fi && \
    poetry install --no-root --no-directory

# Copy backend code
COPY . /app

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')"

# Run the application
CMD ["poetry", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
