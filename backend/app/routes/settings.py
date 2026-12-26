"""Settings, planned items, and financial goals routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import db
from app.schemas import (
    GoalCreate,
    GoalResponse,
    PlannedItemCreate,
    PlannedItemResponse,
    SettingsResponse,
    SettingsUpdateRequest,
)

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=SettingsResponse)
def read_settings() -> SettingsResponse:
    with db.get_conn() as conn:
        row = db.get_settings(conn)
    return SettingsResponse(**row)


@router.put("/settings", response_model=SettingsResponse)
def save_settings(payload: SettingsUpdateRequest) -> SettingsResponse:
    with db.get_conn() as conn:
        row = db.update_settings(
            conn,
            as_of_date=payload.as_of_date,
            current_balance_paise=payload.current_balance_paise,
            safety_limit_paise=payload.safety_limit_paise,
            monthly_income_paise=payload.monthly_income_paise,
        )
    return SettingsResponse(**row)


@router.get("/planned-items", response_model=list[PlannedItemResponse])
def list_planned_items(include_past: bool = False) -> list[PlannedItemResponse]:
    with db.get_conn() as conn:
        if include_past:
            rows = conn.execute(
                "SELECT * FROM planned_items ORDER BY item_date ASC, id ASC"
            ).fetchall()
        else:
            as_of = db.get_settings(conn)["as_of_date"]
            rows = conn.execute(
                "SELECT * FROM planned_items WHERE item_date >= ? ORDER BY item_date ASC, id ASC",
                (as_of,),
            ).fetchall()
    return [PlannedItemResponse(**dict(r)) for r in rows]


@router.post("/planned-items", response_model=PlannedItemResponse, status_code=201)
def create_planned_item(payload: PlannedItemCreate) -> PlannedItemResponse:
    amt = payload.amount_paise
    if payload.item_type == "income" and amt < 0:
        amt = abs(amt)
    elif payload.item_type in ("bill", "planned_expense") and amt > 0:
        amt = -amt
    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO planned_items (label, item_date, amount_paise, item_type, category)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.label.strip(), payload.item_date, amt, payload.item_type, payload.category.strip()),
        )
        row = conn.execute("SELECT * FROM planned_items WHERE id = ?", (cur.lastrowid,)).fetchone()
    return PlannedItemResponse(**dict(row))


@router.delete("/planned-items/{item_id}")
def delete_planned_item(item_id: int) -> dict:
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM planned_items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Planned item not found.")
    return {"deleted": item_id}


@router.get("/goals", response_model=list[GoalResponse])
def list_goals() -> list[GoalResponse]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM goals ORDER BY id ASC").fetchall()
    return [GoalResponse(**dict(r)) for r in rows]


@router.post("/goals", response_model=GoalResponse, status_code=201)
def create_goal(payload: GoalCreate) -> GoalResponse:
    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO goals (name, target_amount_paise, current_saved_paise, target_date)
            VALUES (?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.target_amount_paise,
                payload.current_saved_paise,
                payload.target_date,
            ),
        )
        row = conn.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return GoalResponse(**dict(row))


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: int) -> dict:
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Goal not found.")
    return {"deleted": goal_id}
