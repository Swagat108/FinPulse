"""Demo data loading and complete data wipe endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import db
from app.schemas import DemoLoadRequest, DemoLoadResponse, WipeResponse
from app.services.demo import load_demo_fixture

router = APIRouter(tags=["demo"])


@router.post("/demo/load", response_model=DemoLoadResponse)
def load_demo(payload: DemoLoadRequest) -> DemoLoadResponse:
    with db.get_conn() as conn:
        try:
            return load_demo_fixture(
                conn,
                fixture=payload.fixture,
                wipe_existing=payload.wipe_existing,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/data", response_model=WipeResponse)
def delete_all_data() -> WipeResponse:
    with db.get_conn() as conn:
        counts = db.wipe_all_tables(conn)
    return WipeResponse(deleted_counts=counts)
