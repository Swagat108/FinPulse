"""Local SQLite storage layer for FinPulse.

Uses Python stdlib sqlite3 so the prototype requires zero database servers and
stays 100% local. Keep SQL standard so it can be swapped for PostgreSQL later.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app import config

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    as_of_date TEXT NOT NULL,
    current_balance_paise INTEGER NOT NULL DEFAULT 0,
    safety_limit_paise INTEGER NOT NULL DEFAULT 500000,
    monthly_income_paise INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'INR'
);

CREATE TABLE IF NOT EXISTS import_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    imported_as_of_date TEXT NOT NULL,
    total_rows INTEGER NOT NULL,
    inserted_rows INTEGER NOT NULL,
    duplicate_rows INTEGER NOT NULL,
    rejected_rows INTEGER NOT NULL,
    column_mapping_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tx_date TEXT NOT NULL,
    description TEXT NOT NULL,
    merchant_norm TEXT NOT NULL,
    amount_paise INTEGER NOT NULL,
    balance_after_paise INTEGER,
    tx_type TEXT NOT NULL CHECK (tx_type IN ('debit', 'credit')),
    category TEXT NOT NULL DEFAULT 'Uncategorized',
    category_source TEXT NOT NULL DEFAULT 'none' CHECK (category_source IN ('none', 'rule', 'ml', 'user')),
    category_confidence REAL,
    is_refund_or_transfer INTEGER NOT NULL DEFAULT 0 CHECK (is_refund_or_transfer IN (0, 1)),
    is_recurring INTEGER NOT NULL DEFAULT 0 CHECK (is_recurring IN (0, 1)),
    recurring_group_id INTEGER,
    import_batch_id INTEGER REFERENCES import_batches(id) ON DELETE SET NULL,
    dedupe_hash TEXT NOT NULL UNIQUE,
    needs_review INTEGER NOT NULL DEFAULT 0 CHECK (needs_review IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(tx_date);
CREATE INDEX IF NOT EXISTS idx_tx_merchant ON transactions(merchant_norm);
CREATE INDEX IF NOT EXISTS idx_tx_category ON transactions(category);

CREATE TABLE IF NOT EXISTS category_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    merchant_norm TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    created_as_of_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recurring_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    merchant_norm TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('income', 'expense')),
    cadence TEXT NOT NULL CHECK (cadence IN ('weekly', 'biweekly', 'monthly', 'quarterly')),
    typical_amount_paise INTEGER NOT NULL,
    day_of_month INTEGER,
    next_expected_date TEXT,
    status TEXT NOT NULL DEFAULT 'detected' CHECK (status IN ('detected', 'confirmed', 'dismissed')),
    is_manual INTEGER NOT NULL DEFAULT 0 CHECK (is_manual IN (0, 1)),
    category TEXT NOT NULL DEFAULT 'Uncategorized'
);

CREATE TABLE IF NOT EXISTS planned_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    item_date TEXT NOT NULL,
    amount_paise INTEGER NOT NULL,
    item_type TEXT NOT NULL CHECK (item_type IN ('income', 'bill', 'planned_expense')),
    category TEXT NOT NULL DEFAULT 'Planned'
);

CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    target_amount_paise INTEGER NOT NULL,
    current_saved_paise INTEGER NOT NULL DEFAULT 0,
    target_date TEXT
);

CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    ran_as_of_date TEXT NOT NULL,
    training_seconds REAL,
    sample_count INTEGER,
    metrics_json TEXT
);
"""


def resolve_db_path(db_path: Path | str | None = None) -> Path:
    path = Path(db_path) if db_path is not None else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    resolved = resolve_db_path(db_path)
    conn = sqlite3.connect(str(resolved), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_conn(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> Path:
    resolved = resolve_db_path(db_path)
    with get_conn(resolved) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            """
            INSERT OR IGNORE INTO settings (
                id, as_of_date, current_balance_paise, safety_limit_paise, monthly_income_paise
            ) VALUES (1, ?, 0, ?, 0)
            """,
            (config.DEFAULT_AS_OF_DATE, config.DEFAULT_SAFETY_LIMIT_PAISE),
        )
    return resolved


def get_settings(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO settings (
                id, as_of_date, current_balance_paise, safety_limit_paise, monthly_income_paise
            ) VALUES (1, ?, 0, ?, 0)
            """,
            (config.DEFAULT_AS_OF_DATE, config.DEFAULT_SAFETY_LIMIT_PAISE),
        )
        row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    return dict(row)


def update_settings(
    conn: sqlite3.Connection,
    *,
    as_of_date: str | None = None,
    current_balance_paise: int | None = None,
    safety_limit_paise: int | None = None,
    monthly_income_paise: int | None = None,
) -> dict:
    current = get_settings(conn)
    new_as_of = as_of_date if as_of_date is not None else current["as_of_date"]
    new_bal = (
        current_balance_paise
        if current_balance_paise is not None
        else current["current_balance_paise"]
    )
    new_limit = (
        safety_limit_paise
        if safety_limit_paise is not None
        else current["safety_limit_paise"]
    )
    new_income = (
        monthly_income_paise
        if monthly_income_paise is not None
        else current["monthly_income_paise"]
    )
    conn.execute(
        """
        UPDATE settings
        SET as_of_date = ?, current_balance_paise = ?, safety_limit_paise = ?, monthly_income_paise = ?
        WHERE id = 1
        """,
        (new_as_of, new_bal, new_limit, new_income),
    )
    return get_settings(conn)


def wipe_all_tables(conn: sqlite3.Connection) -> dict[str, int]:
    """Delete all user financial records and reset settings to defaults."""
    counts: dict[str, int] = {}
    for table in (
        "transactions",
        "import_batches",
        "category_overrides",
        "recurring_rules",
        "planned_items",
        "goals",
        "model_runs",
    ):
        cur = conn.execute(f"DELETE FROM {table}")
        counts[table] = cur.rowcount if cur.rowcount is not None else 0

    conn.execute(
        """
        UPDATE settings
        SET as_of_date = ?, current_balance_paise = 0, safety_limit_paise = ?, monthly_income_paise = 0
        WHERE id = 1
        """,
        (config.DEFAULT_AS_OF_DATE, config.DEFAULT_SAFETY_LIMIT_PAISE),
    )
    return counts


def record_import_batch(
    conn: sqlite3.Connection,
    *,
    filename: str,
    imported_as_of_date: str,
    total_rows: int,
    inserted_rows: int,
    duplicate_rows: int,
    rejected_rows: int,
    column_mapping: dict,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO import_batches (
            filename, imported_as_of_date, total_rows, inserted_rows,
            duplicate_rows, rejected_rows, column_mapping_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            filename,
            imported_as_of_date,
            total_rows,
            inserted_rows,
            duplicate_rows,
            rejected_rows,
            json.dumps(column_mapping),
        ),
    )
    return int(cur.lastrowid)
