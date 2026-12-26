"""Unit tests for integer-paise parsing and Indian currency formatting."""

from __future__ import annotations

import pytest

from app.money import MoneyParseError, format_inr, parse_to_paise


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("123456", 12345600),
        ("1,23,456.75", 12345675),
        ("₹45,000", 4500000),
        ("Rs. 1,500.50", 150050),
        ("INR -320", -32000),
        ("−1,500", -150000),
        ("(1,500.00)", -150000),
        ("2500.00 Dr", -250000),
        ("45000 Cr", 4500000),
        ("+450", 45000),
        ("0.01", 1),
    ],
)
def test_parse_to_paise_valid(raw: str, expected: int) -> None:
    assert parse_to_paise(raw) == expected


def test_parse_to_paise_blank_handling() -> None:
    assert parse_to_paise("", allow_blank=True) is None
    assert parse_to_paise("—", allow_blank=True) is None
    assert parse_to_paise("N/A", allow_blank=True) is None
    with pytest.raises(MoneyParseError):
        parse_to_paise("")
    with pytest.raises(MoneyParseError):
        parse_to_paise("not-money")


@pytest.mark.parametrize(
    ("paise", "show_paise", "show_plus", "expected"),
    [
        (12345600, False, False, "₹1,23,456"),
        (-150000, False, False, "−₹1,500"),
        (4500000, False, True, "+₹45,000"),
        (0, False, False, "₹0"),
        (500000, False, False, "₹5,000"),
        (12345678900, False, False, "₹12,34,56,789"),
        (123450, True, False, "₹1,234.50"),
        (123450, False, False, "₹1,235"),
    ],
)
def test_format_inr(paise: int, show_paise: bool, show_plus: bool, expected: str) -> None:
    assert format_inr(paise, show_paise=show_paise, show_plus=show_plus) == expected
