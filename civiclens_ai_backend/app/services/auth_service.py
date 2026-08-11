"""
auth_service.py — Cryptographic hashing, JWT management, and authentication dependencies.
"""
from __future__ import annotations

import os
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Union

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Citizen, AdminUser

# Config
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "civiclens_super_secret_master_key_9981")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 24 hours
COOKIE_NAME = "access_token"

# ---------------------------------------------------------------------------
# Password Cryptography (PBKDF2 Heuristics — Zero Dependency)
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Hash password using PBKDF2 with SHA-256 and a random salt."""
    salt = secrets.token_hex(16)
    iterations = 100000
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    )
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a password against its PBKDF2 hash."""
    if not hashed_password or "$" not in hashed_password:
        return False
    try:
        parts = hashed_password.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = parts[2]
        stored_hash = parts[3]
        
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
        )
        return secrets.compare_digest(dk.hex(), stored_hash)
    except Exception:
        return False

# ---------------------------------------------------------------------------
# JWT Operations
# ---------------------------------------------------------------------------

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Generate a JWT token string containing user scopes and payload."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None

# ---------------------------------------------------------------------------
# FastAPI Dependency Injection
# ---------------------------------------------------------------------------

def get_current_user_or_none(request: Request, db: Session = Depends(get_db)) -> Optional[Union[Citizen, AdminUser]]:
    """
    Extract access token from secure HTTP-only cookie or Authorization header.
    Returns user instance, or None if unauthenticated.
    """
    token: Optional[str] = request.cookies.get(COOKIE_NAME)
    
    # Fallback to Authorization Bearer header
    auth_header = request.headers.get("Authorization")
    if not token and auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
        
    if not token:
        return None
        
    payload = decode_access_token(token)
    if not payload:
        return None
        
    sub: str = payload.get("sub", "")
    if not sub or ":" not in sub:
        return None
        
    user_type, user_id_str = sub.split(":", 1)
    try:
        user_id = int(user_id_str)
    except ValueError:
        return None
        
    if user_type == "citizen":
        return db.query(Citizen).filter(Citizen.id == user_id).first()
    elif user_type == "admin":
        return db.query(AdminUser).filter(AdminUser.id == user_id).first()
        
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> Union[Citizen, AdminUser]:
    """Requires authentication. Raises HTTP 401 if unauthenticated."""
    user = get_current_user_or_none(request, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_citizen(user: Union[Citizen, AdminUser] = Depends(get_current_user)) -> Citizen:
    """Enforces that the current authenticated user is a Citizen."""
    if not isinstance(user, Citizen):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Citizens only.",
        )
    return user


def require_admin(user: Union[Citizen, AdminUser] = Depends(get_current_user)) -> AdminUser:
    """Enforces that the current authenticated user is an Admin/Operator."""
    if not isinstance(user, AdminUser):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Admin operators only.",
        )
    return user
