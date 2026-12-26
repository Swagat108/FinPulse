"""Local natural-language assistant endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app import db
from app.schemas import AssistantAskRequest, AssistantAskResponse, AssistantStatusResponse
from app.services.assistant import ask_assistant, get_ollama_status

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/status", response_model=AssistantStatusResponse)
def assistant_status() -> AssistantStatusResponse:
    return AssistantStatusResponse(**get_ollama_status())


@router.post("/ask", response_model=AssistantAskResponse)
def assistant_ask(payload: AssistantAskRequest) -> AssistantAskResponse:
    with db.get_conn() as conn:
        res = ask_assistant(conn, payload.question, as_of_date=payload.as_of_date)
    return AssistantAskResponse(**res)
