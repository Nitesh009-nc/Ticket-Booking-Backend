from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import DbSession, get_current_user
from app.models import User
from app.schemas.auth import LoginRequest, Token, UserRead, UserRegister
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(payload: UserRegister, db: DbSession) -> User:
    return await auth_service.register_user(db, payload)


@router.post("/login", response_model=Token)
async def login(payload: LoginRequest, db: DbSession) -> Token:
    user = await auth_service.authenticate_user(db, payload)
    return auth_service.issue_token(user)


@router.get("/me", response_model=UserRead)
async def me(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    return user
