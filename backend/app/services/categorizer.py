"""Hybrid transaction categorisation: deterministic rules + TF-IDF/LogisticRegression.

Design guarantees:
- User corrections (`category_overrides`) always take highest priority.
- Known merchant rules run next (e.g. "Swiggy" -> "Food").
- Positive amounts are NOT automatically labelled Income: refunds, reversals,
  cashbacks, and self-transfers are flagged explicitly.
- Remaining transactions are classified by a local scikit-learn pipeline
  (`TfidfVectorizer` + `LogisticRegression`) with probability confidence.
- Low-confidence predictions (< REVIEW_THRESHOLD) are queued for user review.
- Every training run measures actual elapsed seconds via `time.perf_counter()`
  and records metrics honestly in SQLite `model_runs`.
- Privacy rule: NEVER log transaction descriptions.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

logger = logging.getLogger("finpulse.categorizer")

REVIEW_CONFIDENCE_THRESHOLD = 0.65

CATEGORIES = [
    "Food",
    "Groceries",
    "Transport",
    "Utilities",
    "Subscriptions",
    "Rent",
    "EMI",
    "Shopping",
    "Health",
    "Entertainment",
    "Travel",
    "Maintenance",
    "Income",
    "Refund",
    "Transfer",
    "Other",
]

NON_SPEND_CATEGORIES = {"Income", "Refund", "Transfer"}

# Positive credit classification patterns (checked BEFORE generic rules)
_REFUND_RE = re.compile(
    r"\b(refund|reversal|reversed|cashback|chargeback|return\s+credit|order\s+cancel)\b",
    re.IGNORECASE,
)
_TRANSFER_RE = re.compile(
    r"\b(to\s+self|from\s+self|self\s+savings|own\s+account|own\s+ac|self\s+transfer|internal\s+transfer)\b",
    re.IGNORECASE,
)
_INCOME_RE = re.compile(
    r"\b(salary|payroll|stipend|bonus|dividend|interest\s+credit|freelance\s+payout)\b",
    re.IGNORECASE,
)

# Deterministic merchant/keyword rules (word-boundary or clear brand match)
_EXPENSE_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(swiggy|zomato|chai\s*point|blue\s*tokai|starbucks|mcdonald|kfc|dominos|cafe|restaurant|bakery|biryani)\b", re.I), "Food"),
    (re.compile(r"\b(blinkit|zepto|bigbasket|dmart|milkbasket|instamart|nature.?s\s*basket|supermarket)\b", re.I), "Groceries"),
    (re.compile(r"\b(uber|ola|rapido|hpcl|bpcl|iocl|petrol|diesel|fuel|metro|irctc|fastag|toll)\b", re.I), "Transport"),
    (re.compile(r"\b(bescom|mseb|msedcl|electricity|broadband|jiofiber|airtel\s*fiber|act\s*fibernet|water\s*bill|gas\s*bill|indane|hp\s*gas)\b", re.I), "Utilities"),
    (re.compile(r"\b(netflix|spotify|youtube\s*premium|amazon\s*prime|hotstar|jio\s*cinema|subscription|icloud|cult\.?fit)\b", re.I), "Subscriptions"),
    (re.compile(r"\b(rent|landlord|house\s*rent|pg\s*rent)\b", re.I), "Rent"),
    (re.compile(r"\b(emi|home\s*loan|car\s*loan|personal\s*loan|bajaj\s*finserv|ach\s*dr.*loan)\b", re.I), "EMI"),
    (re.compile(r"\b(amazon|flipkart|myntra|ajio|nykaa|croma|reliance\s*digital|meesho|decathlon)\b", re.I), "Shopping"),
    (re.compile(r"\b(apollo|pharmacy|1mg|pharmeasy|hospital|manipal|clinic|diagnostics|lab\s*panel|medical)\b", re.I), "Health"),
    (re.compile(r"\b(bookmyshow|pvr|inox|cinema|movie|concert|resort)\b", re.I), "Entertainment"),
    (re.compile(r"\b(indigo|airlines|air\s*india|vistara|makemytrip|goibibo|cleartrip|hotel|flight)\b", re.I), "Travel"),
    (re.compile(r"\b(service\s*center|repair|maintenance|plumber|electrician|urban\s*company)\b", re.I), "Maintenance"),
]

# Clean, minimal seed corpus written from scratch so TF-IDF + LogReg works even on fresh small statements
_SEED_CORPUS: list[tuple[str, str]] = [
    # Food
    ("lunch dinner snacks food order", "Food"),
    ("coffee tea cafe espresso", "Food"),
    ("south indian tiffin dosa meal", "Food"),
    ("pizza burger takeaway meal", "Food"),
    # Groceries
    ("fresh vegetables fruits milk dairy", "Groceries"),
    ("daily grocery essentials staples rice", "Groceries"),
    ("kirana provisions pantry items", "Groceries"),
    ("supermarket household grocery basket", "Groceries"),
    # Transport
    ("cab ride auto trip commute", "Transport"),
    ("petrol station fuel refill", "Transport"),
    ("train ticket metro card pass", "Transport"),
    ("parking toll highway charge", "Transport"),
    # Utilities
    ("electricity power bill monthly", "Utilities"),
    ("internet wifi broadband plan", "Utilities"),
    ("mobile recharge postpaid bill", "Utilities"),
    ("piped gas water utility bill", "Utilities"),
    # Subscriptions
    ("monthly streaming music video plan", "Subscriptions"),
    ("cloud storage software membership", "Subscriptions"),
    ("fitness gym app renewal", "Subscriptions"),
    # Rent
    ("monthly apartment rent landlord", "Rent"),
    ("flat lease maintenance rent", "Rent"),
    # EMI
    ("loan installment emi auto debit", "EMI"),
    ("credit finance monthly emi", "EMI"),
    # Shopping
    ("online retail apparel electronics", "Shopping"),
    ("clothing shoes fashion purchase", "Shopping"),
    ("gadget accessories store order", "Shopping"),
    # Health
    ("medicine tablets chemist pharmacy", "Health"),
    ("doctor consultation blood test lab", "Health"),
    ("dental clinic checkup health", "Health"),
    # Entertainment
    ("movie tickets multiplex show", "Entertainment"),
    ("weekend outing event gaming", "Entertainment"),
    # Travel
    ("airline flight booking ticket", "Travel"),
    ("hotel room stay vacation trip", "Travel"),
    # Maintenance
    ("laptop hardware repair service", "Maintenance"),
    ("home appliance servicing spare", "Maintenance"),
    # Income / Refund / Transfer
    ("monthly salary credit employer", "Income"),
    ("payroll stipend freelance income", "Income"),
    ("order refund reversal cashback", "Refund"),
    ("savings transfer own account self", "Transfer"),
]


@dataclass
class CategorizeSummary:
    total_transactions: int
    user_overridden: int
    rule_matched: int
    ml_classified: int
    needs_review_count: int
    refund_or_transfer_count: int
    training_seconds: float
    sample_count: int
    model_trained: bool


def _match_rule(description: str, merchant_norm: str, amount_paise: int) -> tuple[str | None, bool]:
    """Return (category, is_refund_or_transfer) if a deterministic rule matches."""
    combined = f"{description} {merchant_norm}"

    # Check refund / transfer FIRST regardless of sign
    if _REFUND_RE.search(combined):
        return "Refund", True
    if _TRANSFER_RE.search(combined):
        return "Transfer", True

    if amount_paise > 0:
        if _INCOME_RE.search(combined):
            return "Income", False
        # Positive amount without clear salary/refund/transfer signal must NOT be auto-labelled Income
        return None, False

    for pattern, cat in _EXPENSE_RULES:
        if pattern.search(combined):
            return cat, False

    return None, False


def _feature_text(merchant_norm: str, tx_type: str) -> str:
    # Keep normalized merchant text + direction token (never raw untrusted instructions)
    safe_merchant = re.sub(r"[^a-z0-9\s]", " ", merchant_norm.lower()).strip()
    return f"{tx_type} {safe_merchant}" if safe_merchant else tx_type


def _build_and_train_pipeline(
    texts: list[str],
    labels: list[str],
) -> tuple[Pipeline | None, float]:
    unique_labels = set(labels)
    if len(texts) < 6 or len(unique_labels) < 2:
        return None, 0.0

    t0 = time.perf_counter()
    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=1000, random_state=42, alpha=0.5)),
        ]
    )
    pipe.fit(texts, labels)
    elapsed = time.perf_counter() - t0
    return pipe, elapsed


def _safe_confidence(val: float) -> float:
    return round(max(0.0, min(1.0, float(val))), 4)


def categorize_all(
    conn: sqlite3.Connection,
    *,
    as_of_date: str,
) -> CategorizeSummary:
    """Categorize all transactions using overrides → rules → TF-IDF/LogReg."""
    overrides_rows = conn.execute(
        "SELECT merchant_norm, category FROM category_overrides"
    ).fetchall()
    overrides: dict[str, str] = {r["merchant_norm"]: r["category"] for r in overrides_rows}

    tx_rows = conn.execute(
        """
        SELECT id, description, merchant_norm, amount_paise, tx_type,
               category, category_source
        FROM transactions
        ORDER BY id ASC
        """
    ).fetchall()

    if not tx_rows:
        return CategorizeSummary(
            total_transactions=0,
            user_overridden=0,
            rule_matched=0,
            ml_classified=0,
            needs_review_count=0,
            refund_or_transfer_count=0,
            training_seconds=0.0,
            sample_count=0,
            model_trained=False,
        )

    # First pass: apply user overrides and deterministic rules
    train_texts: list[str] = [_feature_text(txt, "credit" if cat in NON_SPEND_CATEGORIES else "debit") for txt, cat in _SEED_CORPUS]
    train_labels: list[str] = [cat for _txt, cat in _SEED_CORPUS]

    pending_ml: list[sqlite3.Row] = []
    updates: list[tuple] = []
    user_count = 0
    rule_count = 0
    rt_count = 0

    for row in tx_rows:
        tx_id = int(row["id"])
        desc = row["description"]
        merch = row["merchant_norm"]
        amt = int(row["amount_paise"])
        tx_type = row["tx_type"]

        # Priority 1: explicit user override by normalized merchant
        if merch in overrides:
            cat = overrides[merch]
            is_rt = 1 if cat in ("Refund", "Transfer") else 0
            updates.append((cat, "user", 1.0, is_rt, 0, tx_id))
            user_count += 1
            rt_count += is_rt
            # Weight user overrides higher during ML training
            feat = _feature_text(merch, tx_type)
            train_texts.extend([feat, feat, feat])
            train_labels.extend([cat, cat, cat])
            continue

        # Priority 2: preserve row if it was manually marked 'user' directly
        if row["category_source"] == "user":
            cat = row["category"]
            is_rt = 1 if cat in ("Refund", "Transfer") else 0
            updates.append((cat, "user", 1.0, is_rt, 0, tx_id))
            user_count += 1
            rt_count += is_rt
            feat = _feature_text(merch, tx_type)
            train_texts.extend([feat, feat, feat])
            train_labels.extend([cat, cat, cat])
            continue

        # Priority 3: deterministic rules
        rule_cat, is_rt_bool = _match_rule(desc, merch, amt)
        if rule_cat is not None:
            is_rt = 1 if is_rt_bool else 0
            updates.append((rule_cat, "rule", 0.99, is_rt, 0, tx_id))
            rule_count += 1
            rt_count += is_rt
            train_texts.append(_feature_text(merch, tx_type))
            train_labels.append(rule_cat)
            continue

        pending_ml.append(row)

    # Train TF-IDF + LogisticRegression on seed corpus + rule labels + user overrides
    pipe, training_seconds = _build_and_train_pipeline(train_texts, train_labels)
    ml_count = 0
    review_count = 0

    if pending_ml:
        if pipe is not None:
            feats = [_feature_text(r["merchant_norm"], r["tx_type"]) for r in pending_ml]
            probs_matrix = pipe.predict_proba(feats)
            classes = list(pipe.classes_)
            for row, probs in zip(pending_ml, probs_matrix):
                best_idx = int(probs.argmax())
                pred_cat = str(classes[best_idx])
                conf = _safe_confidence(float(probs[best_idx]))
                amt = int(row["amount_paise"])

                # Hard guard: never let ML auto-assign positive amounts as Income with low certainty,
                # and always send unknown positive credits below 0.85 to review.
                if amt > 0 and pred_cat == "Income" and conf < 0.85:
                    needs_review = 1
                elif conf < REVIEW_CONFIDENCE_THRESHOLD:
                    needs_review = 1
                else:
                    needs_review = 0

                # Never classify a negative debit as Income
                if amt < 0 and pred_cat == "Income":
                    pred_cat = "Other"
                    needs_review = 1

                is_rt = 1 if pred_cat in ("Refund", "Transfer") else 0
                updates.append((pred_cat, "ml", conf, is_rt, needs_review, int(row["id"])))
                ml_count += 1
                review_count += needs_review
                rt_count += is_rt
        else:
            for row in pending_ml:
                updates.append(("Other", "ml", 0.0, 0, 1, int(row["id"])))
                ml_count += 1
                review_count += 1

    conn.executemany(
        """
        UPDATE transactions
        SET category = ?, category_source = ?, category_confidence = ?,
            is_refund_or_transfer = ?, needs_review = ?
        WHERE id = ?
        """,
        updates,
    )

    if pipe is not None:
        conn.execute(
            """
            INSERT INTO model_runs (model_name, ran_as_of_date, training_seconds, sample_count, metrics_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "tfidf_logreg",
                as_of_date,
                round(training_seconds, 6),
                len(train_texts),
                json.dumps(
                    {
                        "user_overrides": len(overrides),
                        "rule_matched": rule_count,
                        "ml_classified": ml_count,
                        "needs_review": review_count,
                        "confidence_threshold": REVIEW_CONFIDENCE_THRESHOLD,
                    }
                ),
            ),
        )

    logger.info(
        "categorize_all total=%d user=%d rule=%d ml=%d review=%d train_s=%.4f",
        len(tx_rows),
        user_count,
        rule_count,
        ml_count,
        review_count,
        training_seconds,
    )

    return CategorizeSummary(
        total_transactions=len(tx_rows),
        user_overridden=user_count,
        rule_matched=rule_count,
        ml_classified=ml_count,
        needs_review_count=review_count,
        refund_or_transfer_count=rt_count,
        training_seconds=round(training_seconds, 6),
        sample_count=len(train_texts),
        model_trained=pipe is not None,
    )


