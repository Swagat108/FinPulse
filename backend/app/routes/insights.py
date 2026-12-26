"""Anomaly detection and financial health indicator endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app import db
from app.schemas import AnomaliesResponse, HealthIndicatorsResponse, InsightsResponse
from app.services.anomalies import detect_anomalies
from app.services.health import compute_health_indicators

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/anomalies", response_model=AnomaliesResponse)
def get_anomalies(as_of_date: str | None = None) -> AnomaliesResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        data = detect_anomalies(conn, as_of_date=effective_as_of)
    return AnomaliesResponse(**data)


@router.get("/health", response_model=HealthIndicatorsResponse)
def get_health_indicators(
    window_days: int = Query(default=31, ge=7, le=365),
    as_of_date: str | None = None,
) -> HealthIndicatorsResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        data = compute_health_indicators(conn, as_of_date=effective_as_of, window_days=window_days)
    return HealthIndicatorsResponse(**data)


@router.get("", response_model=InsightsResponse)
def get_insights(
    window_days: int = Query(default=31, ge=7, le=365),
    as_of_date: str | None = None,
) -> InsightsResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        health = compute_health_indicators(conn, as_of_date=effective_as_of, window_days=window_days)
        anomalies = detect_anomalies(conn, as_of_date=effective_as_of)
    return InsightsResponse(health=HealthIndicatorsResponse(**health), anomalies=AnomaliesResponse(**anomalies))
