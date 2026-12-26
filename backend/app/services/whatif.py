"""Non-mutating What-If cash-flow scenario simulation engine.

Reuses the exact same `run_daily_forecast()` and `evaluate_alerts()` functions
as the main forecast. NEVER modifies SQLite tables.

Supported adjustments:
- new_emi            (amount_paise, day_of_month, tenure_months)
- income_change      (delta_paise, day_of_month optional)
- spending_reduction (daily_reduction_paise or total_reduction_paise, start_day, end_day)
- one_time_expense   (amount_paise, date or day_index, label)
- move_payment       (rule_id or label, new_date or new_day_index)
- cancel_payment     (rule_id or label)
"""

from __future__ import annotations

import calendar
import datetime as dt
import sqlite3
from typing import Any

from app import db
from app.services.alerts import evaluate_alerts
from app.services.forecast import (
    DEFAULT_HORIZON_DAYS,
    ScheduledEvent,
    expand_scheduled_events,
    forecast_variable_spend,
    get_daily_variable_spend_series,
    run_daily_forecast,
)
from app.services.backtest import run_rolling_origin_backtest


def _dates_for_dom(start: dt.date, horizon_days: int, day_of_month: int, max_count: int | None = None) -> list[dt.date]:
    end = start + dt.timedelta(days=horizon_days - 1)
    out: list[dt.date] = []
    year, month = start.year, start.month
    for _ in range(18):
        max_day = calendar.monthrange(year, month)[1]
        cand = dt.date(year, month, min(max(1, day_of_month), max_day))
        if cand > end:
            break
        if cand >= start:
            out.append(cand)
            if max_count is not None and len(out) >= max_count:
                break
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return out


