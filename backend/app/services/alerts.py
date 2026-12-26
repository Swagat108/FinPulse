"""Safety-limit alerts engine (first breach date, lowest balance, ranked drivers).

Pure logic operates on forecast days (integer paise) so it is reused identically by:
- /api/alerts
- /api/what-if (feature/what-if)
- /api/assistant (feature/assistant)
- /api/actions (feature/smart-actions)
"""

from __future__ import annotations

import sqlite3
from typing import Any

from app.money import format_inr
from app.services.forecast import DEFAULT_HORIZON_DAYS, ForecastDay, build_forecast_from_db


def _day_to_dict(d: ForecastDay | dict[str, Any]) -> dict[str, Any]:
    if isinstance(d, dict):
        return d
    return {
        "day_index": d.day_index,
        "date": d.date,
        "opening_balance_paise": d.opening_balance_paise,
        "scheduled_income_paise": d.scheduled_income_paise,
        "scheduled_payments_paise": d.scheduled_payments_paise,
        "variable_spend_paise": d.variable_spend_paise,
        "closing_balance_paise": d.closing_balance_paise,
        "lower_balance_paise": d.lower_balance_paise,
        "upper_balance_paise": d.upper_balance_paise,
        "events": [
            {
                "date": e.date,
                "label": e.label,
                "amount_paise": e.amount_paise,
                "source": e.source,
                "category": e.category,
                "rule_id": e.rule_id,
                "is_essential": e.is_essential,
            }
            for e in d.events
        ],
    }


