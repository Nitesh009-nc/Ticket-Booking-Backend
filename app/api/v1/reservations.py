from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.deps import (
    DbSession,
    enforce_reservation_rate_limit,
    get_current_user,
)
from app.models import User
from app.schemas.reservation import ReservationCreate, ReservationRead
from app.services import reservation_service

router = APIRouter(prefix="/reservations", tags=["Reservations"])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=255,
        description="Client-generated unique key for safe retries",
    ),
]


@router.post(
    "",
    response_model=ReservationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_reservation(
    payload: ReservationCreate,
    response: Response,
    idempotency_key: IdempotencyKey,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
    _: Annotated[None, Depends(enforce_reservation_rate_limit)],
) -> ReservationRead:
    result = await reservation_service.create_reservation(
        db,
        user,
        payload,
        idempotency_key,
    )
    response.status_code = result.status_code
    if result.replayed:
        response.headers["Idempotency-Replayed"] = "true"
    return result.data


@router.get("", response_model=list[ReservationRead])
async def list_reservations(
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ReservationRead]:
    return await reservation_service.list_user_reservations(
        db,
        user,
        limit=limit,
        offset=offset,
    )


@router.get("/{reservation_id}", response_model=ReservationRead)
async def get_reservation(
    reservation_id: uuid.UUID,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> ReservationRead:
    return await reservation_service.get_reservation(
        db,
        user,
        reservation_id,
    )


@router.post("/{reservation_id}/cancel", response_model=ReservationRead)
async def cancel_reservation(
    reservation_id: uuid.UUID,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> ReservationRead:
    return await reservation_service.cancel_reservation(
        db,
        user,
        reservation_id,
    )
