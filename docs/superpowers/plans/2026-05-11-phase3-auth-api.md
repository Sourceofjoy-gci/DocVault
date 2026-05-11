# Phase 3: Auth API — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement user registration, login, JWT token management, and auth middleware for DocuVault.

**Architecture:** JWT-based authentication using bcrypt for password hashing. Access tokens short-lived (15 min), refresh tokens longer-lived (7 days). HTTPBearer for clean JWT-only flow. Dependency injection for current-user resolution.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 async, passlib+bcrypt, PyJWT, Python 3.11+

---

## File Map

| File | Role |
|------|------|
| `backend/app/core/security.py` | Password hashing + JWT encode/decode |
| `backend/app/core/__init__.py` | Re-export security functions |
| `backend/app/api/deps.py` | Dependency injection (get_current_user, require_role) |
| `backend/app/api/v1/auth.py` | Auth router: register, login, refresh, logout, me |
| `backend/app/api/v1/users.py` | User management router |
| `backend/app/api/v1/__init__.py` | Wire routers to FastAPI |
| `backend/tests/test_auth.py` | Auth API tests |
| `backend/app/config.py` | Already has JWT config — no changes needed |

---

## Task 1: Implement `backend/app/core/security.py`

**Files:**
- Modify: `backend/app/core/security.py:1-5` (append JWT functions)
- Test: `backend/tests/test_auth.py`

Current content (lines 1-5):
```python
"""Security utilities."""

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
```

- [ ] **Step 1: Write test for hash_password and verify_password**

```python
# backend/tests/test_security.py
import pytest
from app.core.security import hash_password, verify_password

def test_hash_password_returns_different_string():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$2b$")

def test_verify_password_correct():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert verify_password(plain, hashed) is True

def test_verify_password_wrong():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert verify_password("wrongpassword", hashed) is False
```

Run: `cd backend && python -m pytest tests/test_security.py -v`
Expected: FAIL — functions not defined

- [ ] **Step 2: Implement hash_password and verify_password**

Replace `backend/app/core/security.py` content:

```python
"""Security utilities."""

from datetime import timedelta, datetime
from typing import Any

import jwt
from passlib.context import CryptContext

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.JWT_EXPIRATION_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None


def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=7)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
```

Run: `cd backend && python -m pytest tests/test_security.py -v`
Expected: PASS

- [ ] **Step 3: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/core/security.py backend/tests/test_security.py
git commit -m "feat: implement password hashing and JWT token utilities"
```

---

## Task 2: Implement `backend/app/core/__init__.py`

**Files:**
- Modify: `backend/app/core/__init__.py`

Current content (empty):
```python
```

- [ ] **Step 1: Write the exports**

```python
"""Core utilities re-exports."""

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    create_refresh_token,
)

__all__ = [
    "hash_password",
    "verify_password",
    "create_access_token",
    "decode_access_token",
    "create_refresh_token",
]
```

Run: `cd backend && python -c "from app.core import hash_password, verify_password, create_access_token, decode_access_token, create_refresh_token; print('OK')"`
Expected: OK

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/core/__init__.py
git commit -m "feat: export security functions from core module"
```

---

## Task 3: Implement `backend/app/api/deps.py`

**Files:**
- Create: `backend/app/api/deps.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: Write the dependency injection module**

```python
"""API dependency injection."""

from uuid import UUID
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import async_session_maker
from app.models import User

security = HTTPBearer()


