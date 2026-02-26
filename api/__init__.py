"""API Versioning - URL path based strategy (FastAPI best practice).

Structure:
  - /api/v1/* → Current stable version
  - /api/v2/* → New features (future)
  - /api/v3/* → Future expansion (prepared)

Single FastAPI app with multiple versioned routers.
Shared services between versions to avoid duplication.
"""
