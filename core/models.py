"""Unified models registry - imports all database models for migration support."""

# This module centralizes all SQLAlchemy model imports
# Required for Alembic to detect and manage model changes during migrations

# Auth Models
# Audit models
from modules.audit.models import DocumentAccessLog  # noqa: F401
from modules.auth.models.auth_model import User  # noqa: F401

# Document & RAG models
from modules.documents.models import (  # noqa: F401
    Document,
    DocumentUploadProgress,
    ProcessingJob,
)

# from modules.agent.models.agent_model import Agent  # noqa: F401
# History Models
from modules.history.models.history_model import (  # noqa: F401
    Conversation,
    ConversationMessage,
)

# Chat Models (placeholder - no database models)
# from modules.chat.models.chat_model import ...  # No database models

# Agent Models (placeholder - no database models)
# from modules.agent.models.agent_model import ...  # No database models

# Research Models (placeholder - no database models)
# from modules.research.models.research_model import ...  # No database models

__all__ = [
    "User",
    "Conversation",
    "ConversationMessage",
    "Document",
    "DocumentUploadProgress",
    "ProcessingJob",
    "DocumentAccessLog",
]
