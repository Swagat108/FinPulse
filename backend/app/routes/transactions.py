"""Transaction listing routes (read-only in Phase 1; corrections in Phase 2)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app import db
from app.schemas import TransactionListResponse, TransactionResponse

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    category: str | None = None,
    tx_type: str | None = None,
    search: str | None = None,
) -> TransactionListResponse:
    clauses: list[str] = []
    params: list = []

    if category:
        clauses.append("category = ?")
        params.append(category)
    if tx_type in ("debit", "credit"):
        clauses.append("tx_type = ?")
        params.append(tx_type)
    if search:
        clauses.append("(LOWER(description) LIKE ? OR LOWER(merchant_norm) LIKE ?)")
        like = f"%{search.strip().lower()}%"
        params.extend([like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with db.get_conn() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM transactions {where_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"""
            SELECT id, tx_date, description, merchant_norm, amount_paise, balance_after_paise,
                   tx_type, category, category_source, category_confidence,
                   is_refund_or_transfer, is_recurring, needs_review
            FROM transactions
            {where_sql}
            ORDER BY tx_date DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    items = [
        TransactionResponse(
            **{
                **dict(r),
                "is_refund_or_transfer": bool(r["is_refund_or_transfer"]),
                "is_recurring": bool(r["is_recurring"]),
                "needs_review": bool(r["needs_review"]),
            }
        )
        for r in rows
    ]
    return TransactionListResponse(total=total, items=items)
