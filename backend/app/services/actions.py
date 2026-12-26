"""Smart Action Engine — proposes, simulates, safety-checks, and ranks shortfall actions.

Hard safety rules (non-negotiable):
- NEVER suggest skipping, missing, or cancelling an EMI, Rent, or mandatory bill.
- Any proposed due-date change MUST explicitly state "only if the provider allows it".
- Every candidate action runs through the exact same `whatif.simulate_pure()` engine.
- Actions are ranked strictly by revised lowest balance (highest cushion first).
- Informational tool only, not financial advice.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from typing import Any

from app import db
from app.money import format_inr
from app.services.alerts import evaluate_alerts
from app.services.backtest import run_rolling_origin_backtest
from app.services.forecast import (
    DEFAULT_HORIZON_DAYS,
    expand_scheduled_events,
    forecast_variable_spend,
    get_daily_variable_spend_series,
    run_daily_forecast,
)
from app.services.health import compute_health_indicators
from app.services.whatif import simulate_pure

_FORBIDDEN_PHRASES = ("skip emi", "skip bill", "skip rent", "miss payment", "stop paying")


def _passes_safety_filter(title: str, description: str, adjustment: dict[str, Any]) -> bool:
    """Reject any unsafe action targeting essential payments or omitting provider wording."""
    text = f"{title} {description}".lower()
    if any(bad in text for bad in _FORBIDDEN_PHRASES):
        return False
    if adjustment.get("type") == "cancel_payment":
        return False  # Never propose cancelling recurring obligations automatically
    if adjustment.get("type") == "move_payment":
        if "only if the provider allows it" not in text:
            return False
    return True


def propose_and_rank_actions(
    conn: sqlite3.Connection,
    *,
    as_of_date: str | None = None,
    start_date: str | None = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
) -> dict[str, Any]:
    """Detect shortfall, propose 2–3 safe actions, simulate each via What-If, and rank."""
    settings = db.get_settings(conn)
    effective_as_of = as_of_date or settings["as_of_date"]
    effective_start = start_date or (dt.date.fromisoformat(effective_as_of) + dt.timedelta(days=1)).isoformat()

    _dates, var_history = get_daily_variable_spend_series(conn, end_date=effective_as_of)
    var_fc = forecast_variable_spend(var_history, horizon_days)

    daily_err = 0
    if len(var_history) >= 14:
        bt = run_rolling_origin_backtest(var_history)
        if bt["origin_count"] > 0:
            if var_fc.method_used == "holt_winters" and bt["holt_winters_mae_paise"] is not None:
                daily_err = int(bt["holt_winters_mae_paise"])
            elif bt["simple_average_mae_paise"] is not None:
                daily_err = int(bt["simple_average_mae_paise"])

    events = expand_scheduled_events(
        conn,
        start_date=effective_start,
        horizon_days=horizon_days,
        as_of_date=effective_as_of,
    )
    opening_bal = int(settings["current_balance_paise"])
    safety_limit = int(settings["safety_limit_paise"])

    base_days = run_daily_forecast(
        opening_balance_paise=opening_bal,
        start_date=effective_start,
        horizon_days=horizon_days,
        scheduled_events=events,
        daily_variable_spend_paise=var_fc.daily_paise,
        daily_error_spread_paise=daily_err,
    )
    base_alerts = evaluate_alerts(base_days, safety_limit)

    if not base_alerts["has_alert"]:
        return {
            "as_of_date": effective_as_of,
            "horizon_days": horizon_days,
            "shortfall_detected": False,
            "shortfall_below_limit_paise": 0,
            "baseline_lowest_balance_paise": base_alerts["lowest_balance_paise"],
            "baseline_ending_balance_paise": base_days[-1].closing_balance_paise if base_days else opening_bal,
            "top_discretionary_categories": [],
            "driving_payments": [],
            "actions": [],
            "disclaimer": "Informational options only, not financial advice.",
            "summary": "No safety-limit shortfall detected in the forecast window — no corrective actions needed.",
        }

    health = compute_health_indicators(conn, as_of_date=effective_as_of, window_days=31)
    discretionary = health["discretionary_breakdown"]
    total_var_fc = sum(var_fc.daily_paise)
    shortfall = max(0, int(base_alerts["shortfall_below_limit_paise"]))

    candidates: list[dict[str, Any]] = []

    # Candidate 1: Trim top discretionary category (safe reduction, capped to sensible range)
    if discretionary:
        top_cat = discretionary[0]
        cat_amt = int(top_cat["amount_paise"])
        cut_paise = max(100000, min(cat_amt // 2, shortfall if shortfall > 0 else cat_amt // 4))
        cut_paise = min(cut_paise, total_var_fc) if total_var_fc > 0 else 0
        if cut_paise > 0:
            candidates.append(
                {
                    "id": "trim_top_discretionary",
                    "title": f"Reduce {top_cat['category']} spending by {format_inr(cut_paise)}",
                    "description": (
                        f"Your top discretionary category over the last 31 days is {top_cat['category']} "
                        f"({format_inr(cat_amt)}). Trimming {format_inr(cut_paise)} over days 1–{horizon_days} "
                        f"directly cushions your lowest projected balance (estimate)."
                    ),
                    "adjustment": {
                        "type": "spending_reduction",
                        "total_reduction_paise": cut_paise,
                        "start_day": 1,
                        "end_day": horizon_days,
                    },
                }
            )

    # Candidate 2: Balanced daily variable spend cap (20% reduction or exact shortfall)
    if total_var_fc > 0:
        cap_20 = max(100000, int(total_var_fc * 0.25))
        cap_paise = min(total_var_fc, max(cap_20, shortfall) if shortfall <= int(total_var_fc * 0.45) else int(total_var_fc * 0.35))
        if cap_paise > 0:
            per_day = cap_paise // max(1, horizon_days)
            candidates.append(
                {
                    "id": "variable_spend_cap",
                    "title": f"Trim daily variable spend by ~{format_inr(per_day)}/day",
                    "description": (
                        f"Lower non-essential variable spending by {format_inr(cap_paise)} total across "
                        f"days 1–{horizon_days} (~{format_inr(per_day)}/day). Keeps every EMI and bill paid on time."
                    ),
                    "adjustment": {
                        "type": "spending_reduction",
                        "total_reduction_paise": cap_paise,
                        "start_day": 1,
                        "end_day": horizon_days,
                    },
                }
            )

    # Candidate 3: Move the largest upcoming scheduled bill slightly later (ONLY if provider allows!)
    breach_idx = base_alerts["first_breach_day_index"] or horizon_days
    move_target = next(
        (
            e
            for e in sorted(events, key=lambda ev: ev.amount_paise)
            if e.amount_paise < 0 and e.source == "recurring" and e.rule_id is not None and e.category not in ("EMI", "Rent")
        ),
        None,
    )
    if move_target is not None:
        new_day = min(horizon_days, max(breach_idx + 2, 20))
        candidates.append(
            {
                "id": "shift_bill_date",
                "title": f"Move {move_target.label} to forecast day {new_day} (only if the provider allows it)",
                "description": (
                    f"Request shifting the due date of {move_target.label} ({format_inr(move_target.amount_paise)}) "
                    f"to day {new_day} — only if the provider allows it. Do not skip or miss the payment."
                ),
                "adjustment": {
                    "type": "move_payment",
                    "rule_id": move_target.rule_id,
                    "new_day_index": new_day,
                },
            }
        )

    # Simulate each safe candidate through What-If engine
    evaluated: list[dict[str, Any]] = []
    for cand in candidates:
        if not _passes_safety_filter(cand["title"], cand["description"], cand["adjustment"]):
            continue
        sim = simulate_pure(
            opening_balance_paise=opening_bal,
            start_date=effective_start,
            horizon_days=horizon_days,
            safety_limit_paise=safety_limit,
            base_events=events,
            base_daily_variable_paise=var_fc.daily_paise,
            adjustments=[cand["adjustment"]],
            daily_error_spread_paise=daily_err,
            scenario_name=cand["title"],
        )
        evaluated.append(
            {
                "id": cand["id"],
                "title": cand["title"],
                "description": cand["description"],
                "adjustment": cand["adjustment"],
                "baseline_lowest_balance_paise": sim["baseline_lowest_balance_paise"],
                "revised_lowest_balance_paise": sim["scenario_lowest_balance_paise"],
                "lowest_delta_paise": sim["lowest_delta_paise"],
                "baseline_ending_balance_paise": sim["baseline_ending_balance_paise"],
                "revised_ending_balance_paise": sim["scenario_ending_balance_paise"],
                "ending_delta_paise": sim["ending_delta_paise"],
                "clears_alert": not sim["scenario_alerts"]["has_alert"],
                "revised_alert_severity": sim["scenario_alerts"]["severity"],
            }
        )

    # Rank by highest revised lowest balance (then alert cleared)
    evaluated.sort(
        key=lambda a: (a["revised_lowest_balance_paise"], 1 if a["clears_alert"] else 0),
        reverse=True,
    )
    ranked = evaluated[:3]
    for rank_idx, act in enumerate(ranked, start=1):
        act["rank"] = rank_idx

    return {
        "as_of_date": effective_as_of,
        "horizon_days": horizon_days,
        "shortfall_detected": True,
        "shortfall_below_limit_paise": shortfall,
        "baseline_lowest_balance_paise": base_alerts["lowest_balance_paise"],
        "baseline_ending_balance_paise": base_days[-1].closing_balance_paise if base_days else opening_bal,
        "top_discretionary_categories": discretionary[:4],
        "driving_payments": base_alerts["drivers"][:4],
        "actions": ranked,
        "disclaimer": "Informational options only, not financial advice. Never skip an EMI or mandatory bill.",
        "summary": (
            f"Generated and simulated {len(ranked)} ranked option(s) to address the projected "
            f"{format_inr(shortfall)} shortfall below your {format_inr(safety_limit)} safety limit (estimate)."
        ),
    }
