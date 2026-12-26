"""Tests for safety-limit alerts including exact deck Day-26 breach check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.alerts import evaluate_alerts
from app.services.forecast import ForecastDay, ScheduledEvent, run_daily_forecast


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "alerts_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_deck_scenario_alerts_on_day_26_with_drivers() -> None:
    fx = json.loads((config.SYNTHETIC_DIR / "deck_30day_fixture.json").read_text(encoding="utf-8"))
    horizon = int(fx["horizon_days"])
    exempt = set(int(d) for d in fx["variable_spend_exempt_days"])
    var_daily = [
        0 if (idx + 1) in exempt else int(fx["variable_spend_per_day_paise"])
        for idx in range(horizon)
    ]
    events = [
        ScheduledEvent(
            date=item["date"],
            label=item["label"],
            amount_paise=int(item["amount_paise"]),
            source="recurring",
            category=item["category"],
            is_essential=item["category"] in ("EMI", "Rent", "Bills"),
        )
        for item in fx["recurring_inputs"]
    ]
    days = run_daily_forecast(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        scheduled_events=events,
        daily_variable_spend_paise=var_daily,
    )

    res = evaluate_alerts(days, int(fx["safety_limit_paise"]))
    assert res["has_alert"] is True
    assert res["severity"] == "breach"
    assert res["first_breach_day_index"] == 26
    assert res["first_breach_balance_paise"] == 450000  # ₹4,500
    assert res["lowest_balance_day_index"] == 30
    assert res["lowest_balance_paise"] == 150000        # ₹1,500
    assert res["shortfall_below_limit_paise"] == 350000  # ₹3,500 below ₹5,000 limit

    driver_labels = " ".join(d["label"] for d in res["drivers"])
    assert "Rent" in driver_labels
    assert "Loan EMI" in driver_labels
    assert "Utility Bills" in driver_labels
    assert "variable spending" in driver_labels.lower()
    assert "estimate" in res["summary_message"].lower()
    assert "day 26" in res["summary_message"].lower()


def test_safe_balance_and_range_warning() -> None:
    safe_days = [
        ForecastDay(1, "2026-11-01", 2000000, 0, 0, 100000, 1900000, 1800000, 2000000, []),
        ForecastDay(2, "2026-11-02", 1900000, 0, 0, 100000, 1800000, 1650000, 1950000, []),
    ]
    res_safe = evaluate_alerts(safe_days, 500000)
    assert res_safe["has_alert"] is False
    assert res_safe["severity"] == "ok"
    assert res_safe["first_breach_date"] is None

    # Central stays above ₹5,000, lower range dips to ₹4,200
    range_days = [
        ForecastDay(1, "2026-11-01", 700000, 0, 0, 100000, 600000, 420000, 780000, []),
    ]
    res_range = evaluate_alerts(range_days, 500000)
    assert res_range["has_alert"] is True
    assert res_range["severity"] == "range_warning"
    assert res_range["first_range_breach_date"] == "2026-11-01"
    assert res_range["first_breach_date"] is None


def test_alerts_api_end_to_end(client: TestClient) -> None:
    client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    res = client.get("/api/alerts?horizon_days=30")
    assert res.status_code == 200
    body = res.json()
    assert body["has_alert"] is True
    assert body["severity"] in ("breach", "negative")
    assert body["first_breach_date"] is not None
    assert len(body["drivers"]) >= 1
