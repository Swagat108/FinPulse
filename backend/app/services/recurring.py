"""Recurring income & expense detection and rule management.

Design guarantees:
- Detects both income (e.g. salary) and expenses (rent, EMI, bills, subscriptions, weekly top-ups).
- Strips month tokens (e.g. "MAY", "JUN") when grouping so utility bills match across months.
- Never flags irregular daily merchants (Swiggy/Zomato/Uber/etc.) as recurring.
- All `next_expected_date` values are anchored to the explicit `as_of_date`
  — never system clock (`date.today()` / `datetime.now()`).
- Preserves user decisions (`confirmed`, `dismissed`, `is_manual`) on re-detection.
- Links matching transactions (`is_recurring=1`, `recurring_group_id=rule.id`) so the
  forecast engine excludes them from variable spend and counts them exactly once.
- Privacy rule: NEVER log transaction descriptions.
"""

from __future__ import annotations

import calendar
import datetime as dt
import logging
import re
import sqlite3
import statistics
from collections import defaultdict
from dataclasses import dataclass

from app.services.categorizer import NON_SPEND_CATEGORIES

logger = logging.getLogger("finpulse.recurring")

_MONTH_TOKEN_RE = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|"
    r"january|february|march|april|june|july|august|september|october|november|december)\b",
    re.IGNORECASE,
)
_MULTI_SPACE_RE = re.compile(r"\s+")

_CADENCE_TO_DAYS = {
    "weekly": 7,
    "biweekly": 14,
    "monthly": 30,
    "quarterly": 91,
}


@dataclass
class DetectionSummary:
    detected_new: int
    updated_existing: int
    preserved_user_rules: int
    total_active_rules: int
    linked_transactions: int


def recurring_signature(merchant_norm: str) -> str:
    """Normalize merchant key further by stripping month tokens for periodic bills."""
    cleaned = _MONTH_TOKEN_RE.sub(" ", merchant_norm.lower())
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned or merchant_norm.lower().strip()


def _pretty_label(signature: str) -> str:
    # Keep concise human-readable label (title case)
    words = signature.split()
    keep = words[:5] if len(words) > 5 else words
    label = " ".join(keep).title()
    # Restore common acronyms
    for acronym in ("Emi", "Hdfc", "Icici", "Sbi", "Bescom", "Mseb", "Neft", "Ach", "Upi", "Bil", "Pos"):
        label = re.sub(rf"\b{acronym}\b", acronym.upper(), label)
    return label[:80]


def _add_months(d: dt.date, months: int, target_day: int | None = None) -> dt.date:
    total_month = (d.month - 1) + months
    year = d.year + total_month // 12
    month = total_month % 12 + 1
    max_day = calendar.monthrange(year, month)[1]
    day = min(target_day if target_day is not None else d.day, max_day)
    return dt.date(year, month, day)


def advance_date(base: dt.date, cadence: str, day_of_month: int | None = None) -> dt.date:
    if cadence == "weekly":
        return base + dt.timedelta(days=7)
    if cadence == "biweekly":
        return base + dt.timedelta(days=14)
    if cadence == "monthly":
        return _add_months(base, 1, target_day=day_of_month)
    if cadence == "quarterly":
        return _add_months(base, 3, target_day=day_of_month)
    raise ValueError(f"Unsupported cadence: {cadence}")


def compute_next_expected_date(
    last_seen: dt.date,
    cadence: str,
    as_of_date: dt.date,
    *,
    day_of_month: int | None = None,
    allow_equal: bool = False,
) -> str:
    """Advance from `last_seen` by cadence until strictly > `as_of_date` (or >= if allow_equal)."""
    nxt = advance_date(last_seen, cadence, day_of_month=day_of_month)
    guard = 0
    while (nxt < as_of_date if allow_equal else nxt <= as_of_date) and guard < 240:
        nxt = advance_date(nxt, cadence, day_of_month=day_of_month)
        guard += 1
    return nxt.isoformat()


