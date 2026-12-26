"""Daily cash-flow forecast engine (integer paise).

Core equation for each forecast day d:
    closing[d] = opening[d] + scheduled_income[d] - scheduled_payments[d] - variable_spend[d]

Key guarantees:
- Recurring transactions (`is_recurring = 1`) are strictly excluded from the
  historical variable spend series so recurring payments are counted ONCE.
- Refunds and transfers are strictly excluded from variable spend history.
- Uses statsmodels Holt-Winters (`ExponentialSmoothing`, weekly seasonality=7)
  when history >= 28 days and non-degenerate; falls back honestly to simple average.
- Prediction range (lower / central / upper) comes from rolling-origin backtest
  errors of the exact same method — never invented hard-coded percentages.
- Explicit `as_of_date` and `start_date` — never calls system clock.
"""

from __future__ import annotations

import datetime as dt
import math
import sqlite3
import time
import warnings
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from app import db
from app.services.recurring import advance_date

MIN_HOLT_WINTERS_DAYS = 28
SEASONAL_PERIODS = 7
DEFAULT_HORIZON_DAYS = 30
MAX_HISTORY_TAIL_DAYS = 30


@dataclass
class ScheduledEvent:
    date: str
    label: str
    amount_paise: int  # positive = income, negative = payment
    source: str        # "recurring" | "planned" | "whatif"
    category: str = "General"
    rule_id: int | None = None
    is_essential: bool = False


@dataclass
class VariableSpendForecast:
    daily_paise: list[int]
    method_used: str          # "holt_winters" | "simple_average" | "explicit"
    fallback_reason: str | None
    fit_seconds: float
    history_days: int


@dataclass
class ForecastDay:
    day_index: int
    date: str
    opening_balance_paise: int
    scheduled_income_paise: int
    scheduled_payments_paise: int
    variable_spend_paise: int
    closing_balance_paise: int
    lower_balance_paise: int
    upper_balance_paise: int
    events: list[ScheduledEvent] = field(default_factory=list)


def forecast_simple_average(daily_history_paise: list[int], horizon_days: int) -> list[int]:
    if horizon_days <= 0:
        return []
    if not daily_history_paise:
        return [0] * horizon_days
    mean_val = int(round(sum(daily_history_paise) / len(daily_history_paise)))
    mean_val = max(0, mean_val)
    return [mean_val] * horizon_days


def forecast_variable_spend(
    daily_history_paise: list[int],
    horizon_days: int,
    *,
    force_method: str | None = None,
) -> VariableSpendForecast:
    """Forecast daily variable spend (non-negative integer paise).

    Default uses Holt-Winters with additive weekly seasonality (period=7) when
    history >= 28 days and non-constant; otherwise falls back to simple average.
    """
    n = len(daily_history_paise)
    if horizon_days <= 0:
        return VariableSpendForecast([], "simple_average", "Horizon is zero.", 0.0, n)

    if force_method == "simple_average":
        t0 = time.perf_counter()
        vals = forecast_simple_average(daily_history_paise, horizon_days)
        return VariableSpendForecast(vals, "simple_average", None, round(time.perf_counter() - t0, 6), n)

    if n < MIN_HOLT_WINTERS_DAYS:
        vals = forecast_simple_average(daily_history_paise, horizon_days)
        return VariableSpendForecast(
            vals,
            "simple_average",
            f"Thin history ({n} days < {MIN_HOLT_WINTERS_DAYS} required for weekly Holt-Winters).",
            0.0,
            n,
        )

    arr = np.asarray(daily_history_paise, dtype=np.float64)
    if float(np.std(arr)) == 0.0:
        vals = forecast_simple_average(daily_history_paise, horizon_days)
        return VariableSpendForecast(
            vals,
            "simple_average",
            "Constant variable spend history (zero variance).",
            0.0,
            n,
        )

    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                arr,
                trend=None,
                seasonal="add",
                seasonal_periods=SEASONAL_PERIODS,
                initialization_method="estimated",
            )
            fitted = model.fit(optimized=True)
            raw_pred = fitted.forecast(horizon_days)
        elapsed = round(time.perf_counter() - t0, 6)

        if not np.all(np.isfinite(raw_pred)):
            raise ValueError("Non-finite Holt-Winters forecast values.")

        preds = [max(0, int(round(float(v)))) for v in raw_pred]
        return VariableSpendForecast(preds, "holt_winters", None, elapsed, n)
    except Exception as exc:
        elapsed = round(time.perf_counter() - t0, 6)
        vals = forecast_simple_average(daily_history_paise, horizon_days)
        return VariableSpendForecast(
            vals,
            "simple_average",
            f"Holt-Winters fit fallback ({type(exc).__name__}).",
            elapsed,
            n,
        )


