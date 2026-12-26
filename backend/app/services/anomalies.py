"""Unusual spending detection via scikit-learn Isolation Forest.

Design guarantees:
- Excludes recurring bills (`is_recurring=1`), refunds, and self-transfers.
- Uses engineered features: log amount, ratio to overall median, ratio to
  category median, and day of week.
- Generates a plain-language reason in Indian ₹ format for every flagged row.
- Measures actual fit duration via `time.perf_counter()` and logs to `model_runs`.
- Privacy rule: NEVER log transaction descriptions.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import math
import sqlite3
import statistics
import time
from collections import defaultdict

import numpy as np
from sklearn.ensemble import IsolationForest

from app.money import format_inr

logger = logging.getLogger("finpulse.anomalies")

MIN_SAMPLES_FOR_ISOFOREST = 20
DEFAULT_CONTAMINATION = 0.025


def detect_anomalies(
    conn: sqlite3.Connection,
    *,
    as_of_date: str,
    contamination: float = DEFAULT_CONTAMINATION,
) -> dict:
    """Run Isolation Forest on variable non-recurring debits up to `as_of_date`."""
    rows = conn.execute(
        """
        SELECT id, tx_date, description, merchant_norm, amount_paise, category
        FROM transactions
        WHERE amount_paise < 0
          AND is_recurring = 0
          AND is_refund_or_transfer = 0
          AND category NOT IN ('Income', 'Refund', 'Transfer', 'Rent', 'EMI')
          AND tx_date <= ?
        ORDER BY tx_date DESC, id DESC
        """,
        (as_of_date,),
    ).fetchall()

    sample_count = len(rows)
    if sample_count < MIN_SAMPLES_FOR_ISOFOREST:
        return {
            "as_of_date": as_of_date,
            "model_used": "insufficient_history",
            "sample_count": sample_count,
            "fit_seconds": 0.0,
            "flagged_count": 0,
            "flagged_tx_ids": [],
            "items": [],
            "note": (
                f"Need at least {MIN_SAMPLES_FOR_ISOFOREST} variable debit transactions "
                f"to run Isolation Forest (have {sample_count})."
            ),
        }

    abs_amounts = [abs(int(r["amount_paise"])) for r in rows]
    overall_median = max(100, int(round(statistics.median(abs_amounts))))

    cat_groups: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        cat_groups[str(r["category"])].append(abs(int(r["amount_paise"])))
    cat_medians: dict[str, int] = {
        cat: max(100, int(round(statistics.median(vals))))
        for cat, vals in cat_groups.items()
    }
    cat_counts: dict[str, int] = {cat: len(vals) for cat, vals in cat_groups.items()}

    features: list[list[float]] = []
    for r in rows:
        amt = abs(int(r["amount_paise"]))
        cat = str(r["category"])
        c_med = cat_medians[cat]
        dow = dt.date.fromisoformat(r["tx_date"]).weekday()
        features.append(
            [
                math.log1p(amt / 100.0),
                amt / float(overall_median),
                amt / float(c_med),
                dow / 6.0,
            ]
        )

    X = np.asarray(features, dtype=np.float64)
    t0 = time.perf_counter()
    iso = IsolationForest(
        n_estimators=150,
        contamination=contamination,
        random_state=42,
    )
    preds = iso.fit_predict(X)
    scores = iso.decision_function(X)
    fit_seconds = round(time.perf_counter() - t0, 6)

    flagged: list[dict] = []
    for r, pred, score in zip(rows, preds, scores):
        if int(pred) != -1:
            continue
        amt = abs(int(r["amount_paise"]))
        cat = str(r["category"])
        c_med = cat_medians[cat]
        ratio_cat = amt / float(c_med)
        ratio_overall = amt / float(overall_median)

        # Build plain-language reason grounded in actual dataset medians
        if cat_counts[cat] >= 3 and ratio_cat >= 2.0:
            reason = (
                f"{format_inr(-amt)} is {ratio_cat:.1f}× your typical {cat} spend "
                f"(median {format_inr(c_med)})."
            )
        else:
            reason = (
                f"{format_inr(-amt)} is {ratio_overall:.1f}× your typical variable spend "
                f"(median {format_inr(overall_median)})."
            )

        flagged.append(
            {
                "tx_id": int(r["id"]),
                "tx_date": str(r["tx_date"]),
                "description": str(r["description"]),
                "merchant_norm": str(r["merchant_norm"]),
                "category": cat,
                "amount_paise": int(r["amount_paise"]),
                "anomaly_score": round(float(score), 4),
                "ratio_to_category_median": round(ratio_cat, 2),
                "ratio_to_overall_median": round(ratio_overall, 2),
                "reason": reason,
            }
        )

    # Most anomalous (lowest decision_function score) / largest impact first
    flagged.sort(key=lambda item: (item["anomaly_score"], item["amount_paise"]))

    conn.execute(
        """
        INSERT INTO model_runs (model_name, ran_as_of_date, training_seconds, sample_count, metrics_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "isolation_forest",
            as_of_date,
            fit_seconds,
            sample_count,
            json.dumps({"contamination": contamination, "flagged_count": len(flagged)}),
        ),
    )

    logger.info("detect_anomalies samples=%d flagged=%d fit_s=%.4f", sample_count, len(flagged), fit_seconds)

    return {
        "as_of_date": as_of_date,
        "model_used": "isolation_forest",
        "sample_count": sample_count,
        "fit_seconds": fit_seconds,
        "flagged_count": len(flagged),
        "flagged_tx_ids": [f["tx_id"] for f in flagged],
        "items": flagged,
        "note": f"Analyzed {sample_count} variable debit transaction(s) in {fit_seconds * 1000:.1f} ms.",
    }