def _detect_cadence_and_amount(
    dates: list[dt.date],
    amounts_abs: list[int],
) -> tuple[str, int, int | None] | None:
    """Classify a sorted list of unique occurrence dates and absolute amounts (paise)."""
    if len(dates) < 2:
        return None

    gaps = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
    if not gaps:
        return None
    med_gap = float(statistics.median(gaps))

    # Recent window for typical amount (integer median of last <= 6 occurrences)
    recent_amounts = amounts_abs[-6:]
    typical_abs = int(round(statistics.median(recent_amounts)))
    if typical_abs <= 0:
        return None

    # Amount consistency via IQR/median or std/mean (allow slight bill drift & salary hikes)
    if len(recent_amounts) >= 2:
        mean_amt = statistics.mean(recent_amounts)
        stdev_amt = statistics.pstdev(recent_amounts)
        cv = stdev_amt / mean_amt if mean_amt > 0 else 1.0
    else:
        cv = 0.0

    # Weekly: ~7 days
    if 6 <= med_gap <= 8 and len(dates) >= 4:
        in_band = sum(1 for g in gaps if 5 <= g <= 9)
        if in_band / len(gaps) >= 0.75 and cv <= 0.25:
            return "weekly", typical_abs, None

    # Biweekly: ~14 days
    if 12 <= med_gap <= 16 and len(dates) >= 3:
        in_band = sum(1 for g in gaps if 11 <= g <= 17)
        if in_band / len(gaps) >= 0.75 and cv <= 0.25:
            return "biweekly", typical_abs, None

    # Monthly: ~28-31 days
    if 26 <= med_gap <= 35 and len(dates) >= 3:
        in_band = sum(1 for g in gaps if 25 <= g <= 36)
        doms = [d.day for d in dates]
        dom_spread = max(doms) - min(doms)
        if (in_band / len(gaps) >= 0.75 or dom_spread <= 5) and cv <= 0.30:
            dom = int(round(statistics.median(doms)))
            return "monthly", typical_abs, max(1, min(31, dom))

    # Quarterly: ~90 days
    if 80 <= med_gap <= 100 and len(dates) >= 2:
        in_band = sum(1 for g in gaps if 75 <= g <= 105)
        if in_band / len(gaps) >= 0.75 and cv <= 0.25:
            dom = int(round(statistics.median([d.day for d in dates])))
            return "quarterly", typical_abs, max(1, min(31, dom))

    return None


def _relink_transactions(conn: sqlite3.Connection) -> int:
    """Reset and relink all transactions matching active (detected/confirmed) rules."""
    conn.execute("UPDATE transactions SET is_recurring = 0, recurring_group_id = NULL")

    active_rules = conn.execute(
        """
        SELECT id, merchant_norm, direction
        FROM recurring_rules
        WHERE status IN ('detected', 'confirmed')
        """
    ).fetchall()
    if not active_rules:
        return 0

    rule_map: dict[tuple[str, str], int] = {
        (recurring_signature(r["merchant_norm"]), r["direction"]): int(r["id"])
        for r in active_rules
    }

    tx_rows = conn.execute(
        "SELECT id, merchant_norm, amount_paise, is_refund_or_transfer FROM transactions"
    ).fetchall()

    updates: list[tuple[int, int]] = []
    for tx in tx_rows:
        if tx["is_refund_or_transfer"] == 1:
            continue
        direction = "income" if int(tx["amount_paise"]) > 0 else "expense"
        sig = recurring_signature(tx["merchant_norm"])
        rule_id = rule_map.get((sig, direction))
        if rule_id is not None:
            updates.append((rule_id, int(tx["id"])))

    if updates:
        conn.executemany(
            "UPDATE transactions SET is_recurring = 1, recurring_group_id = ? WHERE id = ?",
            updates,
        )
    return len(updates)


