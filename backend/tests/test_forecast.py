"""Tests for recurring exclusion, Holt-Winters / fallback, range, and backtest."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.backtest import run_rolling_origin_backtest
from app.services.demo import load_demo_fixture
from app.services.forecast import (
    build_forecast_from_db,
    expand_scheduled_events,
    forecast_variable_spend,
    get_daily_variable_spend_series,
)


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "fc_test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "fc_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_recurring_excluded_from_variable_spend_history(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    dates, values = get_daily_variable_spend_series(conn, end_date="2026-10-31")
    assert len(dates) >= 180
    assert len(values) == len(dates)

    # Compare total variable sum against raw SQL excluding is_recurring=1 and refunds/transfers
    expected_sum = conn.execute(
        """
        SELECT SUM(ABS(amount_paise)) FROM transactions
        WHERE amount_paise < 0 AND is_recurring = 0 AND is_refund_or_transfer = 0
          AND category NOT IN ('Income', 'Refund', 'Transfer') AND tx_date <= '2026-10-31'
        """
    ).fetchone()[0]
    all_debits = conn.execute(
        "SELECT SUM(ABS(amount_paise)) FROM transactions WHERE amount_paise < 0 AND tx_date <= '2026-10-31'"
    ).fetchone()[0]

    assert sum(values) == int(expected_sum)
    # Must be strictly less than all debits because rent, EMI, utilities, subscriptions were excluded!
    assert sum(values) < int(all_debits)


def test_holt_winters_used_on_6m_history_and_fallback_on_thin_history() -> None:
    # Thin history (< 28 days) -> simple_average with explicit reason
    thin = [50000, 62000, 48000, 55000, 70000, 40000, 53000, 61000, 49000, 58000]
    fc_thin = forecast_variable_spend(thin, 7)
    assert fc_thin.method_used == "simple_average"
    assert fc_thin.fallback_reason is not None
    assert len(fc_thin.daily_paise) == 7
    assert all(v == fc_thin.daily_paise[0] for v in fc_thin.daily_paise)

    # 8 weeks of patterned weekly data -> holt_winters
    weekly = [40000, 42000, 41000, 43000, 75000, 90000, 82000] * 8
    fc_hw = forecast_variable_spend(weekly, 14)
    assert fc_hw.method_used == "holt_winters"
    assert fc_hw.fallback_reason is None
    assert len(fc_hw.daily_paise) == 14
    assert all(v >= 0 for v in fc_hw.daily_paise)


def test_backtest_honest_comparison_and_range_order(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    fc = build_forecast_from_db(conn, as_of_date="2026-10-31", horizon_days=30, include_backtest=True)
    assert fc["method_used"] == "holt_winters"
    assert fc["backtest"] is not None
    bt = fc["backtest"]
    assert bt["origin_count"] >= 4
    assert bt["holt_winters_mae_paise"] is not None
    assert bt["simple_average_mae_paise"] is not None
    assert bt["winner"] in ("holt_winters", "simple_average", "tie")

    # Range band ordering holds on every forecast day
    for d in fc["days"]:
        assert d["lower_balance_paise"] <= d["closing_balance_paise"] <= d["upper_balance_paise"]

    # Range widens across horizon when error spread > 0
    if fc["daily_error_spread_paise"] > 0:
        w1 = fc["days"][0]["upper_balance_paise"] - fc["days"][0]["lower_balance_paise"]
        w30 = fc["days"][-1]["upper_balance_paise"] - fc["days"][-1]["lower_balance_paise"]
        assert w30 > w1

    # Thin history backtest returns insufficient_history honestly
    bt_thin = run_rolling_origin_backtest([10000] * 10)
    assert bt_thin["origin_count"] == 0
    assert bt_thin["winner"] == "insufficient_history"


def test_past_planned_bills_never_scheduled_in_forecast(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    conn.execute(
        """
        INSERT INTO planned_items (label, item_date, amount_paise, item_type, category)
        VALUES ('Old Expired Bill', '2026-10-05', -250000, 'bill', 'Bills')
        """
    )
    events = expand_scheduled_events(
        conn,
        start_date="2026-11-01",
        horizon_days=30,
        as_of_date="2026-10-31",
    )
    assert all(e.label != "Old Expired Bill" for e in events)
    assert all(e.date >= "2026-11-01" for e in events)


def test_forecast_and_backtest_api(client: TestClient) -> None:
    client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    res = client.get("/api/forecast?horizon_days=30")
    assert res.status_code == 200
    body = res.json()
    assert len(body["days"]) == 30
    assert body["method_used"] in ("holt_winters", "simple_average")
    assert body["backtest"]["origin_count"] >= 4

    bt_res = client.get("/api/forecast/backtest?test_horizon_days=7")
    assert bt_res.status_code == 200
    assert bt_res.json()["winner"] in ("holt_winters", "simple_average", "tie")
