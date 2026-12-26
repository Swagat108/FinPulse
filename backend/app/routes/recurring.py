"""Recurring payments & income detection and management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import db
from app.schemas import (
    RecurringDetectResponse,
    RecurringListResponse,
    RecurringRuleCreate,
    RecurringRuleResponse,
    RecurringRuleUpdate,
)
from app.services.recurring import (
    create_manual_rule,
    delete_rule,
    detect_recurring,
    list_recurring_summary,
    update_rule,
)

router = APIRouter(prefix="/recurring", tags=["recurring"])


@router.get("", response_model=RecurringListResponse)
def get_recurring(as_of_date: str | None = None) -> RecurringListResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        data = list_recurring_summary(conn, as_of_date=effective_as_of)
    return RecurringListResponse(**data)


@router.post("/detect", response_model=RecurringDetectResponse)
def run_recurring_detection(as_of_date: str | None = None) -> RecurringDetectResponse:
    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        summary = detect_recurring(conn, as_of_date=effective_as_of)
    return RecurringDetectResponse(**summary.__dict__)


@router.post("", response_model=RecurringRuleResponse, status_code=201)
def add_recurring_rule(payload: RecurringRuleCreate) -> RecurringRuleResponse:
    with db.get_conn() as conn:
        item = create_manual_rule(
            conn,
            label=payload.label,
            direction=payload.direction,
            cadence=payload.cadence,
            typical_amount_paise=payload.typical_amount_paise,
            next_expected_date=payload.next_expected_date,
            category=payload.category,
            day_of_month=payload.day_of_month,
        )
    return RecurringRuleResponse(**item)


@router.patch("/{rule_id}", response_model=RecurringRuleResponse)
def patch_recurring_rule(rule_id: int, payload: RecurringRuleUpdate) -> RecurringRuleResponse:
    with db.get_conn() as conn:
        as_of = db.get_settings(conn)["as_of_date"]
        try:
            item = update_rule(
                conn,
                rule_id,
                status=payload.status,
                label=payload.label,
                typical_amount_paise=payload.typical_amount_paise,
                next_expected_date=payload.next_expected_date,
                category=payload.category,
                as_of_date=as_of,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return RecurringRuleResponse(**item)


@router.delete("/{rule_id}")
def remove_recurring_rule(rule_id: int) -> dict:
    with db.get_conn() as conn:
        try:
            delete_rule(conn, rule_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"deleted": rule_id}
