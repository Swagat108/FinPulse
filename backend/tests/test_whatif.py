"""Tests for non-mutating What-If engine including both pitch-deck scenarios."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.forecast import ScheduledEvent
from app.services.whatif import simulate_pure


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "wi_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def _deck_inputs():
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
    return fx, horizon, var_daily, events


def test_deck_whatif_spend_5000_less_days_11_to_30() -> None:
    fx, horizon, var_daily, events = _deck_inputs()
    res = simulate_pure(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        safety_limit_paise=int(fx["safety_limit_paise"]),
        base_events=events,
        base_daily_variable_paise=var_daily,
        adjustments=[
            {
                "type": "spending_reduction",
                "total_reduction_paise": 500000,  # ₹5,000 over days 11–30 (₹250/day)
                "start_day": 11,
                "end_day": 30,
            }
        ],
    )
    assert res["baseline_ending_balance_paise"] == 150000   # ₹1,500
    assert res["scenario_ending_balance_paise"] == 650000   # ₹6,500
    assert res["ending_delta_paise"] == 500000              # +₹5,000
    assert res["baseline_alerts"]["has_alert"] is True
    assert res["scenario_alerts"]["has_alert"] is False
    assert res["scenario_alerts"]["severity"] == "ok"


def test_deck_whatif_new_emi_3000_on_day_15() -> None:
    fx, horizon, var_daily, events = _deck_inputs()
    res = simulate_pure(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        safety_limit_paise=int(fx["safety_limit_paise"]),
        base_events=events,
        base_daily_variable_paise=var_daily,
        adjustments=[
            {
                "type": "new_emi",
                "amount_paise": 300000,  # ₹3,000
                "day_of_month": 15,
                "tenure_months": 12,
            }
        ],
    )
    assert res["baseline_ending_balance_paise"] == 150000   # ₹1,500
    assert res["scenario_ending_balance_paise"] == -150000  # −₹1,500
    assert res["ending_delta_paise"] == -300000
    assert res["scenario_alerts"]["has_alert"] is True
    assert res["scenario_alerts"]["severity"] == "negative"


def test_move_and_cancel_and_income_change_and_one_time() -> None:
    fx, horizon, var_daily, events = _deck_inputs()
    # Move bills to day 20 includes provider-allows disclaimer
    mv = simulate_pure(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        safety_limit_paise=int(fx["safety_limit_paise"]),
        base_events=events,
        base_daily_variable_paise=var_daily,
        adjustments=[{"type": "move_payment", "label": "Utility Bills", "new_day_index": 20}],
    )
    assert "only if the provider allows it" in " ".join(mv["applied_notes"]).lower()

    # Income +₹4,000
    inc = simulate_pure(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        safety_limit_paise=int(fx["safety_limit_paise"]),
        base_events=events,
        base_daily_variable_paise=var_daily,
        adjustments=[{"type": "income_change", "delta_paise": 400000}],
    )
    assert inc["ending_delta_paise"] == 400000

    # Cancel bills (+₹3,000)
    cx = simulate_pure(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        safety_limit_paise=int(fx["safety_limit_paise"]),
        base_events=events,
        base_daily_variable_paise=var_daily,
        adjustments=[{"type": "cancel_payment", "label": "Utility Bills"}],
    )
    assert cx["ending_delta_paise"] == 300000


def test_whatif_api_never_mutates_database(client: TestClient) -> None:
    client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    tx_before = client.get("/api/transactions").json()["total"]
    rec_before = len(client.get("/api/recurring").json()["rules"])
    bal_before = client.get("/api/settings").json()["current_balance_paise"]

    res = client.post(
        "/api/whatif/simulate",
        json={
            "scenario_name": "Extra EMI Test",
            "horizon_days": 30,
            "adjustments": [
                {"type": "new_emi", "amount_paise": 500000, "day_of_month": 15, "tenure_months": 12}
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mutated_database"] is False
    assert body["ending_delta_paise"] == -500000

    # Confirm zero database mutations
    assert client.get("/api/transactions").json()["total"] == tx_before
    assert len(client.get("/api/recurring").json()["rules"]) == rec_before
    assert client.get("/api/settings").json()["current_balance_paise"] == bal_before
