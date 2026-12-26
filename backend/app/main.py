"""FinPulse FastAPI entrypoint (stateless HTTP layer, bound to 127.0.0.1)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config, db
from app.routes import actions, alerts, assistant, demo, forecast, imports, insights, recurring, settings, system, transactions, whatif

# Ensure minimal logging without dumping sensitive payloads
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="FinPulse API",
    description="Offline-first personal financial health & cash-flow copilot (Team FinSyntax, FT-05).",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(Exception)
async def safe_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logging.getLogger("finpulse.api").error("unhandled_error type=%s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal local server error occurred."},
    )


app.include_router(system.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(imports.router, prefix="/api")
app.include_router(transactions.router, prefix="/api")
app.include_router(recurring.router, prefix="/api")
app.include_router(forecast.router, prefix="/api")
app.include_router(alerts.router, prefix="/api")
app.include_router(whatif.router, prefix="/api")
app.include_router(insights.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")
app.include_router(actions.router, prefix="/api")
app.include_router(demo.router, prefix="/api")
