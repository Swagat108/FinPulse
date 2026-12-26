"""CSV statement preview, import, and batch history endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from app import config, db
from app.schemas import ColumnMapping, CsvImportResponse, CsvPreviewResponse, ImportBatchResponse
from app.services.categorizer import categorize_all
from app.services.csv_import import CsvImportError, import_csv_bytes, preview_csv
from app.services.recurring import detect_recurring

router = APIRouter(prefix="/imports", tags=["imports"])


async def _read_bounded(file: UploadFile) -> bytes:
    raw = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(raw) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"CSV file exceeds the {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB local limit.",
        )
    return raw


@router.post("/preview", response_model=CsvPreviewResponse)
async def preview_uploaded_csv(
    file: UploadFile = File(...),
    header_row_index: int | None = Form(default=None),
) -> CsvPreviewResponse:
    raw = await _read_bounded(file)
    try:
        return preview_csv(raw, file.filename or "upload.csv", header_row_index=header_row_index)
    except CsvImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/commit", response_model=CsvImportResponse)
async def commit_csv_import(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    as_of_date: str | None = Form(default=None),
) -> CsvImportResponse:
    raw = await _read_bounded(file)
    try:
        mapping = ColumnMapping.model_validate(json.loads(mapping_json))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid column mapping: {exc}") from exc

    with db.get_conn() as conn:
        effective_as_of = as_of_date or db.get_settings(conn)["as_of_date"]
        try:
            result = import_csv_bytes(
                conn,
                raw,
                file.filename or "upload.csv",
                mapping,
                as_of_date=effective_as_of,
            )
            if result.inserted_rows > 0:
                categorize_all(conn, as_of_date=effective_as_of)
                detect_recurring(conn, as_of_date=effective_as_of)
            return result
        except CsvImportError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/batches", response_model=list[ImportBatchResponse])
def list_import_batches() -> list[ImportBatchResponse]:
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, imported_as_of_date, total_rows,
                   inserted_rows, duplicate_rows, rejected_rows
            FROM import_batches
            ORDER BY id DESC
            """
        ).fetchall()
    return [ImportBatchResponse(**dict(r)) for r in rows]
