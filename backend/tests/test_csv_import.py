"""Tests for CSV preview, mapping, validation, dedupe, and privacy (no tx logs)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from app import config, db
from app.schemas import ColumnMapping
from app.services.csv_import import (
    CsvImportError,
    import_csv_bytes,
    normalize_merchant,
    parse_tx_date,
    preview_csv,
)


@pytest.fixture
def conn(tmp_path: Path):
    db_path = tmp_path / "test.db"
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        yield c


def test_normalize_merchant_strips_refs() -> None:
    norm = normalize_merchant("UPI/4283910293/SWIGGY BANGALORE/swiggy@icici")
    assert "swiggy" in norm
    assert "4283910293" not in norm
    assert "@" not in norm


def test_parse_tx_date_formats() -> None:
    assert parse_tx_date("2026-10-15") == "2026-10-15"
    assert parse_tx_date("15/10/2026", dayfirst=True) == "2026-10-15"
    assert parse_tx_date("15-Oct-2026", dayfirst=True) == "2026-10-15"
    assert parse_tx_date("2026-10-15 11:30:00") == "2026-10-15"
    with pytest.raises(ValueError):
        parse_tx_date("not-a-date")


def test_import_format_a_and_idempotent_reupload(conn, caplog: pytest.LogCaptureFixture) -> None:
    csv_path = config.SYNTHETIC_DIR / "bank_format_a.csv"
    assert csv_path.exists(), "Run scripts/generate_synthetic.py before pytest"
    raw = csv_path.read_bytes()

    preview = preview_csv(raw, "bank_format_a.csv")
    assert preview.suggested_mapping.amount_mode == "signed"
    assert preview.suggested_mapping.date_column == "Date"
    assert preview.suggested_mapping.description_column == "Description"
    assert preview.suggested_mapping.amount_column == "Amount"
    assert preview.total_data_rows > 300

    with caplog.at_level(logging.INFO, logger="finpulse.csv_import"):
        res1 = import_csv_bytes(
            conn, raw, "bank_format_a.csv", preview.suggested_mapping, as_of_date="2026-10-31"
        )
    assert res1.inserted_rows == preview.total_data_rows
    assert res1.duplicate_rows == 0
    assert res1.rejected_rows == 0

    # Privacy check: no transaction descriptions in logs
    log_text = " ".join(r.getMessage() for r in caplog.records).lower()
    assert "swiggy" not in log_text
    assert "zomato" not in log_text
    assert "salary" not in log_text
    assert "landlord" not in log_text

    # Re-uploading exact same file must insert ZERO rows
    res2 = import_csv_bytes(
        conn, raw, "bank_format_a.csv", preview.suggested_mapping, as_of_date="2026-10-31"
    )
    assert res2.inserted_rows == 0
    assert res2.duplicate_rows == res1.inserted_rows
    assert res2.rejected_rows == 0


def test_import_format_b_with_preamble_and_debit_credit(conn) -> None:
    csv_path = config.SYNTHETIC_DIR / "bank_format_b.csv"
    raw = csv_path.read_bytes()
    preview = preview_csv(raw, "bank_format_b.csv")
    assert preview.preamble_rows_skipped == 3
    assert preview.suggested_mapping.amount_mode == "debit_credit"
    assert preview.suggested_mapping.debit_column == "Withdrawal Amt."
    assert preview.suggested_mapping.credit_column == "Deposit Amt."

    res = import_csv_bytes(
        conn, raw, "bank_format_b.csv", preview.suggested_mapping, as_of_date="2026-10-31"
    )
    assert res.inserted_rows == preview.total_data_rows
    assert res.rejected_rows == 0

    # Re-upload Format B is idempotent
    res_again = import_csv_bytes(
        conn, raw, "bank_format_b.csv", preview.suggested_mapping, as_of_date="2026-10-31"
    )
    assert res_again.inserted_rows == 0
    assert res_again.duplicate_rows == res.inserted_rows


def test_rejected_rows_with_reasons_and_duplicate_within_file(conn) -> None:
    csv_path = config.SYNTHETIC_DIR / "sample_bad_rows.csv"
    raw = csv_path.read_bytes()
    mapping = ColumnMapping(
        date_column="Date",
        description_column="Description",
        amount_mode="debit_credit",
        debit_column="Debit",
        credit_column="Credit",
        balance_column="Balance",
        header_row_index=0,
        date_dayfirst=True,
    )
    res = import_csv_bytes(conn, raw, "sample_bad_rows.csv", mapping, as_of_date="2026-10-31")
    # 9 data rows: 3 valid (including 2 identical same-day Swiggy rows with distinct occurrence index),
    # 6 rejected (bad date, empty desc, both sides set, zero amount, bad amount text, bad balance)
    assert res.total_rows == 9
    assert res.inserted_rows == 3
    assert res.rejected_rows == 6
    reasons = " ".join(r.reason.lower() for r in res.rejected_details)
    assert "date" in reasons
    assert "description" in reasons
    assert "both debit and credit" in reasons
    assert "empty or zero" in reasons
    assert "unrecognized" in reasons

    # Re-uploading identical file does not duplicate any of the 3 valid rows
    res2 = import_csv_bytes(conn, raw, "sample_bad_rows.csv", mapping, as_of_date="2026-10-31")
    assert res2.inserted_rows == 0
    assert res2.duplicate_rows == 3


def test_empty_csv_raises() -> None:
    with pytest.raises(CsvImportError):
        preview_csv(b"", "empty.csv")