def _serialize_days(days: list) -> list[dict[str, Any]]:
    return [
        {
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
        for d in days
    ]


def simulate_pure(
    *,
    opening_balance_paise: int,
    start_date: str,
    horizon_days: int,
    safety_limit_paise: int,
    base_events: list[ScheduledEvent],
    base_daily_variable_paise: list[int],
    adjustments: list[dict[str, Any]],
    daily_error_spread_paise: int = 0,
    scenario_name: str = "What-If Scenario",
) -> dict[str, Any]:
    """Run baseline and adjusted scenario side-by-side without any DB access."""
    start = dt.date.fromisoformat(start_date)
    end = start + dt.timedelta(days=horizon_days - 1)

    base_days = run_daily_forecast(
        opening_balance_paise=opening_balance_paise,
        start_date=start_date,
        horizon_days=horizon_days,
        scheduled_events=base_events,
        daily_variable_spend_paise=base_daily_variable_paise,
        daily_error_spread_paise=daily_error_spread_paise,
    )
    base_alerts = evaluate_alerts(base_days, safety_limit_paise)

    # Clone events and variable spend strictly for non-mutating simulation
    scen_events: list[ScheduledEvent] = [
        ScheduledEvent(
            date=e.date,
            label=e.label,
            amount_paise=e.amount_paise,
            source=e.source,
            category=e.category,
            rule_id=e.rule_id,
            is_essential=e.is_essential,
        )
        for e in base_events
    ]
    scen_var = list(base_daily_variable_paise[:horizon_days])
    applied_notes: list[str] = []

    for adj in adjustments:
        kind = adj.get("type")

        if kind == "new_emi":
            amt = abs(int(adj["amount_paise"]))
            dom = int(adj["day_of_month"])
            tenure = int(adj.get("tenure_months") or 12)
            label = str(adj.get("label") or "New EMI (simulated)")
            emi_dates = _dates_for_dom(start, horizon_days, dom, max_count=tenure)
            for d in emi_dates:
                scen_events.append(
                    ScheduledEvent(
                        date=d.isoformat(),
                        label=label,
                        amount_paise=-amt,
                        source="whatif",
                        category="EMI",
                        is_essential=True,
                    )
                )
            applied_notes.append(f"Added EMI of {amt / 100:,.0f} INR on day {dom} ({tenure} mo tenure).")

        elif kind == "income_change":
            delta = int(adj["delta_paise"])
            dom = adj.get("day_of_month")
            label = str(adj.get("label") or ("Extra income (simulated)" if delta >= 0 else "Income reduction (simulated)"))
            if dom is not None:
                inc_dates = _dates_for_dom(start, horizon_days, int(dom))
            else:
                # Default to first scheduled income date in horizon, or day 1
                first_inc = next((e for e in scen_events if e.amount_paise > 0), None)
                inc_dates = [dt.date.fromisoformat(first_inc.date)] if first_inc else [start]
            for d in inc_dates:
                scen_events.append(
                    ScheduledEvent(
                        date=d.isoformat(),
                        label=label,
                        amount_paise=delta,
                        source="whatif",
                        category="Income",
                    )
                )
            applied_notes.append(f"Applied income change of {delta / 100:+,.0f} INR.")

        elif kind == "spending_reduction":
            s_day = max(1, int(adj.get("start_day") or 1))
            e_day = min(horizon_days, int(adj.get("end_day") or horizon_days))
            if e_day < s_day:
                raise ValueError("end_day must be >= start_day for spending_reduction.")
            span = (e_day - s_day) + 1
            if adj.get("daily_reduction_paise") is not None:
                per_day = abs(int(adj["daily_reduction_paise"]))
                for idx in range(s_day - 1, e_day):
                    scen_var[idx] = max(0, scen_var[idx] - per_day)
                applied_notes.append(f"Reduced daily variable spend by {per_day / 100:,.0f} INR on days {s_day}–{e_day}.")
            elif adj.get("total_reduction_paise") is not None:
                total_red = abs(int(adj["total_reduction_paise"]))
                base_daily_red, remainder = divmod(total_red, span)
                for offset, idx in enumerate(range(s_day - 1, e_day)):
                    cut = base_daily_red + (1 if offset < remainder else 0)
                    scen_var[idx] = max(0, scen_var[idx] - cut)
                applied_notes.append(f"Reduced total variable spend by {total_red / 100:,.0f} INR across days {s_day}–{e_day}.")
            else:
                raise ValueError("spending_reduction requires daily_reduction_paise or total_reduction_paise.")

        elif kind == "one_time_expense":
            amt = abs(int(adj["amount_paise"]))
            label = str(adj.get("label") or "One-time expense (simulated)")
            if adj.get("date"):
                ev_date = dt.date.fromisoformat(str(adj["date"]))
            else:
                day_idx = max(1, min(horizon_days, int(adj.get("day_index") or 1)))
                ev_date = start + dt.timedelta(days=day_idx - 1)
            if start <= ev_date <= end:
                scen_events.append(
                    ScheduledEvent(
                        date=ev_date.isoformat(),
                        label=label,
                        amount_paise=-amt,
                        source="whatif",
                        category="Planned",
                    )
                )
            applied_notes.append(f"Added one-time expense '{label}' of {amt / 100:,.0f} INR on {ev_date.isoformat()}.")

        elif kind == "move_payment":
            target_rule_id = adj.get("rule_id")
            target_label = str(adj.get("label") or "").strip().lower()
            if adj.get("new_date"):
                new_dt = dt.date.fromisoformat(str(adj["new_date"]))
            else:
                new_day_idx = max(1, min(horizon_days, int(adj.get("new_day_index") or horizon_days)))
                new_dt = start + dt.timedelta(days=new_day_idx - 1)

            moved_count = 0
            for ev in scen_events:
                if ev.amount_paise >= 0:
                    continue
                rule_match = target_rule_id is not None and ev.rule_id == int(target_rule_id)
                label_match = bool(target_label) and target_label in ev.label.lower()
                if rule_match or label_match:
                    ev.date = new_dt.isoformat()
                    moved_count += 1
                    break  # move the next upcoming occurrence
            if moved_count > 0:
                applied_notes.append(
                    f"Moved payment to {new_dt.isoformat()} (only if the provider allows it)."
                )
            else:
                applied_notes.append("No matching upcoming payment found to move.")

        elif kind == "cancel_payment":
            target_rule_id = adj.get("rule_id")
            target_label = str(adj.get("label") or "").strip().lower()
            before = len(scen_events)
            scen_events = [
                ev
                for ev in scen_events
                if not (
                    ev.amount_paise < 0
                    and (
                        (target_rule_id is not None and ev.rule_id == int(target_rule_id))
                        or (bool(target_label) and target_label in ev.label.lower())
                    )
                )
            ]
            removed = before - len(scen_events)
            applied_notes.append(f"Cancelled {removed} matching scheduled payment(s) in simulation.")
        else:
            raise ValueError(f"Unsupported adjustment type: {kind}")

    scen_days = run_daily_forecast(
        opening_balance_paise=opening_balance_paise,
        start_date=start_date,
        horizon_days=horizon_days,
        scheduled_events=scen_events,
        daily_variable_spend_paise=scen_var,
        daily_error_spread_paise=daily_error_spread_paise,
    )
    scen_alerts = evaluate_alerts(scen_days, safety_limit_paise)

    base_end = base_days[-1].closing_balance_paise if base_days else opening_balance_paise
    scen_end = scen_days[-1].closing_balance_paise if scen_days else opening_balance_paise

    return {
        "scenario_name": scenario_name,
        "start_date": start_date,
        "horizon_days": horizon_days,
        "safety_limit_paise": safety_limit_paise,
        "mutated_database": False,
        "applied_notes": applied_notes,
        "baseline_ending_balance_paise": base_end,
        "scenario_ending_balance_paise": scen_end,
        "ending_delta_paise": scen_end - base_end,
        "baseline_lowest_balance_paise": base_alerts["lowest_balance_paise"],
        "scenario_lowest_balance_paise": scen_alerts["lowest_balance_paise"],
        "lowest_delta_paise": scen_alerts["lowest_balance_paise"] - base_alerts["lowest_balance_paise"],
        "baseline_alerts": base_alerts,
        "scenario_alerts": scen_alerts,
        "baseline_days": _serialize_days(base_days),
        "scenario_days": _serialize_days(scen_days),
    }


def simulate_from_db(
    conn: sqlite3.Connection,
    *,
    adjustments: list[dict[str, Any]],
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    as_of_date: str | None = None,
    start_date: str | None = None,
    scenario_name: str = "What-If Scenario",
) -> dict[str, Any]:
    """Read current DB state (read-only!) and run non-mutating what-if simulation."""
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

    base_events = expand_scheduled_events(
        conn,
        start_date=effective_start,
        horizon_days=horizon_days,
        as_of_date=effective_as_of,
    )

    result = simulate_pure(
        opening_balance_paise=int(settings["current_balance_paise"]),
        start_date=effective_start,
        horizon_days=horizon_days,
        safety_limit_paise=int(settings["safety_limit_paise"]),
        base_events=base_events,
        base_daily_variable_paise=var_fc.daily_paise,
        adjustments=adjustments,
        daily_error_spread_paise=daily_err,
        scenario_name=scenario_name,
    )
    result["as_of_date"] = effective_as_of
    result["method_used"] = var_fc.method_used
    return result