def expand_scheduled_events(
    conn: sqlite3.Connection,
    *,
    start_date: str,
    horizon_days: int,
    as_of_date: str,
) -> list[ScheduledEvent]:
    """Expand active recurring rules and upcoming planned items into dated events.

    Past items strictly before `start_date` are never surfaced as upcoming.
    """
    start = dt.date.fromisoformat(start_date)
    end = start + dt.timedelta(days=horizon_days - 1)
    as_of = dt.date.fromisoformat(as_of_date)

    events: list[ScheduledEvent] = []

    rec_rows = conn.execute(
        """
        SELECT id, label, direction, cadence, typical_amount_paise,
               day_of_month, next_expected_date, status, category
        FROM recurring_rules
        WHERE status IN ('detected', 'confirmed')
        """
    ).fetchall()

    for r in rec_rows:
        nxt_str = r["next_expected_date"]
        if not nxt_str:
            continue
        cur = dt.date.fromisoformat(nxt_str)
        cadence = str(r["cadence"])
        dom = int(r["day_of_month"]) if r["day_of_month"] is not None else None
        # Never emit a bill from before as_of_date
        guard = 0
        while cur < max(start, as_of) and guard < 240:
            cur = advance_date(cur, cadence, day_of_month=dom)
            guard += 1

        amt = int(r["typical_amount_paise"])
        cat = str(r["category"])
        is_essential = cat in ("EMI", "Rent", "Utilities", "Bills")
        guard2 = 0
        while cur <= end and guard2 < 120:
            if cur >= start:
                events.append(
                    ScheduledEvent(
                        date=cur.isoformat(),
                        label=str(r["label"]),
                        amount_paise=amt,
                        source="recurring",
                        category=cat,
                        rule_id=int(r["id"]),
                        is_essential=is_essential,
                    )
                )
            cur = advance_date(cur, cadence, day_of_month=dom)
            guard2 += 1

    # One-time planned items strictly within [max(start, as_of), end]
    lower_bound = max(start, as_of).isoformat()
    planned_rows = conn.execute(
        """
        SELECT id, label, item_date, amount_paise, item_type, category
        FROM planned_items
        WHERE item_date >= ? AND item_date <= ?
        ORDER BY item_date ASC, id ASC
        """,
        (lower_bound, end.isoformat()),
    ).fetchall()

    for p in planned_rows:
        cat = str(p["category"])
        is_essential = p["item_type"] == "bill" or cat in ("EMI", "Rent", "Utilities", "Bills")
        events.append(
            ScheduledEvent(
                date=str(p["item_date"]),
                label=str(p["label"]),
                amount_paise=int(p["amount_paise"]),
                source="planned",
                category=cat,
                rule_id=None,
                is_essential=is_essential,
            )
        )

    events.sort(key=lambda e: (e.date, 0 if e.amount_paise > 0 else 1, e.label))
    return events


def get_daily_variable_spend_series(
    conn: sqlite3.Connection,
    *,
    end_date: str,
) -> tuple[list[str], list[int]]:
    """Return continuous daily (dates, spend_paise) strictly excluding recurring, refunds & transfers."""
    rows = conn.execute(
        """
        SELECT tx_date, SUM(ABS(amount_paise)) AS spend_paise
        FROM transactions
        WHERE amount_paise < 0
          AND is_recurring = 0
          AND is_refund_or_transfer = 0
          AND category NOT IN ('Income', 'Refund', 'Transfer')
          AND tx_date <= ?
        GROUP BY tx_date
        ORDER BY tx_date ASC
        """,
        (end_date,),
    ).fetchall()

    if not rows:
        return [], []

    by_date = {r["tx_date"]: int(r["spend_paise"]) for r in rows}
    first = dt.date.fromisoformat(rows[0]["tx_date"])
    last = dt.date.fromisoformat(end_date)
    if first > last:
        return [], []

    dates: list[str] = []
    values: list[int] = []
    cur = first
    while cur <= last:
        iso = cur.isoformat()
        dates.append(iso)
        values.append(by_date.get(iso, 0))
        cur += dt.timedelta(days=1)
    return dates, values


def get_actual_balance_history(
    conn: sqlite3.Connection,
    *,
    end_date: str,
    tail_days: int = MAX_HISTORY_TAIL_DAYS,
) -> list[dict]:
    """Return recent daily closing balances from stored statements (if balance column exists)."""
    rows = conn.execute(
        """
        SELECT tx_date, balance_after_paise
        FROM transactions
        WHERE balance_after_paise IS NOT NULL AND tx_date <= ?
        ORDER BY tx_date ASC, id ASC
        """,
        (end_date,),
    ).fetchall()
    if not rows:
        return []
    last_by_date: dict[str, int] = {}
    for r in rows:
        last_by_date[r["tx_date"]] = int(r["balance_after_paise"])
    items = [{"date": d, "actual_balance_paise": b} for d, b in sorted(last_by_date.items())]
    return items[-tail_days:]