async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    try:
        uuid_id = UUID(user_id)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    result = await db.execute(select(User).where(User.id == uuid_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


async def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive user")
    return user


def require_role(role: str):
    async def checker(user: User = Depends(get_current_active_user)) -> User:
        if user.role != role and user.role != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return checker
```

Run: `cd backend && python -c "from app.api.deps import get_current_user, get_current_active_user, require_role; print('OK')"`
Expected: OK

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/api/deps.py
git commit -m "feat: add dependency injection for auth (get_current_user, require_role)"
```

---

## Task 4: Implement `backend/app/api/v1/auth.py`

**Files:**
- Create: `backend/app/api/v1/auth.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: Write the auth router**

```python
"""Auth endpoints — register, login, refresh, logout, me."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.core import hash_password, verify_password, create_access_token, create_refresh_token, decode_access_token
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == data.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    hashed = hash_password(data.password)
    user = User(
        email=data.email,
        password_hash=hashed,
        display_name=data.display_name or data.email.split("@")[0],
        role="editor",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post("/login", response_model=TokenResponse)
async def login(email: EmailStr, password: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_access_token(data.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")

    access_token = create_access_token(data={"sub": str(user.id)})
    new_refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(access_token=access_token, refresh_token=new_refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_active_user)):
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post("/logout")
async def logout(user: User = Depends(get_current_active_user)):
    # Token invalidation via blocklist not implemented in MVP — client discards tokens
    return {"message": "Logged out successfully"}


import uuid
```

Run: `cd backend && python -c "from app.api.v1.auth import router; print('OK')"`
Expected: OK

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/api/v1/auth.py
git commit -m "feat: add auth router (register, login, refresh, logout, me)"
```

---

## Task 5: Implement `backend/app/api/v1/users.py`

**Files:**
- Create: `backend/app/api/v1/users.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: Write the users router**

```python
"""User management endpoints."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, require_role
from app.models import User

router = APIRouter(prefix="/users", tags=["users"])


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    display_name: str | None = None


class UserListResponse(BaseModel):
    users: list[UserResponse]
    total: int


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_active_user)):
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.patch("/me", response_model=UserResponse)
async def update_me(data: UserUpdate, user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    if data.display_name is not None:
        user.display_name = data.display_name
    await db.commit()
    await db.refresh(user)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.get("", response_model=UserListResponse)
async def list_users(
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return UserListResponse(
        users=[
            UserResponse(
                id=str(u.id),
                email=u.email,
                display_name=u.display_name,
                role=u.role,
                is_active=u.is_active,
            )
            for u in users
        ],
        total=len(users),
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    target.is_active = False
    await db.commit()
```

Run: `cd backend && python -c "from app.api.v1.users import router; print('OK')"`
Expected: OK

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/api/v1/users.py
git commit -m "feat: add user management router (me, list, delete)"
```

---

## Task 6: Wire routers in `backend/app/api/v1/__init__.py`

**Files:**
- Modify: `backend/app/api/v1/__init__.py:1-6`

Current content:
```python
"""API v1 router."""

from fastapi import APIRouter

router = APIRouter()
```

- [ ] **Step 1: Update the router to include auth and users sub-routers**

```python
"""API v1 router."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(users_router)
```

Run: `cd backend && python -c "from app.api.v1 import router; print('OK')"`
Expected: OK

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/app/api/v1/__init__.py
git commit -m "feat: wire auth and users routers into v1 API"
```

---

## Task 7: Write `backend/tests/test_auth.py`

**Files:**
- Create: `backend/tests/test_auth.py`

- [ ] **Step 1: Write all auth tests**

```python
"""Auth API tests."""

import pytest
from httpx import AsyncClient

from app.models import User
from app.core import hash_password


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@test.com", "password": "password123", "display_name": "New User"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@test.com"
    assert "id" in data
    assert data["role"] == "editor"


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate@test.com", "password": "password123"},
    )
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate@test.com", "password": "different456"},
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_invalid_email(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "password123"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "loginuser@test.com", "password": "password123"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "loginuser@test.com", "password": "password123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpass@test.com", "password": "correctpassword"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "wrongpass@test.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "nobody@test.com", "password": "anypassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "refreshuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "refreshuser@test.com", "password": "password123"},
    )
    refresh_token = login_resp.json()["refresh_token"]
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_protected_endpoint_without_token(client: AsyncClient):
    response = await client.get("/api/v1/auth/me")
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_protected_endpoint_with_valid_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "protecteduser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "protecteduser@test.com", "password": "password123"},
    )
    token = login_resp.json()["access_token"]
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "protecteduser@test.com"


@pytest.mark.asyncio
async def test_logout(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "logoutuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "logoutuser@test.com", "password": "password123"},
    )
    token = login_resp.json()["access_token"]
    response = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
```

Run: `cd backend && python -m pytest tests/test_auth.py -v --tb=short`
Expected: FAIL (no routes yet)

- [ ] **Step 2: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add backend/tests/test_auth.py
git commit -m "feat: add auth API tests"
```

---

## Task 8: Run all tests and verify

- [ ] **Step 1: Run all tests**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
docker compose up -d postgres redis minio
sleep 3
docker compose exec -T postgres psql -U docuvault -d docuvault -c "ALTER DATABASE docuvault SET timezone TO 'UTC';"
cd backend
alembic upgrade head
python -m pytest tests/ -v --tb=short
```

- [ ] **Step 2: Verify the done condition**

```bash
pytest backend/tests/test_auth.py -v --tb=short && \
curl -sf http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer invalid" | grep -q '"detail"' && \
echo PASS
```

Expected: All tests pass, PASS printed

- [ ] **Step 3: Commit**

```bash
cd C:/Users/sourc/Downloads/Vault/docuvault
git add -A
git commit -m "feat: Phase 3 auth API complete — register, login, JWT, users"
```