def evaluate_alerts(
    forecast_days: list[ForecastDay] | list[dict[str, Any]],
    safety_limit_paise: int,
) -> dict[str, Any]:
    """Inspect forecast days and identify safety-limit breaches and top outflow drivers."""
    days = [_day_to_dict(d) for d in forecast_days]
    limit = int(safety_limit_paise)

    if not days:
        return {
            "has_alert": False,
            "severity": "ok",
            "safety_limit_paise": limit,
            "first_breach_date": None,
            "first_breach_day_index": None,
            "first_breach_balance_paise": None,
            "first_range_breach_date": None,
            "lowest_balance_paise": 0,
            "lowest_balance_date": None,
            "lowest_balance_day_index": None,
            "shortfall_below_limit_paise": 0,
            "drivers": [],
            "summary_message": "No forecast days available yet.",
            "alerts": [],
        }

    lowest = min(days, key=lambda d: int(d["closing_balance_paise"]))
    lowest_bal = int(lowest["closing_balance_paise"])
    lowest_date = str(lowest["date"])
    lowest_idx = int(lowest["day_index"])

    first_breach = next((d for d in days if int(d["closing_balance_paise"]) < limit), None)
    first_range_breach = next((d for d in days if int(d["lower_balance_paise"]) < limit), None)
    first_negative = next((d for d in days if int(d["closing_balance_paise"]) < 0), None)

    shortfall = max(0, limit - lowest_bal)

    # Identify driving outflows up to and including the first breach (or lowest day if safe)
    cutoff_idx = int(first_breach["day_index"]) if first_breach is not None else lowest_idx
    drivers: list[dict[str, Any]] = []
    var_total = 0

    for d in days:
        if int(d["day_index"]) > cutoff_idx:
            break
        var_total += int(d["variable_spend_paise"])
        for ev in d.get("events", []):
            amt = int(ev["amount_paise"])
            if amt < 0:
                drivers.append(
                    {
                        "label": str(ev["label"]),
                        "date": str(ev["date"]),
                        "amount_paise": amt,
                        "source": str(ev["source"]),
                        "category": str(ev["category"]),
                        "is_essential": bool(ev.get("is_essential", False)),
                    }
                )

    if var_total > 0:
        drivers.append(
            {
                "label": f"Estimated variable spending (days 1–{cutoff_idx})",
                "date": str(days[cutoff_idx - 1]["date"]),
                "amount_paise": -var_total,
                "source": "variable_forecast",
                "category": "Variable Spend",
                "is_essential": False,
            }
        )

    drivers.sort(key=lambda item: item["amount_paise"])  # most negative first
    top_drivers = drivers[:6]

    alerts: list[dict[str, Any]] = []

    if first_breach is not None:
        breach_date = str(first_breach["date"])
        breach_idx = int(first_breach["day_index"])
        breach_bal = int(first_breach["closing_balance_paise"])
        severity = "negative" if first_negative is not None else "breach"
        has_alert = True

        driver_labels = ", ".join(
            f"{dr['label']} ({format_inr(dr['amount_paise'])})" for dr in top_drivers[:3]
        )
        summary = (
            f"Estimate: balance is forecast to drop below your {format_inr(limit)} safety limit "
            f"on {breach_date} (day {breach_idx}, {format_inr(breach_bal)}), reaching a low of "
            f"{format_inr(lowest_bal)} on {lowest_date}."
        )
        if driver_labels:
            summary += f" Main drivers: {driver_labels}."

        alerts.append(
            {
                "code": "safety_limit_breach",
                "severity": severity,
                "title": (
                    f"Projected negative balance ({format_inr(lowest_bal)})"
                    if severity == "negative"
                    else f"Balance forecast below {format_inr(limit)} from day {breach_idx}"
                ),
                "date": breach_date,
                "day_index": breach_idx,
                "balance_paise": breach_bal,
                "message": summary,
            }
        )
    elif first_range_breach is not None:
        severity = "range_warning"
        has_alert = True
        rb_date = str(first_range_breach["date"])
        rb_idx = int(first_range_breach["day_index"])
        rb_bal = int(first_range_breach["lower_balance_paise"])
        summary = (
            f"Estimate: central balance stays above {format_inr(limit)} (low {format_inr(lowest_bal)} "
            f"on {lowest_date}), but the lower-bound estimate dips to {format_inr(rb_bal)} on {rb_date} (day {rb_idx})."
        )
        alerts.append(
            {
                "code": "lower_range_warning",
                "severity": severity,
                "title": f"Lower-range estimate dips below {format_inr(limit)}",
                "date": rb_date,
                "day_index": rb_idx,
                "balance_paise": rb_bal,
                "message": summary,
            }
        )
    else:
        severity = "ok"
        has_alert = False
        summary = (
            f"Estimate: balance stays above your {format_inr(limit)} safety limit across all "
            f"{len(days)} forecast days (lowest projected balance: {format_inr(lowest_bal)} on {lowest_date})."
        )

    return {
        "has_alert": has_alert,
        "severity": severity,
        "safety_limit_paise": limit,
        "first_breach_date": str(first_breach["date"]) if first_breach else None,
        "first_breach_day_index": int(first_breach["day_index"]) if first_breach else None,
        "first_breach_balance_paise": int(first_breach["closing_balance_paise"]) if first_breach else None,
        "first_range_breach_date": str(first_range_breach["date"]) if first_range_breach else None,
        "lowest_balance_paise": lowest_bal,
        "lowest_balance_date": lowest_date,
        "lowest_balance_day_index": lowest_idx,
        "shortfall_below_limit_paise": shortfall,
        "drivers": top_drivers,
        "summary_message": summary,
        "alerts": alerts,
    }


def get_alerts_from_db(
    conn: sqlite3.Connection,
    *,
    as_of_date: str | None = None,
    start_date: str | None = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
) -> dict[str, Any]:
    fc = build_forecast_from_db(
        conn,
        as_of_date=as_of_date,
        start_date=start_date,
        horizon_days=horizon_days,
        include_backtest=True,
    )
    evaluated = evaluate_alerts(fc["days"], fc["safety_limit_paise"])
    evaluated["as_of_date"] = fc["as_of_date"]
    evaluated["start_date"] = fc["start_date"]
    evaluated["horizon_days"] = fc["horizon_days"]
    evaluated["method_used"] = fc["method_used"]
    return evaluated