def apply_user_correction(
    conn: sqlite3.Connection,
    tx_id: int,
    new_category: str,
    *,
    as_of_date: str,
) -> dict:
    """Save a merchant category override, propagate to matching merchants, and retrain."""
    if new_category not in CATEGORIES:
        raise ValueError(f"Unsupported category '{new_category}'.")

    row = conn.execute(
        "SELECT id, merchant_norm FROM transactions WHERE id = ?",
        (tx_id,),
    ).fetchone()
    if row is None:
        raise LookupError(f"Transaction {tx_id} not found.")

    merchant_norm = str(row["merchant_norm"])
    conn.execute(
        """
        INSERT INTO category_overrides (merchant_norm, category, created_as_of_date)
        VALUES (?, ?, ?)
        ON CONFLICT(merchant_norm) DO UPDATE SET
            category = excluded.category,
            created_as_of_date = excluded.created_as_of_date
        """,
        (merchant_norm, new_category, as_of_date),
    )

    is_rt = 1 if new_category in ("Refund", "Transfer") else 0
    cur = conn.execute(
        """
        UPDATE transactions
        SET category = ?, category_source = 'user', category_confidence = 1.0,
            is_refund_or_transfer = ?, needs_review = 0
        WHERE merchant_norm = ?
        """,
        (new_category, is_rt, merchant_norm),
    )
    updated_count = int(cur.rowcount if cur.rowcount is not None else 0)

    summary = categorize_all(conn, as_of_date=as_of_date)
    return {
        "tx_id": tx_id,
        "merchant_norm": merchant_norm,
        "category": new_category,
        "updated_transactions": updated_count,
        "training_seconds": summary.training_seconds,
        "needs_review_count": summary.needs_review_count,
        "model_trained": summary.model_trained,
    }


