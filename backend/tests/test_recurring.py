"""Tests for recurring income & expense detection, next dates, and user actions."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.demo import load_demo_fixture
from app.services.recurring import detect_recurring, list_recurring_summary, update_rule


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "rec_test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "rec_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_detects_planted_recurring_income_and_expenses(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    summary = list_recurring_summary(conn, as_of_date="2026-10-31")
    rules = summary["rules"]

    def find(substr: str) -> dict:
        matches = [r for r in rules if substr in r["merchant_norm"]]
        assert matches, f"Expected recurring rule matching '{substr}', found: {[r['merchant_norm'] for r in rules]}"
        return matches[0]

    salary = find("salary")
    assert salary["direction"] == "income"
    assert salary["cadence"] == "monthly"
    assert salary["next_expected_date"] == "2026-11-01"
    assert salary["typical_amount_paise"] > 0

    rent = find("rent")
    assert rent["direction"] == "expense"
    assert rent["cadence"] == "monthly"
    assert rent["next_expected_date"] == "2026-11-02"
    assert rent["typical_amount_paise"] == -1200000

    emi = find("home loan emi")
    assert emi["direction"] == "expense"
    assert emi["cadence"] == "monthly"
    assert emi["next_expected_date"] == "2026-11-05"
    assert emi["typical_amount_paise"] == -800000

    elec = find("bescom electricity bill")
    assert elec["cadence"] == "monthly"
    assert elec["next_expected_date"] == "2026-11-10"

    broadband = find("jiofiber")
    assert broadband["cadence"] == "monthly"
    assert broadband["next_expected_date"] == "2026-11-12"
    assert broadband["typical_amount_paise"] == -99900

    netflix = find("netflix")
    assert netflix["cadence"] == "monthly"
    assert netflix["next_expected_date"] == "2026-11-18"
    assert netflix["typical_amount_paise"] == -49900

    spotify = find("spotify")
    assert spotify["cadence"] == "monthly"
    assert spotify["next_expected_date"] == "2026-11-21"
    assert spotify["typical_amount_paise"] == -11900

    milkbasket = find("milkbasket")
    assert milkbasket["cadence"] == "weekly"
    assert milkbasket["next_expected_date"] > "2026-10-31"
    assert milkbasket["typical_amount_paise"] == -35000

    # Irregular daily merchants must NOT be falsely flagged
    for noisy in ("swiggy", "zomato", "uber", "chai point"):
        assert not any(noisy in r["merchant_norm"] for r in rules), f"False positive recurring: {noisy}"

    # All linked historical recurring rows have is_recurring = 1
    linked = conn.execute("SELECT COUNT(*) FROM transactions WHERE is_recurring = 1").fetchone()[0]
    assert linked >= 50


def test_confirm_and_dismiss_persist_and_unlink_transactions(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)
    rules = list_recurring_summary(conn, as_of_date="2026-10-31")["rules"]
    rent = next(r for r in rules if "rent" in r["merchant_norm"])
    spotify = next(r for r in rules if "spotify" in r["merchant_norm"])

    update_rule(conn, rent["id"], status="confirmed", as_of_date="2026-10-31")
    update_rule(conn, spotify["id"], status="dismissed", as_of_date="2026-10-31")

    # Spotify transactions should now be unlinked
    spotify_linked = conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE LOWER(merchant_norm) LIKE '%spotify%' AND is_recurring = 1"
    ).fetchone()[0]
    assert spotify_linked == 0

    # Re-detecting preserves both user decisions
    res = detect_recurring(conn, as_of_date="2026-10-31")
    assert res.preserved_user_rules >= 2
    refreshed = {r["id"]: r for r in list_recurring_summary(conn, as_of_date="2026-10-31")["rules"]}
    assert refreshed[rent["id"]]["status"] == "confirmed"
    assert refreshed[spotify["id"]]["status"] == "dismissed"


def test_recurring_api_crud_and_explicit_as_of_date(client: TestClient) -> None:
    load = client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    assert load.status_code == 200

    rec = client.get("/api/recurring")
    assert rec.status_code == 200
    body = rec.json()
    assert body["active_monthly_income_paise"] > 0
    assert body["active_monthly_expense_paise"] > 0
    assert len(body["rules"]) >= 7

    # Create manual recurring rule
    created = client.post(
        "/api/recurring",
        json={
            "label": "Mutual Fund SIP",
            "direction": "expense",
            "cadence": "monthly",
            "typical_amount_paise": 500000,
            "next_expected_date": "2026-11-15",
            "category": "Investments",
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    assert created.json()["status"] == "confirmed"

    # Confirm/dismiss/delete roundtrip
    patched = client.patch(f"/api/recurring/{rid}", json={"status": "dismissed"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "dismissed"

    deleted = client.delete(f"/api/recurring/{rid}")
    assert deleted.status_code == 200
    assert client.delete(f"/api/recurring/{rid}").status_code == 404
