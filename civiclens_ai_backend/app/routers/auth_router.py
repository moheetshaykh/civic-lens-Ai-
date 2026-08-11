"""
auth_router.py — User registration, login session endpoints, and logout.
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Citizen, AdminUser
from app.schemas import CitizenRegister, CitizenResponse, UserLoginRequest, OKResponse
from app.services.auth_service import (
    COOKIE_NAME,
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=CitizenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new citizen account",
)
async def register_citizen(
    payload: CitizenRegister,
    db: Session = Depends(get_db),
) -> CitizenResponse:
    """Creates a new Citizen profile with login capabilities."""
    # Check if citizen already exists
    existing = db.query(Citizen).filter(Citizen.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    hashed = hash_password(payload.password)
    citizen = Citizen(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        hashed_password=hashed,
        is_active=True,
    )
    db.add(citizen)
    db.commit()
    db.refresh(citizen)
    logger.info(f"New citizen registered: {citizen.email} (ID: {citizen.id})")
    return citizen


@router.post(
    "/login/citizen",
    response_model=OKResponse,
    summary="Citizen login (stores secure HTTP-only cookie)",
)
async def login_citizen(
    payload: UserLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> OKResponse:
    """Verifies Citizen email/password and sets a secure access token cookie."""
    citizen = db.query(Citizen).filter(Citizen.email == payload.username_or_email).first()
    if not citizen or not citizen.hashed_password or not verify_password(payload.password, citizen.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not citizen.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    token = create_access_token(data={"sub": f"citizen:{citizen.id}"})
    
    # Set secure HTTP-only cookie
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=86400,  # 1 day
        expires=86400,
        samesite="lax",
        secure=False,  # Set to True in production with HTTPS
    )
    
    return OKResponse(message="Citizen logged in successfully")


@router.post(
    "/login/admin",
    response_model=OKResponse,
    summary="Admin operator login (stores secure HTTP-only cookie)",
)
async def login_admin(
    payload: UserLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> OKResponse:
    """Verifies Admin User username/password and sets a secure access token cookie."""
    admin = db.query(AdminUser).filter(AdminUser.username == payload.username_or_email).first()
    if not admin or not verify_password(payload.password, admin.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This administrator account has been deactivated.",
        )

    token = create_access_token(data={"sub": f"admin:{admin.id}"})
    
    # Set secure HTTP-only cookie
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=86400,  # 1 day
        expires=86400,
        samesite="lax",
        secure=False,
    )
    
    return OKResponse(message="Admin logged in successfully")


@router.post(
    "/logout",
    response_model=OKResponse,
    summary="Logout user and clear access token cookie",
)
async def logout(response: Response) -> OKResponse:
    """Clears the access token cookie to terminate the session."""
    response.delete_cookie(key=COOKIE_NAME)
    return OKResponse(message="Logged out successfully")


@router.get(
    "/me",
    summary="Get authenticated user profile details",
)
async def get_me(user: Citizen | AdminUser = Depends(get_current_user)) -> dict:
    """Returns details of the currently logged-in Citizen or Admin User."""
    if isinstance(user, Citizen):
        return {
            "id": user.id,
            "role": "citizen",
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
        }
    elif isinstance(user, AdminUser):
        return {
            "id": user.id,
            "role": "admin",
            "username": user.username,
            "email": user.email,
            "admin_role": user.role,
        }
    raise HTTPException(status_code=400, detail="Invalid user session")
