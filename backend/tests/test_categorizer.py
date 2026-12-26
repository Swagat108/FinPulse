"""Tests for hybrid rule + TF-IDF/LogReg categorisation and user corrections."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.categorizer import apply_user_correction, categorize_all, get_category_summary
from app.services.csv_import import compute_dedupe_hash, normalize_merchant
from app.services.demo import load_demo_fixture


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "cat_test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "cat_api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_rules_and_refund_transfer_not_income(conn, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="finpulse.categorizer"):
        load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)

    # Known rules
    swiggy = conn.execute(
        "SELECT category, category_source FROM transactions WHERE LOWER(merchant_norm) LIKE '%swiggy%' AND amount_paise < 0 LIMIT 1"
    ).fetchone()
    assert swiggy["category"] == "Food"
    assert swiggy["category_source"] == "rule"

    rent = conn.execute(
        "SELECT category, category_source FROM transactions WHERE LOWER(merchant_norm) LIKE '%rent%' LIMIT 1"
    ).fetchone()
    assert rent["category"] == "Rent"
    assert rent["category_source"] == "rule"

    emi = conn.execute(
        "SELECT category, category_source FROM transactions WHERE LOWER(merchant_norm) LIKE '%home loan emi%' LIMIT 1"
    ).fetchone()
    assert emi["category"] == "EMI"
    assert emi["category_source"] == "rule"

    spotify = conn.execute(
        "SELECT category, category_source FROM transactions WHERE LOWER(merchant_norm) LIKE '%spotify%' LIMIT 1"
    ).fetchone()
    assert spotify["category"] == "Subscriptions"
    assert spotify["category_source"] == "rule"

    netflix = conn.execute(
        "SELECT category, category_source FROM transactions WHERE LOWER(merchant_norm) LIKE '%netflix%' LIMIT 1"
    ).fetchone()
    assert netflix["category"] == "Subscriptions"
    assert netflix["category_source"] == "rule"

    salary = conn.execute(
        "SELECT category, is_refund_or_transfer FROM transactions WHERE LOWER(merchant_norm) LIKE '%salary%' LIMIT 1"
    ).fetchone()
    assert salary["category"] == "Income"
    assert salary["is_refund_or_transfer"] == 0

    # Refunds and transfers MUST NOT be Income
    refund = conn.execute(
        "SELECT category, is_refund_or_transfer FROM transactions WHERE LOWER(description) LIKE '%refund amazon%' LIMIT 1"
    ).fetchone()
    assert refund["category"] == "Refund"
    assert refund["is_refund_or_transfer"] == 1

    cashback = conn.execute(
        "SELECT category, is_refund_or_transfer FROM transactions WHERE LOWER(description) LIKE '%cashback credit swiggy%' LIMIT 1"
    ).fetchone()
    assert cashback["category"] == "Refund"
    assert cashback["is_refund_or_transfer"] == 1

    self_xfer = conn.execute(
        "SELECT category, is_refund_or_transfer FROM transactions WHERE LOWER(description) LIKE '%from self savings%' LIMIT 1"
    ).fetchone()
    assert self_xfer["category"] == "Transfer"
    assert self_xfer["is_refund_or_transfer"] == 1

    # Privacy check: no merchant names in logs
    log_text = " ".join(r.getMessage() for r in caplog.records).lower()
    assert "swiggy" not in log_text
    assert "landlord" not in log_text
    assert "salary" not in log_text


def test_unknown_positive_credit_goes_to_review(conn) -> None:
    desc = "UPI/98234123/ROHAN DESHMUKH/rohan@ybl"
    conn.execute(
        """
        INSERT INTO transactions (tx_date, description, merchant_norm, amount_paise, tx_type, dedupe_hash)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "2026-10-20",
            desc,
            normalize_merchant(desc),
            150000,
            "credit",
            compute_dedupe_hash("2026-10-20", desc, 150000, 0),
        ),
    )
    categorize_all(conn, as_of_date="2026-10-31")
    row = conn.execute("SELECT category, needs_review, category_source FROM transactions LIMIT 1").fetchone()
    assert row["category_source"] == "ml"
    assert row["needs_review"] == 1


def test_correction_persists_applies_to_matching_merchants_and_retrains(conn) -> None:
    load_demo_fixture(conn, "synthetic_6m", wipe_existing=True)

    target_rows = conn.execute(
        "SELECT id, merchant_norm FROM transactions WHERE LOWER(merchant_norm) LIKE '%suresh enterprises%'"
    ).fetchall()
    assert len(target_rows) >= 2
    tx_id = int(target_rows[0]["id"])
    merchant = target_rows[0]["merchant_norm"]

    res = apply_user_correction(conn, tx_id, "Groceries", as_of_date="2026-10-31")
    assert res["updated_transactions"] == len(target_rows)
    assert res["category"] == "Groceries"
    assert res["model_trained"] is True
    assert res["training_seconds"] >= 0.0

    # Every matching merchant transaction is updated & removed from review queue
    after_rows = conn.execute(
        "SELECT category, category_source, category_confidence, needs_review FROM transactions WHERE merchant_norm = ?",
        (merchant,),
    ).fetchall()
    assert all(r["category"] == "Groceries" for r in after_rows)
    assert all(r["category_source"] == "user" for r in after_rows)
    assert all(r["category_confidence"] == 1.0 for r in after_rows)
    assert all(r["needs_review"] == 0 for r in after_rows)

    # Re-running categoriser preserves user override
    categorize_all(conn, as_of_date="2026-10-31")
    still_rows = conn.execute(
        "SELECT category, category_source FROM transactions WHERE merchant_norm = ?",
        (merchant,),
    ).fetchall()
    assert all(r["category"] == "Groceries" and r["category_source"] == "user" for r in still_rows)

    # Measured model run recorded in SQLite
    summary = get_category_summary(conn)
    assert summary["last_model_run"] is not None
    assert summary["last_model_run"]["model_name"] == "tfidf_logreg"
    assert summary["user_corrected_count"] >= len(target_rows)


def test_categorisation_api_endpoints(client: TestClient) -> None:
    load = client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    assert load.status_code == 200

    cat_sum = client.get("/api/transactions/categories")
    assert cat_sum.status_code == 200
    body = cat_sum.json()
    assert body["total_transactions"] == load.json()["inserted_rows"]
    assert body["rule_matched_count"] > 200
    assert body["ml_classified_count"] > 0
    assert body["refunds_transfers_count"] >= 4
    assert body["last_model_run"] is not None

    # Find an ambiguous merchant row and correct via PATCH
    tx_list = client.get("/api/transactions?search=rahul%20sharma").json()
    assert tx_list["total"] >= 1
    first_id = tx_list["items"][0]["id"]

    patch = client.patch(f"/api/transactions/{first_id}/category", json={"category": "Food"})
    assert patch.status_code == 200
    assert patch.json()["updated_transactions"] >= 1
    assert patch.json()["category"] == "Food"

    # Bad category -> 400; missing tx -> 404
    assert client.patch(f"/api/transactions/{first_id}/category", json={"category": "InvalidCat"}).status_code == 400
    assert client.patch("/api/transactions/999999/category", json={"category": "Food"}).status_code == 404

    # Filter by user corrected
    user_txs = client.get("/api/transactions?category_source=user").json()
    assert user_txs["total"] == patch.json()["updated_transactions"]

    # Manual re-run works
    rerun = client.post("/api/transactions/categorize")
    assert rerun.status_code == 200
    assert rerun.json()["model_trained"] is True
