"""Audit logging API routes with filtering support."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import CurrentUser
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from modules.audit.service import AuditLogService

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/logs", response_model=dict)
async def list_audit_logs(
    current_user: CurrentUser,
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[int] = Query(None, description="Filter by user ID"),
    document_id: Optional[int] = Query(None, description="Filter by document ID"),
    action_type: Optional[str] = Query(None, description="Filter by action type"),
    start_date: Optional[str] = Query(None, description="Start date (ISO 8601)"),
    end_date: Optional[str] = Query(None, description="End date (ISO 8601)"),
    db: AsyncSession = Depends(get_db),
):
    """
    List audit logs with optional filtering.

    Query Parameters:
    - limit: Number of results (max 200)
    - offset: Pagination offset
    - user_id: Filter by user ID
    - document_id: Filter by document ID
    - action_type: Filter by action type (upload, download, access, etc.)
    - start_date: Filter by start date (ISO 8601 format)
    - end_date: Filter by end date (ISO 8601 format)

    Returns audit logs visible to admin users.
    """
    # ensure caller has admin privileges via policy engine
    await enforce_policy(
        user_id=current_user.id,
        action="admin",
        resource_type="admin",
        db=db,
        required_permission="admin:access:all",
    )
    try:
        # Parse dates
        parsed_start_date = None
        parsed_end_date = None

        if start_date:
            try:
                parsed_start_date = datetime.fromisoformat(start_date)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid start_date format. Use ISO 8601 (e.g., 2024-01-01T00:00:00)",
                )

        if end_date:
            try:
                parsed_end_date = datetime.fromisoformat(end_date)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid end_date format. Use ISO 8601 (e.g., 2024-01-31T23:59:59)",
                )

        # Use audit service for querying
        service = AuditLogService(db)
        logs, total = await service.get_logs(
            limit=limit,
            offset=offset,
            user_id=user_id,
            document_id=document_id,
            action_type=action_type,
            start_date=parsed_start_date,
            end_date=parsed_end_date,
        )

        # Serialize logs
        logs_data = [
            {
                "id": log.id,
                "user_id": log.user_id,
                "document_id": log.document_id,
                "action_type": log.action_type,
                "ip_address": log.ip_address,
                "user_agent": log.user_agent,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ]

        logger.info(
            f"Admin user fetched audit logs: limit={limit}, offset={offset}, "
            f"filters: user_id={user_id}, document_id={document_id}, action_type={action_type}"
        )

        return {
            "data": logs_data,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": total,
                "pages": (total + limit - 1) // limit,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching audit logs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch audit logs",
        )
