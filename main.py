"""
FastAPI Backend for LegalMind - Organized Structure
Backend for legal document management, chat, and RAG-based search
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from api.v1.routes import router as v1_router
from commons.health_schema import HealthResponse
from core.config import settings
from core.exceptions.exception_handlers import (
    app_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_error_handler,
)
from core.exceptions.exceptions import AppException
from core.metrics_exporter import router as metrics_router
from core.middlewares.auth_context_middleware import AuthContextMiddleware
from core.middlewares.blocked_user_middleware import BlockedUserMiddleware
from core.middlewares.request_context_middleware import RequestContextMiddleware
from core.middlewares.security_headers_middleware import SecurityHeadersMiddleware
from core.middlewares.user_status_check_middleware import UserStatusCheckMiddleware
from services.agent_service import AgentService

try:
    from version import __version__
except ImportError:
    __version__ = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting LegalMind API...")

    # Initialize database and run migrations
    from core.database import create_tables, get_db
    from core.redis import redis_client
    from modules.auth.utilities.seeders import run_all_seeders

    try:
        # Create database tables
        logger.info("Creating database tables...")
        await create_tables()
        logger.info("✅ Database tables created")

        # Initialize Redis
        logger.info("Initializing Redis...")
        await redis_client.connect()
        logger.info("✅ Redis initialized")

        # Initialize S3 service (boto3 client)
        try:
            import boto3

            from modules.documents.service import S3Service

            s3_client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                region_name=settings.s3_region,
            )

            app.state.s3_service = S3Service(client=s3_client, bucket=settings.s3_bucket or "")
            logger.info("✅ S3 service initialized")
        except Exception as e:
            logger.warning(f"S3 service not initialized: {e}")

        # Run database seeders
        logger.info("Running database seeders...")
        async for db_session in get_db():
            admin_creds = await run_all_seeders(db_session)
            if admin_creds:
                logger.success("🎉 Admin account created!")
                logger.success(f"   Email: {admin_creds['email']}")
                if admin_creds["password"] != "*** Already exists ***":
                    logger.success(f"   Password: {admin_creds['password']}")
                    logger.warning("   ⚠️  SAVE THIS PASSWORD - It will not be shown again!")
            break
        logger.info("✅ Database seeders completed")

        # Initialize agent service
        logger.info("Initializing agent service...")
        agent_service = AgentService()
        agent_service.initialize()
        app.state.agent_service = agent_service
        app.state.agent_initialized = True

        logger.success("✅ Startup complete")

    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        app.state.agent_initialized = False
        raise

    yield

    # Shutdown
    logger.info("Shutting down LegalMind API...")

    # Close Redis connection
    await redis_client.disconnect()
    logger.info("✅ Redis connection closed")


# Initialize FastAPI
app = FastAPI(
    title=settings.app_name,
    description="AI-powered legal assistant backend for document search and chat",
    version=__version__,
    lifespan=lifespan,
)

# ============================================================================
# MIDDLEWARE REGISTRATION - Order matters!
# ============================================================================
# Security headers (outermost)
app.add_middleware(SecurityHeadersMiddleware)

# CORS configuration - HARDENED
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],  # Explicit methods only
    allow_headers=["Content-Type", "Authorization"],  # Explicit headers only
    max_age=600,  # Cache preflight for 10 minutes
    expose_headers=["X-Request-ID"],  # Expose request ID header
)

# Request context middleware - capture metadata early
app.add_middleware(RequestContextMiddleware)

# Auth context middleware - enrich context with authenticated user info
app.add_middleware(AuthContextMiddleware)

# User status check middleware - check approval/blocking before request processing
app.add_middleware(UserStatusCheckMiddleware)

# Blocked user middleware - legacy, kept for compatibility
app.add_middleware(BlockedUserMiddleware)


# ============================================================================
# EXCEPTION HANDLERS REGISTRATION
# ============================================================================
@app.exception_handler(AppException)
async def handle_app_exception(request, exc):
    return await app_exception_handler(request, exc)


@app.exception_handler(HTTPException)
async def handle_http_exception(request, exc):
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request, exc):
    return await validation_error_handler(request, exc)


@app.exception_handler(Exception)
async def handle_generic_exception(request, exc):
    return await generic_exception_handler(request, exc)


# Include versioned routers - URL path versioning strategy (FastAPI best practice)
app.include_router(v1_router, prefix="/api/v1")
app.include_router(metrics_router)

# ============================================================================
# Root Endpoints
# ============================================================================


@app.get("/", response_model=dict)
async def root():
    """Root endpoint - displays API versioning."""
    return {
        "message": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
        "api_versions": {
            "v1": "/api/v1",
        },
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    agent_service = getattr(app.state, "agent_service", None)
    initialized = getattr(app.state, "agent_initialized", False)

    return HealthResponse(
        status="healthy" if initialized else "initializing",
        version=settings.app_version,
        services={
            "simple_agent": agent_service.simple_agent is not None if agent_service else False,
            "deep_agent": agent_service.deep_agent is not None if agent_service else False,
            "quran_client": agent_service.quran_client is not None if agent_service else False,
            "hadith_client": agent_service.hadith_client is not None if agent_service else False,
        },
        api_versions=["v1"],
    )


@app.get("/version", response_model=dict)
async def get_version():
    """Version endpoint - returns current API version."""
    return {
        "version": settings.app_version,
        "app_name": settings.app_name,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
