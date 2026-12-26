"""Tests for Isolation Forest anomalies and financial health indicators."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.anomalies import detect_anomalies
from app.services.demo import load_demo_fixture
from app.services.health import compute_health_indicators


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "ins_test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "ins_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_isolation_forest_flags_planted_anomalies_with_reasons(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    res = detect_anomalies(conn, as_of_date="2026-10-31")
    assert res["model_used"] == "isolation_forest"
    assert res["flagged_count"] >= 4
    assert res["fit_seconds"] >= 0.0

    flagged_text = " ".join(item["description"].lower() for item in res["items"])
    # Check that major planted anomalies are caught
    caught = sum(
        1 for needle in ("croma", "indigo", "dell service", "manipal hospital", "make my trip")
        if needle in flagged_text
    )
    assert caught >= 3, f"Expected >=3 planted anomalies flagged, got {caught}: {flagged_text}"

    for item in res["items"]:
        assert item["reason"]
        assert "₹" in item["reason"]
        assert item["category"] not in ("Rent", "EMI", "Income", "Refund", "Transfer")


def test_health_indicators_formulas_and_zero_income_edge_case(conn) -> None:
    # Zero income window -> N/A (None), never divide by zero
    conn.execute(
        """
        INSERT INTO transactions (tx_date, description, merchant_norm, amount_paise, tx_type, category, dedupe_hash)
        VALUES ('2026-10-15', 'UPI/FOOD TEST', 'food test', -50000, 'debit', 'Food', 'h_zero_1')
        """
    )
    empty_inc = compute_health_indicators(conn, as_of_date="2026-10-31", window_days=30)
    assert empty_inc["savings_rate"]["value_pct"] is None
    assert empty_inc["savings_rate"]["status"] == "unavailable"
    assert empty_inc["emi_to_income_ratio"]["value_pct"] is None

    # Exact formula check: income ₹50,000, EMI ₹10,000, food ₹15,000 -> total exp ₹25,000
    # savings rate = (50000 - 25000) / 50000 * 100 = 50.0%
    # EMI-to-income = 10000 / 50000 * 100 = 20.0%
    conn.execute("DELETE FROM transactions")
    rows = [
        ("2026-10-01", "SALARY", "salary", 5000000, "credit", "Income", "h1"),
        ("2026-10-05", "HOME LOAN EMI", "home loan emi", -1000000, "debit", "EMI", "h2"),
        ("2026-10-10", "FOOD ORDER", "food order", -1500000, "debit", "Food", "h3"),
        # Refund must be ignored from income/expenses
        ("2026-10-12", "REFUND AMAZON", "refund amazon", 200000, "credit", "Refund", "h4"),
    ]
    conn.executemany(
        """
        INSERT INTO transactions (tx_date, description, merchant_norm, amount_paise, tx_type, category, dedupe_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    h = compute_health_indicators(conn, as_of_date="2026-10-31", window_days=30)
    assert h["total_income_paise"] == 5000000
    assert h["total_expenses_paise"] == 2500000
    assert h["savings_rate"]["value_pct"] == 50.0
    assert h["emi_to_income_ratio"]["value_pct"] == 20.0
    assert "₹50,000" in h["savings_rate"]["formula_evaluated"]
    assert "₹10,000" in h["emi_to_income_ratio"]["formula_evaluated"]


def test_insights_api_end_to_end(client: TestClient) -> None:
    client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    res = client.get("/api/insights?window_days=30")
    assert res.status_code == 200
    body = res.json()
    assert body["anomalies"]["model_used"] == "isolation_forest"
    assert body["anomalies"]["flagged_count"] >= 4
    assert body["health"]["total_income_paise"] > 0
    assert body["health"]["emi_to_income_ratio"]["value_pct"] is not None
