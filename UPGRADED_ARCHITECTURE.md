# Database Migrations & Architecture Guide

## Architecture Overview

```
┌─────────────────────────────────────────┐
│        Core Configuration Layer         │
├─────────────────────────────────────────┤
│ core/config.py    → Database URL & keys │
│ core/database.py  → SQLAlchemy setup    │
│ core/models.py    → Unified registry    │
└─────────────────────────────────────────┘
              ▼
┌─────────────────────────────────────────┐
│      Module Layer (Models)              │
├─────────────────────────────────────────┤
│ auth/models       → User                │
│ history/models    → Conversation, Msg   │
│ chat/models       → Pydantic only       │
│ agent/models      → Pydantic only       │
│ research/models   → Pydantic only       │
└─────────────────────────────────────────┘
              ▼
┌─────────────────────────────────────────┐
│      Alembic Migration Layer            │
├─────────────────────────────────────────┤
│ alembic/env.py    → Reads models        │
│ versions/         → Migration files     │
└─────────────────────────────────────────┘
              ▼
┌─────────────────────────────────────────┐
│       PostgreSQL Database               │
├─────────────────────────────────────────┤
│ users, conversations, conversation_msg  │
└─────────────────────────────────────────┘
```

## Database Models

### Active Models (3)

**User** (modules.auth.models)
- id (PK) | email (UNIQUE) | full_name | hashed_password
- is_active | is_superuser | created_at | updated_at

**Conversation** (modules.history.models)
- id (PK) | conversation_id (UNIQUE) | user_id (FK) | title
- created_at | updated_at | messages (Relationship)

**ConversationMessage** (modules.history.models)
- id (PK) | conversation_id (FK) | role | content
- timestamp | message_metadata (JSON) | conversation (Relationship)

### Model Relationships

```
users (1) ──────────┐
                    │ (Many)
                    ▼
            conversations (1) ──────────┐
                                        │ (Many)
                                        ▼
                        conversation_messages
```

### Non-Database Modules
- **chat** - Pydantic schemas only
- **agent** - Pydantic schemas only
- **research** - Pydantic schemas only

## How It Works

### 1. Unified Models Registry (`core/models.py`)
Centralized location importing all database models:
```python
from modules.auth.models.auth_model import User
from modules.history.models.history_model import Conversation, ConversationMessage
__all__ = ["User", "Conversation", "ConversationMessage"]
```

**Why:** Alembic needs all models imported to detect schema changes reliably.

### 2. Alembic Configuration (`alembic/env.py`)
Alembic reads the unified registry:
```python
import core.models  # Imports all models
target_metadata = Base.metadata  # All tables registered
```

### 3. Migration Workflow

```
Modify Model (modules/X/models/X_model.py)
         ▼
Register in core/models.py
         ▼
Generate Migration: alembic revision --autogenerate -m "msg"
         ▼
Review generated file (alembic/versions/xxxxx_*.py)
         ▼
Test: alembic upgrade head → alembic downgrade -1
         ▼
Commit & Deploy: alembic upgrade head
```

## Common Commands

```bash
# Apply all pending migrations
alembic upgrade head

# Create migration after model change
alembic revision --autogenerate -m "description"

# Rollback one migration
alembic downgrade -1

# View migration history
alembic history --verbose

# Check current state
alembic current

# Check database connection
python manage_migrations.py check
```

## Adding New Database Models

### Step 1: Create Model
Create `modules/feature/models/feature_model.py`:
```python
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from datetime import datetime, timezone
from core.database import Base

class Feature(Base):
    __tablename__ = "features"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
```

### Step 2: Register in Core
Update `core/models.py`:
```python
from modules.feature.models.feature_model import Feature  # noqa: F401
__all__ = ["User", "Conversation", "ConversationMessage", "Feature"]
```

### Step 3: Generate Migration
```bash
alembic revision --autogenerate -m "Add Feature model"
```

### Step 4: Test & Apply
```bash
alembic upgrade head           # Apply
alembic downgrade -1           # Test rollback
alembic upgrade head           # Re-apply
```

### Step 5: Commit
```bash
git add core/models.py alembic/versions/xxxxx_add_feature_model.py
git commit -m "Add Feature model with migration"
```

## Migration History

```
Rev: 30486638b66e (HEAD)
├── Description: Add authentication and history tables
├── Date: 2026-01-08 19:04:33.760917
└── Status: Applied ✅
```

## Key Files

| File | Purpose |
|------|---------|
| `core/models.py` | Unified models registry (NEW) |
| `core/database.py` | Database setup + session management |
| `core/config.py` | Pydantic settings with validation |
| `alembic/env.py` | Alembic migration environment |
| `alembic/versions/` | Migration files |
| `manage_migrations.py` | Utility script for common tasks |

## Utility Script: manage_migrations.py

```bash
python manage_migrations.py upgrade    # Apply migrations
python manage_migrations.py downgrade  # Rollback one
python manage_migrations.py create "msg"  # Create migration
python manage_migrations.py history    # View history
python manage_migrations.py current    # Current state
python manage_migrations.py check      # DB connection test
python manage_migrations.py help       # Show help
```

## Best Practices

### ✅ DO
- Always create migrations for schema changes
- Test migrations locally first
- Review auto-generated migration files
- Test rollbacks before production
- Keep migrations focused on single changes
- Commit both model and migration files

### ❌ DON'T
- Never edit applied migrations in production
- Don't skip or jump migrations
- Don't run multiple migrations simultaneously
- Don't forget to add models to `core/models.py`
- Don't deploy without testing locally first

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Migration not detected | Ensure model imported in `core/models.py` |
| Connection error | Check `.env` DATABASE_URL, verify PostgreSQL running |
| Alembic can't find models | Verify model inherits from `Base` |
| Foreign key error | Check parent table exists in migration order |

## Verification Steps

```bash
# 1. Check Alembic can read models
alembic current

# 2. View migration history
alembic history --verbose

# 3. Verify models are importable
python -c "import core.models; print(core.models.__all__)"

# 4. Test database connection
python manage_migrations.py check

# 5. Apply existing migrations
alembic upgrade head
```

## File Structure

```
core/
├── config.py          # Configuration
├── database.py        # Database setup
└── models.py          # Unified registry ★

modules/
├── auth/models/       # User model
├── history/models/    # Conversation models
├── chat/models/       # (No DB models)
├── agent/models/      # (No DB models)
└── research/models/   # (No DB models)

alembic/
├── env.py             # Migration environment ★
├── versions/          # Migration files
│   └── 30486638b66e_*.py
└── alembic.ini        # Config

manage_migrations.py    # Utility script ★

★ = Recently updated/created
```

## Setup Checklist

- ✅ Unified models registry created (`core/models.py`)
- ✅ Alembic configured to use registry
- ✅ All models properly imported
- ✅ Database connection working
- ✅ Migration utility script available
- ✅ Existing migration applied
- ✅ Team ready to use system

## Quick Workflow for Adding Features

```
1. Create model in modules/feature/models/
2. Import in core/models.py
3. Run: alembic revision --autogenerate -m "Add feature"
4. Test: alembic upgrade head && alembic downgrade -1
5. Commit both files
6. Deploy: alembic upgrade head
```

## Notes

- Database URL from `.env`: `DATABASE_URL` environment variable
- All model timestamps use UTC (`datetime.now(timezone.utc)`)
- Foreign keys automatically cascade delete (`cascade="all, delete-orphan"`)
- JSON fields supported for flexible metadata storage
- Auto-increment IDs on all tables
- Full migration history tracked in `alembic_version` table

---

**Status:** ✅ Production Ready
**Last Updated:** January 16, 2026
