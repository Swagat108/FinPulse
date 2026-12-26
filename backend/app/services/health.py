"""Financial health indicators with explicit formulas and edge-case honesty.

Indicators:
- Savings rate       = (total_income - total_expenses) / total_income * 100
- EMI-to-income      = total_emi / total_income * 100

Informational only — never financial advice. Returns `None` when income is zero
instead of dividing by zero or reporting a fake 0%.
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from app.money import format_inr

DISCRETIONARY_CATEGORIES = ("Food", "Shopping", "Entertainment", "Travel", "Subscriptions")


def compute_health_indicators(
    conn: sqlite3.Connection,
    *,
    as_of_date: str,
    window_days: int = 30,
) -> dict:
    end_dt = dt.date.fromisoformat(as_of_date)
    start_dt = end_dt - dt.timedelta(days=window_days - 1)
    start_str = start_dt.isoformat()

    rows = conn.execute(
        """
        SELECT amount_paise, category, is_refund_or_transfer
        FROM transactions
        WHERE tx_date >= ? AND tx_date <= ?
        """,
        (start_str, as_of_date),
    ).fetchall()

    total_income = 0
    total_expenses = 0
    total_emi = 0
    discretionary_by_cat: dict[str, int] = {}

    for r in rows:
        if r["is_refund_or_transfer"] == 1:
            continue
        cat = str(r["category"])
        if cat in ("Refund", "Transfer"):
            continue
        amt = int(r["amount_paise"])
        if amt > 0:
            total_income += amt
        elif amt < 0:
            abs_amt = abs(amt)
            total_expenses += abs_amt
            if cat == "EMI":
                total_emi += abs_amt
            if cat in DISCRETIONARY_CATEGORIES:
                discretionary_by_cat[cat] = discretionary_by_cat.get(cat, 0) + abs_amt

    net_savings = total_income - total_expenses

    if total_income > 0:
        savings_rate_pct = round((net_savings / total_income) * 100.0, 2)
        emi_ratio_pct = round((total_emi / total_income) * 100.0, 2)

        savings_formula = (
            f"({format_inr(total_income)} − {format_inr(total_expenses)}) "
            f"/ {format_inr(total_income)} × 100 = {savings_rate_pct:.2f}%"
        )
        emi_formula = (
            f"{format_inr(total_emi)} / {format_inr(total_income)} × 100 = {emi_ratio_pct:.2f}%"
        )

        if savings_rate_pct >= 20:
            savings_status = "healthy"
        elif savings_rate_pct >= 0:
            savings_status = "moderate"
        else:
            savings_status = "negative"

        if emi_ratio_pct <= 30:
            emi_status = "healthy"
        elif emi_ratio_pct <= 40:
            emi_status = "moderate"
        else:
            emi_status = "high"
    else:
        savings_rate_pct = None
        emi_ratio_pct = None
        savings_formula = "(income − expenses) / income × 100 — N/A (no income recorded in window)"
        emi_formula = "EMI / income × 100 — N/A (no income recorded in window)"
        savings_status = "unavailable"
        emi_status = "unavailable"

    discretionary_list = [
        {"category": cat, "amount_paise": amt}
        for cat, amt in sorted(discretionary_by_cat.items(), key=lambda x: -x[1])
    ]

    return {
        "as_of_date": as_of_date,
        "window_start": start_str,
        "window_end": as_of_date,
        "window_days": window_days,
        "total_income_paise": total_income,
        "total_expenses_paise": total_expenses,
        "net_savings_paise": net_savings,
        "total_emi_paise": total_emi,
        "savings_rate": {
            "label": "Savings Rate",
            "value_pct": savings_rate_pct,
            "status": savings_status,
            "formula_template": "(Total Income − Total Expenses) / Total Income × 100",
            "formula_evaluated": savings_formula,
            "note": "Informational metric; excludes refunds and internal transfers.",
        },
        "emi_to_income_ratio": {
            "label": "EMI-to-Income Ratio",
            "value_pct": emi_ratio_pct,
            "status": emi_status,
            "formula_template": "Total EMI Payments / Total Income × 100",
            "formula_evaluated": emi_formula,
            "note": "Informational metric only, not financial advice.",
        },
        "discretionary_breakdown": discretionary_list,
    }
