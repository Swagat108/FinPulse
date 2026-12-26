"""Rolling-origin backtest comparing Holt-Winters vs simple average honestly.

Uses the EXACT same `forecast_variable_spend()` function that drives the live app.
Never fakes or tweaks metrics to make one model look better.
"""

from __future__ import annotations

import math
import time

from app.services.forecast import MIN_HOLT_WINTERS_DAYS, forecast_variable_spend


def _mae_paise(actual: list[int], predicted: list[int]) -> int:
    errs = [abs(a - p) for a, p in zip(actual, predicted)]
    return int(round(sum(errs) / len(errs))) if errs else 0


def _rmse_paise(actual: list[int], predicted: list[int]) -> int:
    sq = [(a - p) ** 2 for a, p in zip(actual, predicted)]
    return int(round(math.sqrt(sum(sq) / len(sq)))) if sq else 0


def run_rolling_origin_backtest(
    daily_history_paise: list[int],
    *,
    test_horizon_days: int = 7,
    max_origins: int = 6,
    step_days: int = 7,
) -> dict:
    """Evaluate Holt-Winters and simple average across rolling historical cutoffs."""
    t0 = time.perf_counter()
    n = len(daily_history_paise)
    min_train = max(7, min(MIN_HOLT_WINTERS_DAYS, n - test_horizon_days))

    if n < 14 or n - test_horizon_days < 7:
        return {
            "origin_count": 0,
            "test_horizon_days": test_horizon_days,
            "history_days": n,
            "holt_winters_mae_paise": None,
            "holt_winters_rmse_paise": None,
            "simple_average_mae_paise": None,
            "simple_average_rmse_paise": None,
            "winner": "insufficient_history",
            "elapsed_seconds": round(time.perf_counter() - t0, 6),
            "note": f"Need at least 14 days of variable spend history to backtest (have {n}).",
        }

    # Generate cutoff indices stepping backward from n - test_horizon_days
    cutoffs: list[int] = []
    pos = n - test_horizon_days
    while pos >= min_train and len(cutoffs) < max_origins:
        cutoffs.append(pos)
        pos -= step_days
    cutoffs.reverse()

    hw_actuals: list[int] = []
    hw_preds: list[int] = []
    avg_actuals: list[int] = []
    avg_preds: list[int] = []
    hw_origins_used = 0

    for cut in cutoffs:
        train = daily_history_paise[:cut]
        actual = daily_history_paise[cut : cut + test_horizon_days]

        avg_fc = forecast_variable_spend(train, test_horizon_days, force_method="simple_average")
        avg_actuals.extend(actual)
        avg_preds.extend(avg_fc.daily_paise)

        if len(train) >= MIN_HOLT_WINTERS_DAYS:
            hw_fc = forecast_variable_spend(train, test_horizon_days)
            hw_actuals.extend(actual)
            hw_preds.extend(hw_fc.daily_paise)
            if hw_fc.method_used == "holt_winters":
                hw_origins_used += 1

    avg_mae = _mae_paise(avg_actuals, avg_preds) if avg_actuals else None
    avg_rmse = _rmse_paise(avg_actuals, avg_preds) if avg_actuals else None
    hw_mae = _mae_paise(hw_actuals, hw_preds) if hw_actuals else None
    hw_rmse = _rmse_paise(hw_actuals, hw_preds) if hw_actuals else None

    if hw_mae is not None and avg_mae is not None:
        if hw_mae < avg_mae:
            winner = "holt_winters"
        elif avg_mae < hw_mae:
            winner = "simple_average"
        else:
            winner = "tie"
    elif avg_mae is not None:
        winner = "simple_average"
    else:
        winner = "insufficient_history"

    note = (
        f"Evaluated {len(cutoffs)} rolling cutoff(s) of {test_horizon_days} days each "
        f"(Holt-Winters fit succeeded on {hw_origins_used}/{len(cutoffs)} origins)."
    )

    return {
        "origin_count": len(cutoffs),
        "test_horizon_days": test_horizon_days,
        "history_days": n,
        "holt_winters_mae_paise": hw_mae,
        "holt_winters_rmse_paise": hw_rmse,
        "simple_average_mae_paise": avg_mae,
        "simple_average_rmse_paise": avg_rmse,
        "winner": winner,
        "elapsed_seconds": round(time.perf_counter() - t0, 6),
        "note": note,
    }
