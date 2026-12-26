"""Transaction listing, categorisation, review queue, and correction routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import db
from app.schemas import (
    CategorizeRunResponse,
    CategorySummaryResponse,
    CategoryUpdateRequest,
    CategoryUpdateResponse,
    TransactionListResponse,
    TransactionResponse,
)
from app.services.categorizer import (
    apply_user_correction,
    categorize_all,
    get_category_summary,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    category: str | None = None,
    tx_type: str | None = None,
    needs_review: bool | None = None,
    is_refund_or_transfer: bool | None = None,
    category_source: str | None = None,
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
    if needs_review is not None:
        clauses.append("needs_review = ?")
        params.append(1 if needs_review else 0)
    if is_refund_or_transfer is not None:
        clauses.append("is_refund_or_transfer = ?")
        params.append(1 if is_refund_or_transfer else 0)
    if category_source in ("none", "rule", "ml", "user"):
        clauses.append("category_source = ?")
        params.append(category_source)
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


@router.get("/categories", response_model=CategorySummaryResponse)
def category_summary() -> CategorySummaryResponse:
    with db.get_conn() as conn:
        data = get_category_summary(conn)
    return CategorySummaryResponse(**data)


@router.post("/categorize", response_model=CategorizeRunResponse)
def run_categorizer() -> CategorizeRunResponse:
    with db.get_conn() as conn:
        as_of = db.get_settings(conn)["as_of_date"]
        summary = categorize_all(conn, as_of_date=as_of)
    return CategorizeRunResponse(**summary.__dict__)


@router.patch("/{tx_id}/category", response_model=CategoryUpdateResponse)
def correct_category(tx_id: int, payload: CategoryUpdateRequest) -> CategoryUpdateResponse:
    with db.get_conn() as conn:
        as_of = db.get_settings(conn)["as_of_date"]
        try:
            result = apply_user_correction(
                conn,
                tx_id,
                payload.category.strip(),
                as_of_date=as_of,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CategoryUpdateResponse(**result)
