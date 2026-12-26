"""Bank statement CSV preview, column mapping, validation, cleaning, and import.

Privacy rule: NEVER log transaction descriptions, raw CSV rows, or account numbers.
All logs emitted by this module contain numeric counts and status codes only.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import logging
import re
import sqlite3
from collections import defaultdict

from app import db
from app.money import MoneyParseError, parse_to_paise
from app.schemas import ColumnMapping, CsvImportResponse, CsvPreviewResponse, RejectedRow

logger = logging.getLogger("finpulse.csv_import")

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_UPI_ID_RE = re.compile(r"\b[\w.\-]+@[\w.\-]+\b")
_LONG_DIGITS_RE = re.compile(r"\b\d{5,}\b")
_TX_PREFIX_RE = re.compile(
    r"^(?:upi|imps|neft|rtgs|pos|ach|nach|ecs|atm|mmt|bil|inb|mob|card|debit|credit)[/\-:\s]+",
    re.IGNORECASE,
)

_DATE_HINTS = ("date", "txn date", "transaction date", "value dt", "value date", "posting date")
_DESC_HINTS = ("description", "narration", "particulars", "details", "remarks", "merchant", "memo")
_AMOUNT_HINTS = ("amount", "txn amount", "transaction amount", "amt", "net amount")
_DEBIT_HINTS = ("debit", "withdrawal", "dr", "paid out", "debit amount", "withdrawal amt")
_CREDIT_HINTS = ("credit", "deposit", "cr", "paid in", "credit amount", "deposit amt")
_BALANCE_HINTS = ("balance", "closing balance", "running balance", "bal")

_ISO_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d")
_DAYFIRST_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %B %Y",
    "%d-%B-%Y",
    "%d %b %y",
    "%d-%b-%y",
)
_MONTHFIRST_FORMATS = (
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
)

_ALLOWED_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


class CsvImportError(ValueError):
    """Raised when the uploaded CSV cannot be decoded or parsed structurally."""


def decode_csv_bytes(raw_bytes: bytes) -> tuple[str, str]:
    if not raw_bytes or not raw_bytes.strip():
        raise CsvImportError("Uploaded CSV file is empty.")
    for enc in _ALLOWED_ENCODINGS:
        try:
            text = raw_bytes.decode(enc)
            if "\x00" in text:
                continue
            return text, enc
        except UnicodeDecodeError:
            continue
    raise CsvImportError("Unable to decode CSV file encoding (expected UTF-8 or Windows-1252).")


def detect_delimiter(text: str) -> str:
    sample_lines = [ln for ln in text.splitlines() if ln.strip()][:20]
    sample = "\n".join(sample_lines)
    if not sample:
        raise CsvImportError("CSV file has no non-empty rows.")
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (",", ";", "\t", "|")}
        best = max(counts, key=lambda k: counts[k])
        return best if counts[best] > 0 else ","


def parse_rows(text: str, delimiter: str) -> list[list[str]]:
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return [list(row) for row in reader]


def _score_header_row(row: list[str]) -> int:
    cleaned = [c.strip().lower() for c in row if c.strip()]
    if len(cleaned) < 2:
        return 0
    score = 0
    for cell in cleaned:
        if any(h in cell for h in _DATE_HINTS):
            score += 3
        if any(h in cell for h in _DESC_HINTS):
            score += 3
        if any(h in cell for h in _AMOUNT_HINTS):
            score += 2
        if any(h in cell for h in _DEBIT_HINTS):
            score += 2
        if any(h in cell for h in _CREDIT_HINTS):
            score += 2
        if any(h in cell for h in _BALANCE_HINTS):
            score += 1
    return score


def detect_header_row(rows: list[list[str]]) -> int:
    best_idx = 0
    best_score = -1
    limit = min(len(rows), 20)
    for idx in range(limit):
        score = _score_header_row(rows[idx])
        if score > best_score:
            best_score = score
            best_idx = idx
    if best_score < 3:
        # Fallback to first row with at least 2 non-empty cells
        for idx in range(limit):
            if sum(1 for c in rows[idx] if c.strip()) >= 2:
                return idx
    return best_idx


def _find_best_column(headers: list[str], hints: tuple[str, ...], exclude: set[str] | None = None) -> str | None:
    exclude = exclude or set()
    normalized = [(h, h.strip().lower()) for h in headers if h.strip() and h not in exclude]
    # Exact match first
    for orig, low in normalized:
        if low in hints:
            return orig
    # Substring match next (longer hints first to avoid 'amt' matching 'withdrawal amt')
    for hint in sorted(hints, key=len, reverse=True):
        for orig, low in normalized:
            if hint in low:
                return orig
    return None


def suggest_mapping(headers: list[str], header_row_index: int) -> ColumnMapping:
    date_col = _find_best_column(headers, _DATE_HINTS) or (headers[0] if headers else "")
    used = {date_col}
    desc_col = _find_best_column(headers, _DESC_HINTS, used) or (headers[1] if len(headers) > 1 else date_col)
    used.add(desc_col)

    debit_col = _find_best_column(headers, _DEBIT_HINTS, used)
    credit_col = _find_best_column(headers, _CREDIT_HINTS, used | ({debit_col} if debit_col else set()))
    balance_col = _find_best_column(headers, _BALANCE_HINTS, used)
    amount_col = _find_best_column(headers, _AMOUNT_HINTS, used | ({balance_col} if balance_col else set()))

    if debit_col and credit_col:
        return ColumnMapping(
            date_column=date_col,
            description_column=desc_col,
            amount_mode="debit_credit",
            debit_column=debit_col,
            credit_column=credit_col,
            balance_column=balance_col,
            header_row_index=header_row_index,
            date_dayfirst=True,
        )

    return ColumnMapping(
        date_column=date_col,
        description_column=desc_col,
        amount_mode="signed",
        amount_column=amount_col,
        balance_column=balance_col,
        header_row_index=header_row_index,
        date_dayfirst=True,
    )


def _clean_cell(val: str) -> str:
    return _MULTI_SPACE_RE.sub(" ", _CONTROL_CHARS_RE.sub(" ", val)).strip()


def clean_description(raw: str) -> str:
    """Strip control characters and normalize whitespace. Treat as untrusted data."""
    return _clean_cell(raw)[:240]


def normalize_merchant(description: str) -> str:
    """Produce a normalized merchant key for grouping, rules, and overrides."""
    text = clean_description(description)
    text = _UPI_ID_RE.sub(" ", text)
    # Remove common transfer/channel prefixes repeatedly
    for _ in range(3):
        updated = _TX_PREFIX_RE.sub("", text).strip()
        if updated == text:
            break
        text = updated
    # Drop separators and long reference numbers
    text = re.sub(r"[/\\|_]+", " ", text)
    text = _LONG_DIGITS_RE.sub(" ", text)
    text = re.sub(r"\bref\b[:\s\-]*[a-z0-9]*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\btxn\b[:\s\-]*[a-z0-9]*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"[^a-zA-Z0-9&\s]", " ", text)
    text = _MULTI_SPACE_RE.sub(" ", text).strip().lower()
    if not text:
        return "unknown"
    return text[:80]


def parse_tx_date(raw: str, *, dayfirst: bool = True) -> str:
    text = _clean_cell(raw)
    if not text:
        raise ValueError("Date is empty.")
    # Strip trailing time component if present (e.g. "2026-05-01 10:22:00")
    if "T" in text:
        text = text.split("T", 1)[0]
    elif " " in text and len(text.split(" ", 1)[0]) >= 8 and re.match(r"^\d{2,4}[-/\.]\d{2}[-/\.]\d{2,4}$", text.split(" ", 1)[0]):
        text = text.split(" ", 1)[0]

    formats = (
        _ISO_FORMATS + _DAYFIRST_FORMATS + _MONTHFIRST_FORMATS
        if dayfirst
        else _ISO_FORMATS + _MONTHFIRST_FORMATS + _DAYFIRST_FORMATS
    )
    for fmt in formats:
        try:
            parsed = dt.datetime.strptime(text, fmt).date()
            if parsed.year < 1990 or parsed.year > 2100:
                raise ValueError("Date year out of supported range (1990–2100).")
            return parsed.isoformat()
        except ValueError:
            continue
    raise ValueError("Unrecognized date format.")


def compute_dedupe_hash(tx_date: str, description: str, amount_paise: int, occurrence: int) -> str:
    key = f"{tx_date}|{description.lower()}|{amount_paise}|{occurrence}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def preview_csv(raw_bytes: bytes, filename: str, *, header_row_index: int | None = None) -> CsvPreviewResponse:
    text, encoding = decode_csv_bytes(raw_bytes)
    delimiter = detect_delimiter(text)
    rows = parse_rows(text, delimiter)
    if not rows:
        raise CsvImportError("CSV file contains no rows.")

    hdr_idx = header_row_index if header_row_index is not None else detect_header_row(rows)
    if hdr_idx < 0 or hdr_idx >= len(rows):
        raise CsvImportError(f"Header row index {hdr_idx} is out of range.")

    headers = [_clean_cell(h) or f"column_{i+1}" for i, h in enumerate(rows[hdr_idx])]
    # Deduplicate duplicate header names deterministically
    seen: dict[str, int] = {}
    unique_headers: list[str] = []
    for h in headers:
        if h in seen:
            seen[h] += 1
            unique_headers.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            unique_headers.append(h)

    data_rows = [r for r in rows[hdr_idx + 1 :] if any(c.strip() for c in r)]
    sample_rows = [
        [_clean_cell(r[i]) if i < len(r) else "" for i in range(len(unique_headers))]
        for r in data_rows[:8]
    ]
    suggested = suggest_mapping(unique_headers, hdr_idx)

    logger.info("csv_preview total_data_rows=%d header_row=%d", len(data_rows), hdr_idx)
    return CsvPreviewResponse(
        filename=filename,
        delimiter=delimiter,
        encoding=encoding,
        header_row_index=hdr_idx,
        headers=unique_headers,
        sample_rows=sample_rows,
        total_data_rows=len(data_rows),
        suggested_mapping=suggested,
        preamble_rows_skipped=hdr_idx,
    )


def _unique_headers_for_row(raw_headers: list[str]) -> list[str]:
    headers = [_clean_cell(h) or f"column_{i+1}" for i, h in enumerate(raw_headers)]
    seen: dict[str, int] = {}
    out: list[str] = []
    for h in headers:
        if h in seen:
            seen[h] += 1
            out.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            out.append(h)
    return out


def _validate_mapping(mapping: ColumnMapping, headers: list[str]) -> None:
    if mapping.date_column not in headers:
        raise CsvImportError(f"Mapped date column '{mapping.date_column}' not found in CSV headers.")
    if mapping.description_column not in headers:
        raise CsvImportError(
            f"Mapped description column '{mapping.description_column}' not found in CSV headers."
        )
    if mapping.amount_mode == "signed":
        if not mapping.amount_column or mapping.amount_column not in headers:
            raise CsvImportError("Signed amount mode requires a valid 'amount_column'.")
    else:
        if not mapping.debit_column or mapping.debit_column not in headers:
            raise CsvImportError("Debit/Credit mode requires a valid 'debit_column'.")
        if not mapping.credit_column or mapping.credit_column not in headers:
            raise CsvImportError("Debit/Credit mode requires a valid 'credit_column'.")
    if mapping.balance_column and mapping.balance_column not in headers:
        raise CsvImportError(f"Mapped balance column '{mapping.balance_column}' not found in CSV headers.")


def _safe_preview(row: list[str]) -> str:
    joined = " | ".join(_clean_cell(c) for c in row[:5] if _clean_cell(c))
    return joined[:120]


def import_csv_bytes(
    conn: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str,
    mapping: ColumnMapping,
    *,
    as_of_date: str,
) -> CsvImportResponse:
    text, _encoding = decode_csv_bytes(raw_bytes)
    delimiter = detect_delimiter(text)
    rows = parse_rows(text, delimiter)
    if mapping.header_row_index >= len(rows):
        raise CsvImportError(f"Header row index {mapping.header_row_index} is out of range.")

    headers = _unique_headers_for_row(rows[mapping.header_row_index])
    _validate_mapping(mapping, headers)
    col_idx = {h: i for i, h in enumerate(headers)}

    def get_cell(row: list[str], col: str | None) -> str:
        if not col:
            return ""
        idx = col_idx[col]
        return row[idx] if idx < len(row) else ""

    rejected: list[RejectedRow] = []
    valid_records: list[dict] = []
    occurrence_counter: dict[tuple[str, str, int], int] = defaultdict(int)
    total_data_rows = 0

    for offset, row in enumerate(rows[mapping.header_row_index + 1 :], start=mapping.header_row_index + 2):
        # Skip completely empty trailing/spacer lines silently
        if not any(c.strip() for c in row):
            continue
        total_data_rows += 1

        try:
            tx_date = parse_tx_date(get_cell(row, mapping.date_column), dayfirst=mapping.date_dayfirst)
        except ValueError as exc:
            rejected.append(RejectedRow(row_number=offset, reason=str(exc), raw_preview=_safe_preview(row)))
            continue

        desc = clean_description(get_cell(row, mapping.description_column))
        if not desc:
            rejected.append(
                RejectedRow(row_number=offset, reason="Description is empty.", raw_preview=_safe_preview(row))
            )
            continue

        try:
            if mapping.amount_mode == "signed":
                amount_paise = parse_to_paise(get_cell(row, mapping.amount_column), allow_blank=False)
                if amount_paise is None or amount_paise == 0:
                    raise MoneyParseError("Amount must be non-zero.")
            else:
                debit_paise = parse_to_paise(get_cell(row, mapping.debit_column), allow_blank=True)
                credit_paise = parse_to_paise(get_cell(row, mapping.credit_column), allow_blank=True)
                debit_val = abs(debit_paise) if debit_paise not in (None, 0) else 0
                credit_val = abs(credit_paise) if credit_paise not in (None, 0) else 0
                if debit_val > 0 and credit_val > 0:
                    raise MoneyParseError("Both debit and credit columns contain non-zero values.")
                if debit_val == 0 and credit_val == 0:
                    raise MoneyParseError("Both debit and credit columns are empty or zero.")
                amount_paise = -debit_val if debit_val > 0 else credit_val
        except MoneyParseError as exc:
            rejected.append(RejectedRow(row_number=offset, reason=str(exc), raw_preview=_safe_preview(row)))
            continue

        balance_paise: int | None = None
        if mapping.balance_column:
            try:
                balance_paise = parse_to_paise(get_cell(row, mapping.balance_column), allow_blank=True)
            except MoneyParseError:
                rejected.append(
                    RejectedRow(
                        row_number=offset,
                        reason="Balance column contains an unrecognized number.",
                        raw_preview=_safe_preview(row),
                    )
                )
                continue

        occ_key = (tx_date, desc.lower(), amount_paise)
        occ_idx = occurrence_counter[occ_key]
        occurrence_counter[occ_key] += 1
        dedupe_hash = compute_dedupe_hash(tx_date, desc, amount_paise, occ_idx)

        valid_records.append(
            {
                "tx_date": tx_date,
                "description": desc,
                "merchant_norm": normalize_merchant(desc),
                "amount_paise": amount_paise,
                "balance_after_paise": balance_paise,
                "tx_type": "credit" if amount_paise > 0 else "debit",
                "dedupe_hash": dedupe_hash,
            }
        )

    batch_id = db.record_import_batch(
        conn,
        filename=filename,
        imported_as_of_date=as_of_date,
        total_rows=total_data_rows,
        inserted_rows=0,
        duplicate_rows=0,
        rejected_rows=len(rejected),
        column_mapping=mapping.model_dump(),
    )

    inserted = 0
    duplicates = 0
    for rec in valid_records:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO transactions (
                tx_date, description, merchant_norm, amount_paise, balance_after_paise,
                tx_type, import_batch_id, dedupe_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec["tx_date"],
                rec["description"],
                rec["merchant_norm"],
                rec["amount_paise"],
                rec["balance_after_paise"],
                rec["tx_type"],
                batch_id,
                rec["dedupe_hash"],
            ),
        )
        if cur.rowcount == 1:
            inserted += 1
        else:
            duplicates += 1

    conn.execute(
        """
        UPDATE import_batches
        SET inserted_rows = ?, duplicate_rows = ?, rejected_rows = ?
        WHERE id = ?
        """,
        (inserted, duplicates, len(rejected), batch_id),
    )

    latest_date: str | None = None
    latest_balance: int | None = None
    if valid_records:
        latest_row = conn.execute(
            """
            SELECT tx_date, balance_after_paise
            FROM transactions
            ORDER BY tx_date DESC, id DESC
            LIMIT 1
            """
        ).fetchone()
        if latest_row:
            latest_date = latest_row["tx_date"]
            latest_balance = latest_row["balance_after_paise"]

    logger.info(
        "csv_import batch_id=%d total=%d inserted=%d duplicates=%d rejected=%d",
        batch_id,
        total_data_rows,
        inserted,
        duplicates,
        len(rejected),
    )

    return CsvImportResponse(
        batch_id=batch_id,
        filename=filename,
        imported_as_of_date=as_of_date,
        total_rows=total_data_rows,
        inserted_rows=inserted,
        duplicate_rows=duplicates,
        rejected_rows=len(rejected),
        rejected_details=rejected,
        inferred_latest_date=latest_date,
        inferred_latest_balance_paise=latest_balance,
    )
