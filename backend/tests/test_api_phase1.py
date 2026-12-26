"""Integration tests for Phase 1 FastAPI endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "api_test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db(db_path)
    with TestClient(app) as tc:
        yield tc


def test_health_and_settings_roundtrip(client: TestClient) -> None:
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["offline_mode"] is True
    assert h.json()["bind_host"] == "127.0.0.1"

    put = client.put(
        "/api/settings",
        json={
            "as_of_date": "2026-10-20",
            "current_balance_paise": 2500000,
            "safety_limit_paise": 500000,
            "monthly_income_paise": 4500000,
        },
    )
    assert put.status_code == 200
    assert put.json()["as_of_date"] == "2026-10-20"
    assert put.json()["current_balance_paise"] == 2500000


def test_past_planned_items_excluded_by_default(client: TestClient) -> None:
    client.put("/api/settings", json={"as_of_date": "2026-10-20"})
    client.post(
        "/api/planned-items",
        json={
            "label": "Past Electricity Bill",
            "item_date": "2026-10-10",
            "amount_paise": -150000,
            "item_type": "bill",
        },
    )
    client.post(
        "/api/planned-items",
        json={
            "label": "Upcoming Internet Bill",
            "item_date": "2026-10-25",
            "amount_paise": -99900,
            "item_type": "bill",
        },
    )
    upcoming = client.get("/api/planned-items").json()
    assert len(upcoming) == 1
    assert upcoming[0]["label"] == "Upcoming Internet Bill"


def test_demo_load_and_wipe(client: TestClient) -> None:
    res = client.post("/api/demo/load", json={"fixture": "synthetic_6m", "wipe_existing": True})
    assert res.status_code == 200
    body = res.json()
    assert body["inserted_rows"] > 300

    txs = client.get("/api/transactions?limit=50")
    assert txs.status_code == 200
    assert txs.json()["total"] == body["inserted_rows"]

    wipe = client.delete("/api/data")
    assert wipe.status_code == 200
    assert client.get("/api/transactions").json()["total"] == 0


def test_upload_preview_and_commit_api(client: TestClient) -> None:
    csv_path = config.SYNTHETIC_DIR / "sample_bad_rows.csv"
    raw = csv_path.read_bytes()

    prev = client.post("/api/imports/preview", files={"file": ("sample.csv", raw, "text/csv")})
    assert prev.status_code == 200
    mapping = prev.json()["suggested_mapping"]

    imp = client.post(
        "/api/imports/commit",
        files={"file": ("sample.csv", raw, "text/csv")},
        data={"mapping_json": json.dumps(mapping), "as_of_date": "2026-10-31"},
    )
    assert imp.status_code == 200
    assert imp.json()["inserted_rows"] == 3
    assert imp.json()["rejected_rows"] == 6

    batches = client.get("/api/imports/batches").json()
    assert len(batches) == 1
    assert batches[0]["inserted_rows"] == 3
