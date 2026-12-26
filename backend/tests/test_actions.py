"""Tests for Smart Action Engine: safety filter, provider wording, and ranking."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.actions import _passes_safety_filter, propose_and_rank_actions
from app.services.demo import load_demo_fixture


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "act_test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "act_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_smart_actions_ranked_and_safe(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    res = propose_and_rank_actions(conn, as_of_date="2026-10-31", horizon_days=30)

    assert res["shortfall_detected"] is True
    assert 2 <= len(res["actions"]) <= 3
    assert "not financial advice" in res["disclaimer"].lower()

    # Verify strict descending rank by revised_lowest_balance_paise
    lows = [a["revised_lowest_balance_paise"] for a in res["actions"]]
    assert lows == sorted(lows, reverse=True)
    assert [a["rank"] for a in res["actions"]] == list(range(1, len(res["actions"]) + 1))

    # Every action passes safety guarantees
    for act in res["actions"]:
        combined = f"{act['title']} {act['description']}".lower()
        assert "skip emi" not in combined
        assert "skip bill" not in combined
        assert "cancel" not in act["adjustment"]["type"]
        if act["adjustment"]["type"] == "move_payment":
            assert "only if the provider allows it" in combined
        assert act["revised_lowest_balance_paise"] >= act["baseline_lowest_balance_paise"]


def test_safety_filter_blocks_unsafe_actions() -> None:
    assert _passes_safety_filter("Skip EMI this month", "Save cash", {"type": "cancel_payment"}) is False
    assert _passes_safety_filter("Move bill to day 20", "Shift date", {"type": "move_payment"}) is False
    assert (
        _passes_safety_filter(
            "Move bill to day 20 (only if the provider allows it)",
            "Shift date only if the provider allows it",
            {"type": "move_payment"},
        )
        is True
    )


def test_no_actions_when_no_shortfall(conn) -> None:
    db.update_settings(
        conn,
        as_of_date="2026-10-31",
        current_balance_paise=50000000,  # ₹5,00,000
        safety_limit_paise=500000,       # ₹5,000
    )
    res = propose_and_rank_actions(conn, as_of_date="2026-10-31", horizon_days=30)
    assert res["shortfall_detected"] is False
    assert res["actions"] == []


def test_actions_api_end_to_end(client: TestClient) -> None:
    client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    res = client.get("/api/actions?horizon_days=30")
    assert res.status_code == 200
    body = res.json()
    assert body["shortfall_detected"] is True
    assert 2 <= len(body["actions"]) <= 3
