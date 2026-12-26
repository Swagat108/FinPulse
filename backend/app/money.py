"""Integer-paise monetary parsing, arithmetic, and Indian number formatting.

All monetary values inside FinPulse are stored and computed strictly as int paise
(100 paise = ₹1). Floating-point arithmetic is never used for money.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MINUS_CHAR = "−"  # Unicode minus sign for clean display
_ZERO_MARKERS = {"", "-", "—", "–", "n/a", "na", "nil", "null", "none"}
_CURRENCY_RE = re.compile(r"(?:₹|rs\.?|inr|\s|,)", re.IGNORECASE)
_DR_CR_RE = re.compile(r"^(.*?)\s*\b(dr|cr)\.?$", re.IGNORECASE)


class MoneyParseError(ValueError):
    """Raised when a textual monetary amount cannot be parsed cleanly."""


def parse_to_paise(raw: str | int | Decimal | None, *, allow_blank: bool = False) -> int | None:
    """Parse a currency string/number into signed integer paise.

    Supports formats such as:
    - "1,23,456.75", "₹45,000", "Rs. 1,500.50", "INR -320"
    - "(1,500.00)" accounting negatives
    - Unicode minus "−1,500"
    - Trailing "Dr" (negative) / "Cr" (positive) indicators
    """
    if raw is None:
        if allow_blank:
            return None
        raise MoneyParseError("Amount is missing.")

    if isinstance(raw, bool):
        raise MoneyParseError("Boolean is not a valid amount.")

    if isinstance(raw, int):
        return raw * 100

    if isinstance(raw, Decimal):
        return int((raw * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    text = str(raw).strip()
    if text.lower() in _ZERO_MARKERS:
        if allow_blank:
            return None
        raise MoneyParseError("Amount is empty.")

    # Normalize Unicode minus signs
    text = text.replace("−", "-").replace("–", "-")

    sign = 1
    # Check trailing Dr/Cr marker
    m_drcr = _DR_CR_RE.match(text)
    if m_drcr:
        text = m_drcr.group(1).strip()
        if m_drcr.group(2).lower() == "dr":
            sign = -1

    # Check accounting parentheses: (1,500.00)
    if text.startswith("(") and text.endswith(")"):
        sign = -1
        text = text[1:-1].strip()

    cleaned = _CURRENCY_RE.sub("", text)
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]
    elif cleaned.startswith("-"):
        sign *= -1
        cleaned = cleaned[1:]

    if not cleaned or not re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        raise MoneyParseError(f"Unrecognized amount format.")

    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise MoneyParseError("Invalid decimal amount.") from exc

    paise = int((dec * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return sign * paise


def _indian_group(digits: str) -> str:
    """Format an unsigned integer string using the Indian numbering system."""
    if len(digits) <= 3:
        return digits
    last_three = digits[-3:]
    rest = digits[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last_three


def format_inr(paise: int, *, show_paise: bool = False, show_plus: bool = False) -> str:
    """Format integer paise in Indian numbering format.

    Examples:
        12345600 -> "₹1,23,456"
        -150000  -> "−₹1,500"
        123450   -> "₹1,234.50" (when show_paise=True)
    """
    if not isinstance(paise, int):
        raise TypeError("paise must be an int")

    negative = paise < 0
    abs_paise = abs(paise)
    rupees, rem_paise = divmod(abs_paise, 100)

    if show_paise:
        body = f"{_indian_group(str(rupees))}.{rem_paise:02d}"
    else:
        rounded_rupees = (abs_paise + 50) // 100
        body = _indian_group(str(rounded_rupees))

    if negative:
        return f"{MINUS_CHAR}₹{body}"
    if show_plus and paise > 0:
        return f"+₹{body}"
    return f"₹{body}"