def run_daily_forecast(
    *,
    opening_balance_paise: int,
    start_date: str,
    horizon_days: int,
    scheduled_events: list[ScheduledEvent],
    daily_variable_spend_paise: list[int],
    daily_error_spread_paise: int = 0,
) -> list[ForecastDay]:
    """Pure deterministic daily balance projection (integer paise).

    Used identically by:
    - main cash-flow forecast
    - deterministic deck acceptance test
    - what-if simulation engine
    - smart action ranking engine
    """
    if len(daily_variable_spend_paise) < horizon_days:
        raise ValueError("daily_variable_spend_paise must cover horizon_days.")

    start = dt.date.fromisoformat(start_date)
    events_by_date: dict[str, list[ScheduledEvent]] = defaultdict(list)
    for ev in scheduled_events:
        events_by_date[ev.date].append(ev)

    days: list[ForecastDay] = []
    running_balance = int(opening_balance_paise)

    for idx in range(horizon_days):
        cur_date = (start + dt.timedelta(days=idx)).isoformat()
        day_events = events_by_date.get(cur_date, [])
        sched_in = sum(e.amount_paise for e in day_events if e.amount_paise > 0)
        sched_out = sum(abs(e.amount_paise) for e in day_events if e.amount_paise < 0)
        var_spend = max(0, int(daily_variable_spend_paise[idx]))

        opening = running_balance
        closing = opening + sched_in - sched_out - var_spend
        running_balance = closing

        # Cumulative uncertainty grows with sqrt(step) from empirical backtest error
        if daily_error_spread_paise > 0:
            cum_margin = int(round(daily_error_spread_paise * math.sqrt(idx + 1)))
        else:
            cum_margin = 0

        days.append(
            ForecastDay(
                day_index=idx + 1,
                date=cur_date,
                opening_balance_paise=opening,
                scheduled_income_paise=sched_in,
                scheduled_payments_paise=sched_out,
                variable_spend_paise=var_spend,
                closing_balance_paise=closing,
                lower_balance_paise=closing - cum_margin,
                upper_balance_paise=closing + cum_margin,
                events=day_events,
            )
        )
    return days


def build_forecast_from_db(
    conn: sqlite3.Connection,
    *,
    as_of_date: str | None = None,
    start_date: str | None = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    include_backtest: bool = True,
) -> dict:
    """Compute full forecast payload from SQLite state with honest backtest range."""
    from app.services.backtest import run_rolling_origin_backtest

    settings = db.get_settings(conn)
    effective_as_of = as_of_date or settings["as_of_date"]
    as_of_dt = dt.date.fromisoformat(effective_as_of)

    # Default forecast starts the day after as_of_date (last closed statement day)
    effective_start = start_date or (as_of_dt + dt.timedelta(days=1)).isoformat()

    _dates, var_history = get_daily_variable_spend_series(conn, end_date=effective_as_of)
    var_fc = forecast_variable_spend(var_history, horizon_days)

    backtest_result = None
    daily_error_spread = 0
    range_basis = "none_insufficient_history"

    if include_backtest and len(var_history) >= 14:
        backtest_result = run_rolling_origin_backtest(var_history)
        if backtest_result["origin_count"] > 0:
            if var_fc.method_used == "holt_winters" and backtest_result["holt_winters_mae_paise"] is not None:
                daily_error_spread = int(backtest_result["holt_winters_mae_paise"])
                range_basis = "rolling_backtest_mae_holt_winters"
            elif backtest_result["simple_average_mae_paise"] is not None:
                daily_error_spread = int(backtest_result["simple_average_mae_paise"])
                range_basis = "rolling_backtest_mae_simple_average"

    events = expand_scheduled_events(
        conn,
        start_date=effective_start,
        horizon_days=horizon_days,
        as_of_date=effective_as_of,
    )

    days = run_daily_forecast(
        opening_balance_paise=int(settings["current_balance_paise"]),
        start_date=effective_start,
        horizon_days=horizon_days,
        scheduled_events=events,
        daily_variable_spend_paise=var_fc.daily_paise,
        daily_error_spread_paise=daily_error_spread,
    )

    lowest_day = min(days, key=lambda d: d.closing_balance_paise) if days else None
    history_tail = get_actual_balance_history(conn, end_date=effective_as_of)

    return {
        "as_of_date": effective_as_of,
        "start_date": effective_start,
        "horizon_days": horizon_days,
        "opening_balance_paise": int(settings["current_balance_paise"]),
        "safety_limit_paise": int(settings["safety_limit_paise"]),
        "method_used": var_fc.method_used,
        "fallback_reason": var_fc.fallback_reason,
        "fit_seconds": var_fc.fit_seconds,
        "variable_history_days": var_fc.history_days,
        "range_basis": range_basis,
        "daily_error_spread_paise": daily_error_spread,
        "lowest_balance_paise": lowest_day.closing_balance_paise if lowest_day else int(settings["current_balance_paise"]),
        "lowest_balance_date": lowest_day.date if lowest_day else effective_start,
        "ending_balance_paise": days[-1].closing_balance_paise if days else int(settings["current_balance_paise"]),
        "ending_lower_paise": days[-1].lower_balance_paise if days else int(settings["current_balance_paise"]),
        "ending_upper_paise": days[-1].upper_balance_paise if days else int(settings["current_balance_paise"]),
        "backtest": backtest_result,
        "actual_history": history_tail,
        "days": [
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
        ],
    }
