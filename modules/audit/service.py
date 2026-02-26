"""Audit logging service with filtering and advanced queries."""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from loguru import logger
from sqlalchemy import and_, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.audit.models import DocumentAccessLog


class AuditLogService:
    """Service for audit log operations."""

    def __init__(self, db: AsyncSession):
        """Initialize audit log service."""
        self.db = db

    async def log_event(
        self,
        user_id: Optional[int],
        action_type: str,
        document_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict] = None,
    ) -> DocumentAccessLog:
        """
        Log an audit event.

        Args:
            user_id: User ID performing action
            action_type: Type of action
            document_id: Optional document ID
            ip_address: IP address of requester
            user_agent: User agent string
            details: Additional details

        Returns:
            Created audit log entry
        """
        log = DocumentAccessLog(
            user_id=user_id,
            document_id=document_id,
            action_type=action_type,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(log)
        await self.db.flush()
        await self.db.refresh(log)

        logger.info(
            f"Audit log: user={user_id}, action={action_type}, document={document_id}, ip={ip_address}"
        )

        return log

    async def log_chat_query(
        self,
        user_id: int,
        conversation_id: str,
        mode: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DocumentAccessLog:
        """
        Log chat query execution.

        Args:
            user_id: User ID
            conversation_id: Conversation ID
            mode: Chat mode (simple/deep)
            ip_address: IP address
            user_agent: User agent

        Returns:
            Created audit log
        """
        return await self.log_event(
            user_id=user_id,
            action_type="chat_query",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"conversation_id": conversation_id, "mode": mode},
        )

    async def get_logs(
        self,
        limit: int = 50,
        offset: int = 0,
        user_id: Optional[int] = None,
        document_id: Optional[int] = None,
        action_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> tuple[List[DocumentAccessLog], int]:
        """
        Get audit logs with optional filtering.

        Args:
            limit: Number of records to return
            offset: Number of records to skip
            user_id: Filter by user ID
            document_id: Filter by document ID
            action_type: Filter by action type
            start_date: Filter by start date
            end_date: Filter by end date

        Returns:
            Tuple of (logs, total_count)
        """
        filters = []

        if user_id is not None:
            filters.append(DocumentAccessLog.user_id == user_id)

        if document_id is not None:
            filters.append(DocumentAccessLog.document_id == document_id)

        if action_type is not None:
            filters.append(DocumentAccessLog.action_type == action_type)

        if start_date is not None:
            filters.append(DocumentAccessLog.created_at >= start_date)

        if end_date is not None:
            filters.append(DocumentAccessLog.created_at <= end_date)

        # Build query
        where_clause = and_(*filters) if filters else None

        # Count total
        count_stmt = select([__import__("sqlalchemy").func.count()]).select_from(DocumentAccessLog)
        if where_clause is not None:
            count_stmt = count_stmt.where(where_clause)

        total = await self.db.scalar(count_stmt)

        # Get paginated results
        stmt = (
            select(DocumentAccessLog)
            .order_by(desc(DocumentAccessLog.created_at))
            .limit(limit)
            .offset(offset)
        )

        if where_clause is not None:
            stmt = stmt.where(where_clause)

        result = await self.db.execute(stmt)
        logs = result.scalars().all()

        return logs, total

    async def get_user_activity(self, user_id: int, days: int = 7) -> List[DocumentAccessLog]:
        """
        Get user's activity logs for the past N days.

        Args:
            user_id: User ID
            days: Number of days to look back

        Returns:
            List of audit logs for the user
        """
        start_date = datetime.utcnow() - timedelta(days=days)

        logs, _ = await self.get_logs(
            limit=1000,
            user_id=user_id,
            start_date=start_date,
        )

        return logs

    async def get_document_access_logs(
        self, document_id: int, limit: int = 100
    ) -> List[DocumentAccessLog]:
        """
        Get access logs for a specific document.

        Args:
            document_id: Document ID
            limit: Max number of logs to retrieve

        Returns:
            List of audit logs for the document
        """
        logs, _ = await self.get_logs(
            limit=limit,
            document_id=document_id,
        )

        return logs

    async def cleanup_old_logs(self, days_to_keep: int = 90) -> int:
        """
        Delete audit logs older than N days.

        Args:
            days_to_keep: Number of days of logs to retain

        Returns:
            Number of logs deleted
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)

        stmt = (
            __import__("sqlalchemy")
            .delete(DocumentAccessLog)
            .where(DocumentAccessLog.created_at < cutoff_date)
        )

        result = await self.db.execute(stmt)
        await self.db.commit()

        logger.info(f"Deleted {result.rowcount} audit logs older than {days_to_keep} days")

        return result.rowcount or 0
