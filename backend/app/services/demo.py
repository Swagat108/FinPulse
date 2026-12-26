"""Load synthetic/demo fixtures and wipe all user data.

Note: Expected outputs are NEVER hard-coded here. All demo fixtures contain
inputs only and are processed through the real CSV import and database layers.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app import config, db
from app.schemas import ColumnMapping, DemoLoadResponse
from app.services.categorizer import categorize_all
from app.services.csv_import import import_csv_bytes, normalize_merchant
from app.services.recurring import detect_recurring


def _fixture_dir() -> Path:
    return config.SYNTHETIC_DIR


def load_demo_fixture(
    conn: sqlite3.Connection,
    fixture: str = "synthetic_6m",
    *,
    wipe_existing: bool = True,
) -> DemoLoadResponse:
    if wipe_existing:
        db.wipe_all_tables(conn)

    synth_dir = _fixture_dir()
    if fixture == "synthetic_6m":
        csv_path = synth_dir / "bank_format_a.csv"
        if not csv_path.exists():
            raise FileNotFoundError(
                "Synthetic dataset not found. Run scripts/generate_synthetic.py first."
            )
        raw_bytes = csv_path.read_bytes()
        mapping = ColumnMapping(
            date_column="Date",
            description_column="Description",
            amount_mode="signed",
            amount_column="Amount",
            balance_column="Balance",
            header_row_index=0,
            date_dayfirst=False,
        )
        as_of = "2026-10-31"
        result = import_csv_bytes(conn, raw_bytes, csv_path.name, mapping, as_of_date=as_of)
        categorize_all(conn, as_of_date=as_of)
        detect_recurring(conn, as_of_date=as_of)

        current_balance = result.inferred_latest_balance_paise or 0
        db.update_settings(
            conn,
            as_of_date=as_of,
            current_balance_paise=current_balance,
            safety_limit_paise=config.DEFAULT_SAFETY_LIMIT_PAISE,
            monthly_income_paise=4800000,  # ₹48,000 typical monthly salary in synthetic dataset
        )

        conn.execute(
            """
            INSERT INTO goals (name, target_amount_paise, current_saved_paise, target_date)
            VALUES (?, ?, ?, ?)
            """,
            ("Emergency Fund (3 months)", 9000000, max(current_balance, 0), "2027-06-30"),
        )
        conn.execute(
            """
            INSERT INTO planned_items (label, item_date, amount_paise, item_type, category)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("Annual Bike Insurance Renewal", "2026-11-18", -320000, "bill", "Bills"),
        )
        return DemoLoadResponse(
            fixture="synthetic_6m",
            as_of_date=as_of,
            inserted_rows=result.inserted_rows,
            duplicate_rows=result.duplicate_rows,
            rejected_rows=result.rejected_rows,
            current_balance_paise=current_balance,
            safety_limit_paise=config.DEFAULT_SAFETY_LIMIT_PAISE,
            note="Loaded 6+ months of seeded synthetic bank data (seed=42).",
        )

    if fixture == "deck_30day":
        json_path = synth_dir / "deck_30day_fixture.json"
        if not json_path.exists():
            raise FileNotFoundError(
                "Deck fixture not found. Run scripts/generate_synthetic.py first."
            )
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        as_of = payload["as_of_date"]
        opening_balance = int(payload["opening_balance_paise"])
        safety_limit = int(payload["safety_limit_paise"])
        db.update_settings(
            conn,
            as_of_date=as_of,
            current_balance_paise=opening_balance,
            safety_limit_paise=safety_limit,
            monthly_income_paise=4500000,
        )
        # Seed recurring rules as inputs (NO expected outputs stored)
        for item in payload["recurring_inputs"]:
            conn.execute(
                """
                INSERT INTO recurring_rules (
                    label, merchant_norm, direction, cadence, typical_amount_paise,
                    day_of_month, next_expected_date, status, is_manual, category
                ) VALUES (?, ?, ?, 'monthly', ?, ?, ?, 'confirmed', 1, ?)
                """,
                (
                    item["label"],
                    normalize_merchant(item["label"]),
                    item["direction"],
                    int(item["amount_paise"]),
                    int(item["day_of_month"]),
                    item["date"],
                    item["category"],
                ),
            )
        return DemoLoadResponse(
            fixture="deck_30day",
            as_of_date=as_of,
            inserted_rows=0,
            duplicate_rows=0,
            rejected_rows=0,
            current_balance_paise=opening_balance,
            safety_limit_paise=safety_limit,
            note="Loaded pitch deck 30-day input fixture (no hard-coded outputs).",
        )

    raise ValueError(f"Unknown demo fixture: {fixture}")