def detect_recurring(conn: sqlite3.Connection, *, as_of_date: str) -> DetectionSummary:
    """Detect recurring income and expenses from transaction history."""
    as_of = dt.date.fromisoformat(as_of_date)

    # Fetch existing rules keyed by (signature, direction)
    existing_rows = conn.execute("SELECT * FROM recurring_rules").fetchall()
    existing_by_key: dict[tuple[str, str], sqlite3.Row] = {
        (recurring_signature(r["merchant_norm"]), r["direction"]): r
        for r in existing_rows
    }

    tx_rows = conn.execute(
        """
        SELECT id, tx_date, merchant_norm, amount_paise, category, is_refund_or_transfer
        FROM transactions
        WHERE is_refund_or_transfer = 0 AND tx_date <= ?
        ORDER BY tx_date ASC, id ASC
        """,
        (as_of_date,),
    ).fetchall()

    # Group by (recurring_signature, direction) -> date -> aggregated abs amount
    grouped: dict[tuple[str, str], dict[dt.date, int]] = defaultdict(dict)
    group_categories: dict[tuple[str, str], list[str]] = defaultdict(list)

    for row in tx_rows:
        cat = str(row["category"])
        if cat in ("Refund", "Transfer"):
            continue
        amt = int(row["amount_paise"])
        if amt == 0:
            continue
        direction = "income" if amt > 0 else "expense"
        # Do not treat unknown uncategorized credits unless they clearly repeat with steady amount
        sig = recurring_signature(str(row["merchant_norm"]))
        key = (sig, direction)
        d = dt.date.fromisoformat(row["tx_date"])
        # Keep the single largest occurrence on a given date to avoid same-day duplicates causing gap 0
        prev = grouped[key].get(d, 0)
        grouped[key][d] = max(prev, abs(amt))
        group_categories[key].append(cat)

    detected_new = 0
    updated_existing = 0
    preserved_user = 0

    for key, date_map in sorted(grouped.items()):
        sig, direction = key
        sorted_dates = sorted(date_map.keys())
        amounts_abs = [date_map[d] for d in sorted_dates]

        match = _detect_cadence_and_amount(sorted_dates, amounts_abs)
        if match is None:
            continue

        cadence, typical_abs, dom = match
        signed_amount = typical_abs if direction == "income" else -typical_abs
        next_date = compute_next_expected_date(
            sorted_dates[-1],
            cadence,
            as_of,
            day_of_month=dom,
            allow_equal=False,
        )
        cats = [c for c in group_categories[key] if c not in ("Uncategorized", "None")]
        if direction == "income":
            top_cat = "Income" if not cats or any(c == "Income" for c in cats) else statistics.mode(cats)
        else:
            expense_cats = [c for c in cats if c not in NON_SPEND_CATEGORIES]
            top_cat = statistics.mode(expense_cats) if expense_cats else "Bills"

        existing = existing_by_key.get(key)
        if existing is not None:
            if existing["status"] in ("confirmed", "dismissed") or existing["is_manual"] == 1:
                # Preserve user decision; only roll forward stale next_expected_date if confirmed
                if existing["status"] == "confirmed" and existing["is_manual"] == 0:
                    nxt = existing["next_expected_date"]
                    if not nxt or dt.date.fromisoformat(nxt) < as_of:
                        conn.execute(
                            "UPDATE recurring_rules SET next_expected_date = ? WHERE id = ?",
                            (next_date, existing["id"]),
                        )
                preserved_user += 1
                continue
            conn.execute(
                """
                UPDATE recurring_rules
                SET label = ?, cadence = ?, typical_amount_paise = ?,
                    day_of_month = ?, next_expected_date = ?, category = ?
                WHERE id = ?
                """,
                (_pretty_label(sig), cadence, signed_amount, dom, next_date, top_cat, existing["id"]),
            )
            updated_existing += 1
        else:
            conn.execute(
                """
                INSERT INTO recurring_rules (
                    label, merchant_norm, direction, cadence, typical_amount_paise,
                    day_of_month, next_expected_date, status, is_manual, category
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'detected', 0, ?)
                """,
                (_pretty_label(sig), sig, direction, cadence, signed_amount, dom, next_date, top_cat),
            )
            detected_new += 1

    linked = _relink_transactions(conn)
    active_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM recurring_rules WHERE status IN ('detected', 'confirmed')"
        ).fetchone()[0]
    )

    logger.info(
        "detect_recurring new=%d updated=%d preserved=%d active=%d linked=%d",
        detected_new,
        updated_existing,
        preserved_user,
        active_count,
        linked,
    )

    return DetectionSummary(
        detected_new=detected_new,
        updated_existing=updated_existing,
        preserved_user_rules=preserved_user,
        total_active_rules=active_count,
        linked_transactions=linked,
    )


def monthly_equivalent_paise(amount_paise: int, cadence: str) -> int:
    """Estimate monthly equivalent amount in integer paise for display summaries."""
    abs_amt = abs(amount_paise)
    if cadence == "weekly":
        val = (abs_amt * 52 + 6) // 12
    elif cadence == "biweekly":
        val = (abs_amt * 26 + 6) // 12
    elif cadence == "quarterly":
        val = (abs_amt + 1) // 3
    else:
        val = abs_amt
    return val if amount_paise >= 0 else -val


