# Modules Package

This directory contains all business modules for the Islamic AI Backend using a **Modular Monolith** architecture.

## 📁 Module Structure

Each module is self-contained with the following structure:

```
module_name/
├── __init__.py           # Module exports
├── models.py             # Pydantic schemas + SQLAlchemy models
├── api/
│   ├── __init__.py
│   └── routes.py         # FastAPI routes (HTTP layer)
└── services/
    ├── __init__.py
    └── {module}_service.py  # Business logic (service layer)
```

## 🏗️ Architecture Principles

### 1. **Separation of Concerns**
- **Routes** (`api/routes.py`) - Handle HTTP requests/responses only
- **Services** (`services/*_service.py`) - Contain all business logic
- **Models** (`models.py`) - Define data structures

### 2. **Layered Approach Within Module**
```
HTTP Request
    ↓
Routes (Validation, Error Handling)
    ↓
Services (Business Logic)
    ↓
Database
```

### 3. **Module Independence**
Each module can:
- Be tested independently
- Be reused in other projects
- Be extracted to a microservice
- Have its own dependencies

## 📦 Modules Overview

### [Auth](./auth/)
User authentication and account management
- Register users
- Login with email/password
- Google OAuth integration
- Get current user info
- Password hashing and JWT tokens

### [Research](./research/)
Quran and Hadith research queries
- Search Quran Tafsir (with surah/ayah filters)
- Search Hadith (with narrator/topic filters)
- Consolidated from two separate APIs

### [Chat](./chat/)
Main chat interface for user interactions
- Process chat messages
- Support for simple and deep modes
- Conversation context management
- Message history tracking

### [Agent](./agent/)
Agent operations and metadata
- Direct Quran queries via agent
- Direct Hadith queries via agent
- Get available agent modes
- Get list of Tafsir scholars

### [History](./history/)
User conversation and search history
- Create and manage conversations
- Store conversation messages
- Save Quran search history
- Save Hadith search history
- Update/delete conversations

## 🔄 How to Use Modules

### Adding a New Endpoint

1. Add service method in `services/{module}_service.py`:
```python
@staticmethod
def new_operation(param: str, db: Session) -> dict:
    """Business logic here"""
    return {"result": "data"}
```

2. Add route in `api/routes.py`:
```python
@router.post("/new-operation")
async def new_operation_endpoint(
    param: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ServiceName.new_operation(param, db)
```

3. Router automatically included in `main.py`

### Using a Service in Tests

```python
from modules.auth.services.auth_service import AuthService

def test_login():
    result = AuthService.login_user(credentials, db)
    assert result.token is not None
```

### Reusing Service Logic

Services can be imported and used from multiple routes:

```python
# modules/history/api/routes.py
from modules.research.services.research_service import ResearchService

@router.post("/save-quran-research")
async def save_research(query: str, db: Session):
    # Use research service logic
    result = ResearchService.query_quran(query)
    # Then save to history
    return result
```

## 📊 Module Responsibilities

| Module | Primary Responsibility | Key Services |
|--------|------------------------|---------------|
| **auth** | User authentication | register, login, google_auth, get_user |
| **research** | Quran/Hadith search | query_quran, query_hadith |
| **chat** | Chat interactions | process_message |
| **agent** | Agent operations | query_quran, query_hadith, get_modes |
| **history** | Conversation storage | get_conversations, save_search, etc. |

## 🔗 Dependencies Between Modules

```
Chat ←── Agent ←── Core (LLM)
 ↓
History ←── Research
 ↑                ↓
Auth ────────────┘
```

- Auth is foundational (used by all)
- Research is independent (can be used by Chat, History)
- Agent uses Research
- Chat can save to History

## ✅ Best Practices

1. **Put logic in services, not routes**
   ```python
   # ✅ Good
   return AuthService.register_user(data, db)

   # ❌ Bad
   existing_user = db.query(User).filter(...).first()
   # ... 50 lines of logic in route
   ```

2. **Use type hints**
   ```python
   # ✅ Good
   def query_quran(self, query: str, surah: Optional[int] = None) -> str:
       ...

   # ❌ Bad
   def query_quran(self, query, surah=None):
       ...
   ```

3. **Keep routes thin**
   ```python
   # ✅ Good - Route is readable in one line
   return ServiceName.operation(param, db)

   # ❌ Bad - Route is 50 lines of logic
   @router.post("/endpoint")
   async def endpoint(data):
       # ...massive logic block
   ```

4. **Handle errors in services**
   ```python
   # ✅ Good
   class UserService:
       @staticmethod
       def get_user(user_id: int, db: Session) -> User:
           user = db.query(User).filter(User.id == user_id).first()
           if not user:
               raise ValueError("User not found")
           return user

   # Route just returns or raises
   @router.get("/users/{user_id}")
   async def get_user(user_id: int, db: Session = Depends(get_db)):
       return UserService.get_user(user_id, db)
   ```

5. **Document services**
   ```python
   def register_user(user_data: UserCreate, db: Session) -> AuthResponse:
       """
       Register a new user with email and password.

       Args:
           user_data: User registration data (email, password, full_name)
           db: Database session

       Returns:
           AuthResponse with access token and user info

       Raises:
           HTTPException: If email already registered or validation fails
       """
   ```

## 🧪 Testing Modules

### Unit Test a Service

```python
import pytest
from modules.auth.services.auth_service import AuthService
from modules.auth.models import UserCreate

def test_register_user():
    # Arrange
    user_data = UserCreate(
        email="test@example.com",
        password="password123",
        full_name="Test User"
    )

    # Act
    result = AuthService.register_user(user_data, db)

    # Assert
    assert result.token is not None
    assert result.user.email == "test@example.com"
```

### Integration Test an Endpoint

```python
def test_register_endpoint(client):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "test@example.com",
            "password": "password123",
            "full_name": "Test User"
        }
    )

    assert response.status_code == 201
    data = response.json()
    assert "token" in data
    assert data["user"]["email"] == "test@example.com"
```

## 📈 Scaling Modules

### When to Extract a Module to Microservice

Extract when:
- Module has complex business logic
- Team is large (separate team owns the module)
- Different scaling requirements
- Separate deployment needed

### Extraction Steps

1. Move module directory to separate project
2. Create API client in main project
3. Update imports to use client
4. Module becomes independent microservice

Example:
```python
# Before (monolith)
from modules.chat.services.chat_service import ChatService

# After (microservice)
from clients.chat_client import ChatClient
```

## 🔍 Module Import Patterns

### Import Models
```python
from modules.auth.models import User, UserCreate
```

### Import Services
```python
from modules.auth.services.auth_service import AuthService
```

### Import Routes
```python
from modules.auth.api.routes import router as auth_router
```

### In main.py
```python
app.include_router(auth_router, prefix="/api")
```

## 📚 Documentation

Each module includes:
- Type hints on all functions
- Docstrings on all classes and methods
- Clear parameter descriptions
- Return type annotations
- Exception documentation

---

**Module architecture enables clean, maintainable, and scalable backend development!**
