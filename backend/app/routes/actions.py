"""Smart Action Engine endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app import db
from app.schemas import SmartActionsResponse
from app.services.actions import propose_and_rank_actions

router = APIRouter(prefix="/actions", tags=["actions"])


@router.get("", response_model=SmartActionsResponse)
def get_smart_actions(
    horizon_days: int = Query(default=30, ge=1, le=90),
    as_of_date: str | None = None,
    start_date: str | None = None,
) -> SmartActionsResponse:
    with db.get_conn() as conn:
        data = propose_and_rank_actions(
            conn,
            as_of_date=as_of_date,
            start_date=start_date,
            horizon_days=horizon_days,
        )
    return SmartActionsResponse(**data)
