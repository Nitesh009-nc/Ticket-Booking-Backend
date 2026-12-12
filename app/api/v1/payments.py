from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.deps import DbSession, get_current_user
from app.models import User
from app.schemas.payment import PaymentCreate, PaymentRead
from app.services import payment_service

router = APIRouter(prefix="/payments", tags=["Payments"])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=255,
        description="Client-generated unique key for safe retries",
    ),
]


@router.post("", response_model=PaymentRead, status_code=status.HTTP_200_OK)
async def create_payment(
    payload: PaymentCreate,
    response: Response,
    idempotency_key: IdempotencyKey,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> PaymentRead:
    result = await payment_service.create_payment(
        db,
        user,
        payload,
        idempotency_key,
    )
    response.status_code = result.status_code
    if result.replayed:
        response.headers["Idempotency-Replayed"] = "true"
    return result.data


@router.get("", response_model=list[PaymentRead])
async def list_payments(
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PaymentRead]:
    return await payment_service.list_user_payments(
        db,
        user,
        limit=limit,
        offset=offset,
    )


@router.get("/{payment_id}", response_model=PaymentRead)
async def get_payment(
    payment_id: uuid.UUID,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> PaymentRead:
    return await payment_service.get_payment(db, user, payment_id)