def list_recurring_summary(conn: sqlite3.Connection, *, as_of_date: str) -> dict:
    rows = conn.execute(
        """
        SELECT id, label, merchant_norm, direction, cadence, typical_amount_paise,
               day_of_month, next_expected_date, status, is_manual, category
        FROM recurring_rules
        ORDER BY
            CASE status WHEN 'confirmed' THEN 0 WHEN 'detected' THEN 1 ELSE 2 END,
            CASE direction WHEN 'income' THEN 0 ELSE 1 END,
            ABS(typical_amount_paise) DESC
        """
    ).fetchall()

    rules: list[dict] = []
    monthly_income = 0
    monthly_expense = 0
    confirmed_count = 0
    detected_count = 0
    dismissed_count = 0

    for r in rows:
        item = dict(r)
        item["is_manual"] = bool(item["is_manual"])
        # Ensure past next_expected_date is flagged/never treated as upcoming
        nxt = item["next_expected_date"]
        item["is_upcoming"] = bool(nxt and nxt >= as_of_date and item["status"] in ("detected", "confirmed"))
        if item["status"] == "confirmed":
            confirmed_count += 1
        elif item["status"] == "detected":
            detected_count += 1
        else:
            dismissed_count += 1

        if item["status"] in ("detected", "confirmed"):
            eq = monthly_equivalent_paise(int(item["typical_amount_paise"]), item["cadence"])
            if item["direction"] == "income":
                monthly_income += eq
            else:
                monthly_expense += abs(eq)
        rules.append(item)

    return {
        "as_of_date": as_of_date,
        "rules": rules,
        "active_monthly_income_paise": monthly_income,
        "active_monthly_expense_paise": monthly_expense,
        "confirmed_count": confirmed_count,
        "detected_count": detected_count,
        "dismissed_count": dismissed_count,
    }


def create_manual_rule(
    conn: sqlite3.Connection,
    *,
    label: str,
    direction: str,
    cadence: str,
    typical_amount_paise: int,
    next_expected_date: str,
    category: str,
    day_of_month: int | None = None,
) -> dict:
    signed_amt = abs(typical_amount_paise) if direction == "income" else -abs(typical_amount_paise)
    dom = day_of_month
    if dom is None and cadence in ("monthly", "quarterly"):
        dom = dt.date.fromisoformat(next_expected_date).day
    sig = recurring_signature(label)
    cur = conn.execute(
        """
        INSERT INTO recurring_rules (
            label, merchant_norm, direction, cadence, typical_amount_paise,
            day_of_month, next_expected_date, status, is_manual, category
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', 1, ?)
        """,
        (label.strip(), sig, direction, cadence, signed_amt, dom, next_expected_date, category.strip()),
    )
    _relink_transactions(conn)
    row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (cur.lastrowid,)).fetchone()
    out = dict(row)
    out["is_manual"] = bool(out["is_manual"])
    out["is_upcoming"] = True
    return out


def update_rule(
    conn: sqlite3.Connection,
    rule_id: int,
    *,
    status: str | None = None,
    label: str | None = None,
    typical_amount_paise: int | None = None,
    next_expected_date: str | None = None,
    category: str | None = None,
    as_of_date: str,
) -> dict:
    existing = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
    if existing is None:
        raise LookupError(f"Recurring rule {rule_id} not found.")

    new_status = status if status is not None else existing["status"]
    new_label = label.strip() if label is not None else existing["label"]
    new_cat = category.strip() if category is not None else existing["category"]
    new_next = next_expected_date if next_expected_date is not None else existing["next_expected_date"]
    if typical_amount_paise is not None:
        new_amt = (
            abs(typical_amount_paise)
            if existing["direction"] == "income"
            else -abs(typical_amount_paise)
        )
    else:
        new_amt = existing["typical_amount_paise"]

    conn.execute(
        """
        UPDATE recurring_rules
        SET status = ?, label = ?, typical_amount_paise = ?, next_expected_date = ?, category = ?
        WHERE id = ?
        """,
        (new_status, new_label, new_amt, new_next, new_cat, rule_id),
    )
    _relink_transactions(conn)
    row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
    out = dict(row)
    out["is_manual"] = bool(out["is_manual"])
    out["is_upcoming"] = bool(
        out["next_expected_date"]
        and out["next_expected_date"] >= as_of_date
        and out["status"] in ("detected", "confirmed")
    )
    return out


def delete_rule(conn: sqlite3.Connection, rule_id: int) -> None:
    cur = conn.execute("DELETE FROM recurring_rules WHERE id = ?", (rule_id,))
    if cur.rowcount == 0:
        raise LookupError(f"Recurring rule {rule_id} not found.")
    _relink_transactions(conn)
