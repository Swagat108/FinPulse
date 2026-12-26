"""Deterministic pitch-deck acceptance test (Slide 2, 30-day month).

All inputs are read from data/synthetic/deck_30day_fixture.json.
Expected outputs live ONLY in this test — never hard-coded in application code.
"""

from __future__ import annotations

import json

from app import config
from app.services.forecast import ScheduledEvent, run_daily_forecast


def _load_deck_inputs() -> dict:
    path = config.SYNTHETIC_DIR / "deck_30day_fixture.json"
    assert path.exists(), "Run scripts/generate_synthetic.py first"
    return json.loads(path.read_text(encoding="utf-8"))


def test_deck_30day_baseline_exact_paise() -> None:
    fx = _load_deck_inputs()
    horizon = int(fx["horizon_days"])
    exempt = set(int(d) for d in fx["variable_spend_exempt_days"])
    var_daily = [
        0 if (idx + 1) in exempt else int(fx["variable_spend_per_day_paise"])
        for idx in range(horizon)
    ]
    events = [
        ScheduledEvent(
            date=item["date"],
            label=item["label"],
            amount_paise=int(item["amount_paise"]),
            source="recurring",
            category=item["category"],
            is_essential=item["category"] in ("EMI", "Rent", "Bills"),
        )
        for item in fx["recurring_inputs"]
    ]

    days = run_daily_forecast(
        opening_balance_paise=int(fx["opening_balance_paise"]),
        start_date=fx["as_of_date"],
        horizon_days=horizon,
        scheduled_events=events,
        daily_variable_spend_paise=var_daily,
    )
    assert len(days) == 30

    by_day = {d.day_index: d for d in days}
    assert by_day[1].closing_balance_paise == 4625000   # ₹46,250
    assert by_day[10].closing_balance_paise == 1650000  # ₹16,500
    assert by_day[25].closing_balance_paise == 525000   # ₹5,250
    assert by_day[26].closing_balance_paise == 450000   # ₹4,500 (first below ₹5,000)
    assert by_day[30].closing_balance_paise == 150000   # ₹1,500

    first_below = next(
        d for d in days if d.closing_balance_paise < int(fx["safety_limit_paise"])
    )
    assert first_below.day_index == 26
    assert first_below.closing_balance_paise == 450000
