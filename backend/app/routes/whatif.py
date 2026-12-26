"""Non-mutating What-If simulation endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import db
from app.schemas import WhatIfRequest, WhatIfResponse
from app.services.whatif import simulate_from_db

router = APIRouter(prefix="/whatif", tags=["what-if"])


@router.post("/simulate", response_model=WhatIfResponse)
def simulate_whatif(payload: WhatIfRequest) -> WhatIfResponse:
    with db.get_conn() as conn:
        try:
            result = simulate_from_db(
                conn,
                adjustments=[adj.model_dump(exclude_none=True) for adj in payload.adjustments],
                horizon_days=payload.horizon_days,
                as_of_date=payload.as_of_date,
                start_date=payload.start_date,
                scenario_name=payload.scenario_name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WhatIfResponse(**result)
