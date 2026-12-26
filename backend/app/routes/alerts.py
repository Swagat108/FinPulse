"""Low-balance & safety-limit alerts endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import db
from app.schemas import AlertsResponse
from app.services.alerts import get_alerts_from_db

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertsResponse)
def list_alerts(
    horizon_days: int = Query(default=30, ge=1, le=90),
    as_of_date: str | None = None,
    start_date: str | None = None,
) -> AlertsResponse:
    with db.get_conn() as conn:
        try:
            data = get_alerts_from_db(
                conn,
                as_of_date=as_of_date,
                start_date=start_date,
                horizon_days=horizon_days,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AlertsResponse(**data)
