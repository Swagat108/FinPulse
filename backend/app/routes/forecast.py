"""Cash-flow forecast and rolling-origin backtest endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import db
from app.schemas import BacktestResponse, ForecastResponse
from app.services.backtest import run_rolling_origin_backtest
from app.services.forecast import build_forecast_from_db, get_daily_variable_spend_series

router = APIRouter(prefix="/forecast", tags=["forecast"])


@router.get("", response_model=ForecastResponse)
def get_forecast(
    horizon_days: int = Query(default=30, ge=1, le=90),
    as_of_date: str | None = None,
    start_date: str | None = None,
    include_backtest: bool = True,
) -> ForecastResponse:
    with db.get_conn() as conn:
        try:
            payload = build_forecast_from_db(
                conn,
                as_of_date=as_of_date,
                start_date=start_date,
                horizon_days=horizon_days,
                include_backtest=include_backtest,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ForecastResponse(**payload)


@router.get("/backtest", response_model=BacktestResponse)
def get_backtest(
    test_horizon_days: int = Query(default=7, ge=1, le=30),
    max_origins: int = Query(default=6, ge=1, le=12),
    as_of_date: str | None = None,
) -> BacktestResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        _dates, var_history = get_daily_variable_spend_series(conn, end_date=effective_as_of)
    result = run_rolling_origin_backtest(
        var_history,
        test_horizon_days=test_horizon_days,
        max_origins=max_origins,
    )
    return BacktestResponse(**result)
