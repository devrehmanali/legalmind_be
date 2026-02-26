"""
Reusable dependency functions for extracting request metadata.

Instead of manually extracting metadata in every endpoint,
use these dependencies to inject only what you need.

Example:
    @router.post("/chat")
    async def create_chat(
        body: ChatCreateRequest,
        audit_meta: AuditMetadata = Depends(get_audit_metadata),
    ):
        # audit_meta has request_id, ip_address, user_id, etc.
        pass
"""

from fastapi import Depends, HTTPException, Request
from loguru import logger

from core.request_context import AuditableMetadata, CacheableMetadata, RequestContext
from core.security import get_current_user
from modules.auth.schemas.auth_schema import UserResponse


def get_request_context(request: Request) -> RequestContext:
    """
    Dependency to get the RequestContext.

    Returns the context populated by RequestContextMiddleware.
    This is the base for all other metadata operations.

    Raises:
        HTTPException: If context is not available (middleware wasn't set up)
    """
    if not hasattr(request.state, "context"):
        logger.error("RequestContext not found in request.state")
        raise HTTPException(
            status_code=500,
            detail="Request context not initialized. Check if middlewares are configured.",
        )
    return request.state.context


def get_audit_metadata(
    context: RequestContext = Depends(get_request_context),
) -> AuditableMetadata:
    """
    Dependency for audit logging use cases.

    Provides: request_id, ip_address, user_agent, user_id, method, path, timestamp.

    Use this when you need to log who did what from where.

    Example:
        @router.post("/resource")
        async def create_resource(
            body: ResourceCreate,
            audit: AuditableMetadata = Depends(get_audit_metadata),
        ):
            logger.info(f"Resource created by user {audit.user_id} from {audit.ip_address}")
    """
    return AuditableMetadata(
        request_id=context.request_id,
        ip_address=context.ip_address,
        user_agent=context.user_agent,
        user_id=context.user_id,
        timestamp=context.timestamp,
        method=context.method,
        path=context.path,
    )


def get_cacheable_metadata(
    context: RequestContext = Depends(get_request_context),
) -> CacheableMetadata:
    """
    Dependency for cache operations with user context.

    Provides: request_id, user_id, user_email, cached_at timestamp, ttl_seconds.

    Use this when storing/retrieving cached user data.

    Raises:
        HTTPException: If user_id is not available (requires authentication)

    Example:
        @router.get("/me/profile")
        async def get_profile(
            current_user: UserResponse = Depends(get_current_user),
            cache_meta: CacheableMetadata = Depends(get_cacheable_metadata),
        ):
            # Try cache first
            cached = await redis.get(f"profile:{cache_meta.user_id}")
    """
    if not context.user_id:
        raise HTTPException(status_code=401, detail="User information required")

    return CacheableMetadata(
        request_id=context.request_id,
        user_id=context.user_id,
        user_email=context.user_email,
    )


def get_request_metadata_dict(
    context: RequestContext = Depends(get_request_context),
) -> dict:
    """
    Dependency to get metadata as a plain dictionary.

    Use this for flexible scenarios where you need various metadata fields.

    Example:
        @router.post("/webhook")
        async def handle_webhook(
            body: dict,
            metadata: dict = Depends(get_request_metadata_dict),
        ):
            # metadata = {
            #     "request_id": "...",
            #     "ip_address": "...",
            #     "user_id": ...,
            #     ...
            # }
    """
    return context.to_dict()


# You can create more specific dependencies based on your needs:


def get_request_id(
    context: RequestContext = Depends(get_request_context),
) -> str:
    """Get just the request ID."""
    return context.request_id


def get_client_info(
    context: RequestContext = Depends(get_request_context),
) -> dict:
    """Get client identification info (IP, user agent, request ID)."""
    return {
        "request_id": context.request_id,
        "ip_address": context.ip_address,
        "user_agent": context.user_agent,
    }


def get_current_user_with_context(
    current_user: UserResponse = Depends(get_current_user),  # from core.security
    context: RequestContext = Depends(get_request_context),
) -> tuple[UserResponse, RequestContext]:
    """
    Combined dependency for endpoints that need both user and request context.

    Returns: (UserResponse, RequestContext)

    Example:
        @router.get("/me")
        async def get_me(
            user_and_context: tuple = Depends(get_current_user_with_context),
        ):
            user, context = user_and_context
            logger.info(f"User {user.id} accessed /me from {context.ip_address}")
    """
    # Populate user_id and user_email in context
    context.user_id = current_user.id
    context.user_email = current_user.email
    return (current_user, context)
