"""Seeded synthetic bank statement generator for FinPulse.

Generates ONLY synthetic data (zero real bank data):
- data/synthetic/bank_format_a.csv      (6+ months, signed Amount, YYYY-MM-DD, noisy + anomalies)
- data/synthetic/bank_format_b.csv      (2nd bank format, preamble rows, DD/MM/YYYY, Debit/Credit)
- data/synthetic/sample_bad_rows.csv    (valid + invalid rows for validation UI/testing)
- data/synthetic/deck_30day_fixture.json (Slide 2 inputs only; NO expected outputs)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "data" / "synthetic"


def _paise_to_plain_str(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    abs_p = abs(paise)
    return f"{sign}{abs_p // 100}.{abs_p % 100:02d}"


def _build_format_a_rows(seed: int) -> list[dict]:
    rng = random.Random(seed)
    start_date = dt.date(2026, 4, 20)
    end_date = dt.date(2026, 10, 31)

    events: list[tuple[dt.date, str, int]] = []

    # Planted anomalies (clearly unusual variable debits)
    anomalies = [
        (dt.date(2026, 5, 16), "POS/CROMA ELECTRONICS PUNE/LAPTOP ACCESSORY", -1890000),
        (dt.date(2026, 6, 22), "UPI/{ref}/INDIGO AIRLINES BOOKING/indigo@pay", -1420000),
        (dt.date(2026, 8, 9), "POS/MANIPAL HOSPITAL DIAGNOSTICS/LAB PANEL", -985000),
        (dt.date(2026, 9, 19), "POS/DELL SERVICE CENTER/MOTHERBOARD REPAIR", -1150000),
        (dt.date(2026, 10, 14), "UPI/{ref}/MAKE MY TRIP RESORT/mmt@icici", -790000),
    ]
    anomaly_by_date: dict[dt.date, list[tuple[str, int]]] = {}
    for d, desc, amt in anomalies:
        anomaly_by_date.setdefault(d, []).append((desc, amt))

    # Refunds and self-transfers (positive amounts that must NOT be treated as income)
    refunds_and_transfers = [
        (dt.date(2026, 5, 11), "CR/REFUND AMAZON INDIA ORDER 40219", 145000),
        (dt.date(2026, 6, 14), "IMPS CR FROM SELF SAVINGS AC", 500000),
        (dt.date(2026, 7, 25), "UPI/{ref}/CASHBACK CREDIT SWIGGY/swiggy@axis", 24000),
        (dt.date(2026, 8, 28), "NEFT CR REVERSAL MYNTRA RETURN", 219900),
        (dt.date(2026, 9, 27), "IMPS TO SELF SAVINGS TRANSFER", -400000),
        (dt.date(2026, 10, 19), "CR/REFUND FLIPKART ORDER 88310", 129900),
    ]
    special_by_date: dict[dt.date, list[tuple[str, int]]] = {}
    for d, desc, amt in refunds_and_transfers:
        special_by_date.setdefault(d, []).append((desc, amt))

    # Merchant pools: (template, min_paise, max_paise, weight)
    variable_merchants = [
        ("UPI/{ref}/SWIGGY BANGALORE/swiggy@icici", 18000, 62000, 22),
        ("UPI/{ref}/ZOMATO ONLINE ORDER/zomato@hdfc", 22000, 74000, 18),
        ("UPI/{ref}/BLINKIT GROCERIES/blinkit@yes", 25000, 95000, 16),
        ("UPI/{ref}/ZEPTO MARKETPLACE/zepto@axis", 19000, 72000, 10),
        ("POS/DMART READY SUPERMARKET", 65000, 210000, 8),
        ("UPI/{ref}/UBER INDIA RIDES/uber@icici", 11000, 48000, 16),
        ("UPI/{ref}/OLA CABS TRIP/ola@paytm", 9500, 42000, 10),
        ("UPI/{ref}/RAPIDO BIKE TAXI/rapido@ybl", 4500, 16000, 8),
        ("POS/HPCL PETROL PUMP PUNE", 50000, 180000, 7),
        ("POS/AMAZON INDIA RETAIL", 45000, 240000, 10),
        ("POS/FLIPKART INTERNET PVT LTD", 39000, 195000, 6),
        ("POS/MYNTRA DESIGNS", 75000, 220000, 4),
        ("UPI/{ref}/APOLLO PHARMACY/apollo@hdfc", 16000, 88000, 6),
        ("UPI/{ref}/CHAI POINT CAFE/chaipoint@ybl", 8500, 28000, 14),
        ("UPI/{ref}/BLUE TOKAI COFFEE/bluetokai@icici", 18000, 46000, 8),
        ("UPI/{ref}/BOOKMYSHOW TICKETS/bms@icici", 32000, 98000, 5),
        ("UPI/{ref}/BIGBASKET DAILY/bb@axis", 22000, 84000, 8),
        # Intentionally ambiguous merchant labels for ML review queue
        ("UPI/{ref}/SURESH ENTERPRISES/suresh@okicici", 15000, 65000, 5),
        ("UPI/{ref}/RAHUL SHARMA/rahul99@ybl", 20000, 90000, 4),
        ("UPI/{ref}/LOCAL MART PUNE/lmart@okaxis", 14000, 55000, 5),
    ]
    templates = [m[0] for m in variable_merchants]
    weights = [m[3] for m in variable_merchants]

    cur = start_date
    while cur <= end_date:
        day = cur.day
        ref_base = rng.randint(100000000, 999999999)

        # Monthly recurring items
        if day == 1:
            salary_paise = 4800000 if cur < dt.date(2026, 8, 1) else 5000000
            events.append((cur, "NEFT CR ACME TECH SOLUTIONS SALARY", salary_paise))
        if day == 2:
            events.append((cur, f"UPI/{ref_base}/RENT TO LANDLORD SHARMA/sharma@sbi", -1200000))
        if day == 5:
            events.append((cur, "ACH DR HDFC HOME LOAN EMI 8821", -800000))
        if day == 10:
            elec = -rng.randint(165000, 225000)
            events.append((cur, f"BIL/BESCOM ELECTRICITY BILL {cur.strftime('%b').upper()}", elec))
        if day == 12:
            events.append((cur, "BIL/JIOFIBER BROADBAND PLAN", -99900))
        if day == 18:
            events.append((cur, "CARD/NETFLIX INDIA SUBSCRIPTION", -49900))
        if day == 21:
            events.append((cur, "CARD/SPOTIFY INDIA PREMIUM", -11900))

        # Weekly gym / milk-like recurring cadence every Monday
        if cur.weekday() == 0:
            events.append((cur, "UPI/{ref}/MILKBASKET WEEKLY TOPUP/milk@icici".format(ref=ref_base + 11), -35000))

        # Variable spend: slightly higher Fri-Sun (realistic weekly seasonality for Holt-Winters!)
        is_weekend = cur.weekday() in (4, 5, 6)
        tx_count = rng.choices([1, 2, 3], weights=[20, 50, 30] if is_weekend else [45, 45, 10])[0]
        for j in range(tx_count):
            idx = rng.choices(range(len(variable_merchants)), weights=weights, k=1)[0]
            tmpl, lo, hi, _ = variable_merchants[idx]
            amt = rng.randint(lo, hi)
            if is_weekend:
                amt = int(amt * 1.25)
            desc = tmpl.format(ref=ref_base + j * 17)
            events.append((cur, desc, -amt))

        for desc, amt in special_by_date.get(cur, []):
            events.append((cur, desc.format(ref=ref_base + 77), amt))

        for desc, amt in anomaly_by_date.get(cur, []):
            events.append((cur, desc.format(ref=ref_base + 99), amt))

        cur += dt.timedelta(days=1)

    # Sort chronologically and compute accurate running balance starting from ₹42,500
    events.sort(key=lambda e: e[0])
    balance_paise = 4250000
    rows: list[dict] = []
    for d, desc, amt_paise in events:
        balance_paise += amt_paise
        rows.append(
            {
                "Date": d.isoformat(),
                "Description": desc,
                "Amount": _paise_to_plain_str(amt_paise),
                "Balance": _paise_to_plain_str(balance_paise),
            }
        )
    return rows


def _write_format_a(rows: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Date", "Description", "Amount", "Balance"])
        writer.writeheader()
        writer.writerows(rows)


def _write_format_b(rows: list[dict], path: Path) -> None:
    # Take last ~60 days and rewrite in a different bank format with preamble rows
    subset = [r for r in rows if r["Date"] >= "2026-09-01"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["SAMPLE SYNTHETIC BANK - STATEMENT EXPORT (FORMAT B)"])
        writer.writerow(["Account: XXXX-XXXX-0000", "Period: 01/09/2026 to 31/10/2026"])
        writer.writerow([])
        writer.writerow(["Txn Date", "Narration", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
        for r in subset:
            d = dt.date.fromisoformat(r["Date"]).strftime("%d/%m/%Y")
            amt_float_str = r["Amount"]
            if amt_float_str.startswith("-"):
                withdrawal = amt_float_str[1:]
                deposit = ""
            else:
                withdrawal = ""
                deposit = amt_float_str
            writer.writerow([d, r["Description"], withdrawal, deposit, r["Balance"]])


def _write_sample_bad_rows(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Date", "Description", "Debit", "Credit", "Balance"])
        writer.writerow(["10/10/2026", "UPI/SWIGGY LUNCH", "320.00", "", "14680.00"])
        writer.writerow(["not-a-date", "UPI/BAD DATE ROW", "150.00", "", "14530.00"])
        writer.writerow(["11/10/2026", "", "200.00", "", "14330.00"])
        writer.writerow(["12/10/2026", "UPI/BOTH SIDES SET", "100.00", "50.00", "14280.00"])
        writer.writerow(["13/10/2026", "UPI/ZERO AMOUNT", "0", "", "14280.00"])
        writer.writerow(["14/10/2026", "UPI/BAD AMOUNT TEXT", "abc", "", "14280.00"])
        writer.writerow(["15/10/2026", "UPI/ZOMATO DINNER", "480.00", "", "bad_bal"])
        writer.writerow(["10/10/2026", "UPI/SWIGGY LUNCH", "320.00", "", "14680.00"])  # duplicate of row 1
        writer.writerow(["16/10/2026", "NEFT CR SALARY TEST", "", "45000.00", "59680.00"])


def _write_deck_fixture(path: Path) -> None:
    # Inputs ONLY from Slide 2 of FinPulse_TechFiesta27_Presentation.pptx.
    # Expected outputs live strictly in backend/tests/test_deck_scenario.py.
    fixture = {
        "name": "TechFiesta27 Slide 2 — 30-Day Cash-Flow Scenario",
        "as_of_date": "2026-11-01",
        "horizon_days": 30,
        "opening_balance_paise": 125000,   # ₹1,250
        "safety_limit_paise": 500000,      # ₹5,000
        "variable_spend_per_day_paise": 75000,  # ₹750/day on days 2–30
        "variable_spend_exempt_days": [1],      # Day 1 has no variable spend
        "recurring_inputs": [
            {
                "label": "Salary",
                "direction": "income",
                "amount_paise": 4500000,   # +₹45,000
                "day_of_month": 1,
                "date": "2026-11-01",
                "category": "Income",
            },
            {
                "label": "Rent",
                "direction": "expense",
                "amount_paise": -1200000,  # −₹12,000
                "day_of_month": 2,
                "date": "2026-11-02",
                "category": "Rent",
            },
            {
                "label": "Loan EMI",
                "direction": "expense",
                "amount_paise": -800000,   # −₹8,000
                "day_of_month": 5,
                "date": "2026-11-05",
                "category": "EMI",
            },
            {
                "label": "Utility Bills",
                "direction": "expense",
                "amount_paise": -300000,   # −₹3,000
                "day_of_month": 10,
                "date": "2026-11-10",
                "category": "Bills",
            },
        ],
    }
    path.write_text(json.dumps(fixture, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate seeded synthetic CSV datasets for FinPulse.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows_a = _build_format_a_rows(args.seed)
    path_a = OUT_DIR / "bank_format_a.csv"
    path_b = OUT_DIR / "bank_format_b.csv"
    path_bad = OUT_DIR / "sample_bad_rows.csv"
    path_deck = OUT_DIR / "deck_30day_fixture.json"

    _write_format_a(rows_a, path_a)
    _write_format_b(rows_a, path_b)
    _write_sample_bad_rows(path_bad)
    _write_deck_fixture(path_deck)

    print(f"Generated {len(rows_a)} rows in {path_a}")
    print(f"Generated Format B statement in {path_b}")
    print(f"Generated bad-row test CSV in {path_bad}")
    print(f"Generated deck 30-day input fixture in {path_deck}")


if __name__ == "__main__":
    main()