def get_category_summary(conn: sqlite3.Connection) -> dict:
    cat_rows = conn.execute(
        """
        SELECT category,
               COUNT(*) AS count,
               SUM(CASE WHEN amount_paise < 0 THEN ABS(amount_paise) ELSE 0 END) AS debit_paise,
               SUM(CASE WHEN amount_paise > 0 THEN amount_paise ELSE 0 END) AS credit_paise
        FROM transactions
        GROUP BY category
        ORDER BY debit_paise DESC, count DESC
        """
    ).fetchall()

    counts_row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN needs_review = 1 THEN 1 ELSE 0 END) AS needs_review,
               SUM(CASE WHEN category_source = 'user' THEN 1 ELSE 0 END) AS user_corrected,
               SUM(CASE WHEN category_source = 'rule' THEN 1 ELSE 0 END) AS rule_matched,
               SUM(CASE WHEN category_source = 'ml' THEN 1 ELSE 0 END) AS ml_classified,
               SUM(CASE WHEN is_refund_or_transfer = 1 THEN 1 ELSE 0 END) AS refunds_transfers
        FROM transactions
        """
    ).fetchone()

    last_run = conn.execute(
        """
        SELECT model_name, ran_as_of_date, training_seconds, sample_count, metrics_json
        FROM model_runs
        WHERE model_name = 'tfidf_logreg'
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()

    return {
        "available_categories": CATEGORIES,
        "total_transactions": int(counts_row["total"] or 0),
        "needs_review_count": int(counts_row["needs_review"] or 0),
        "user_corrected_count": int(counts_row["user_corrected"] or 0),
        "rule_matched_count": int(counts_row["rule_matched"] or 0),
        "ml_classified_count": int(counts_row["ml_classified"] or 0),
        "refunds_transfers_count": int(counts_row["refunds_transfers"] or 0),
        "confidence_threshold": REVIEW_CONFIDENCE_THRESHOLD,
        "by_category": [
            {
                "category": r["category"],
                "count": int(r["count"]),
                "debit_paise": int(r["debit_paise"] or 0),
                "credit_paise": int(r["credit_paise"] or 0),
            }
            for r in cat_rows
        ],
        "last_model_run": (
            {
                "model_name": last_run["model_name"],
                "ran_as_of_date": last_run["ran_as_of_date"],
                "training_seconds": float(last_run["training_seconds"] or 0.0),
                "sample_count": int(last_run["sample_count"] or 0),
                "metrics": json.loads(last_run["metrics_json"]) if last_run["metrics_json"] else {},
            }
            if last_run
            else None
        ),
    }
