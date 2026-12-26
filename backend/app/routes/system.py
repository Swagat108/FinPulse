"""Health and local status endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app import config, db

router = APIRouter(tags=["system"])


@router.get("/health")
def health_check() -> dict:
    with db.get_conn() as conn:
        tx_count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        settings = db.get_settings(conn)
    return {
        "status": "ok",
        "offline_mode": True,
        "bind_host": config.HOST,
        "transactions_count": int(tx_count),
        "as_of_date": settings["as_of_date"],
    }
