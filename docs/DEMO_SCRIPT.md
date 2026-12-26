# FinPulse — 3-Minute Hackathon Demo Script (TechFiesta'27 · FT-05)

**Setup before presenting:**
1. Turn off Wi-Fi/internet (optional, proves 100% offline live!).
2. Run `powershell -ExecutionPolicy Bypass -File scripts\start_windows.ps1`.
3. Open `http://127.0.0.1:5173` on projector (zoom 110% if helpful).

---

### 0:00 – 0:25 · The Hook & Privacy Guarantee
- Point to the header badge **`100% Local · Offline`** and disclaimer banner (*"Informational tool, not financial advice. Forecasts are estimates shown as a range."*).
- *"Most expense apps only look backward and send bank statements to the cloud. FinPulse runs 100% locally on this laptop — Python calculates every rupee in integer paise, SQLite stores data locally, and nothing leaves the device."*
- Click **`Load demo data`** (loads **460 synthetic transactions**, 6.5 months, seed `42`).

### 0:25 – 0:55 · Read → Sort (CSV Mapper + Hybrid ML)
- Switch to **Upload & Mapping**: show flexible column mapper (supports both signed `Amount` and separate `Debit`/`Credit`, preamble header skipping, rejected row reasons, zero duplicate re-uploads).
- Switch to **Transactions**:
  - Show rule hits (`Swiggy → Food`, `Rent`, `EMI`, `Netflix`) and click **Refunds & Transfers** tab (*"Positive credits like Amazon refunds and self-transfers are NOT blindly counted as income."*).
  - Click **Review Queue** tab → change an ambiguous merchant (e.g., `Suresh Enterprises`) from the dropdown to **`Groceries`**. Point out the confirmation banner showing **updated matching rows + measured TF-IDF/LogReg retrain time (~20–50 ms)**.

### 0:55 – 1:15 · Find Repeats (Recurring Detection)
- Switch to **Recurring**: show detected **Salary**, **Rent**, **Home Loan EMI**, **BESCOM Electricity** (grouped across month names!), **JioFiber**, **Netflix**, **Spotify**, and weekly **MilkBasket** — all with `next_expected_date > as_of_date`.
- Explain: *"Every active recurring payment is linked and removed from historical variable spend so it is counted ONCE."*

### 1:15 – 1:55 · Look Ahead, Warn & Smart Actions (Overview + Cash Flow)
- Switch to **Overview**:
  - Show the **4 KPIs**, the **Cash-Flow Alert** card naming the **first breach date**, **lowest projected balance**, and **ranked driving payments**.
  - Scroll to **Smart Action Suggestions**: show 2–3 safe options simulated through the exact same What-If engine and ranked by revised lowest balance (*"Never suggests skipping an EMI or bill; due-date moves always state 'only if the provider allows it'."*).
  - Point to **Forecast Method & Honest Backtest**: show exact measured MAE/RMSE for Holt-Winters vs simple average (*"We report errors honestly — we never hide when simple average beats seasonal smoothing on noisy data."*).
  - Point to **Financial Health Indicators** (exact formulas for Savings Rate and EMI-to-Income Ratio) and **Unusual Spending (Isolation Forest)** with plain-language `₹` reasons.
- Switch briefly to **Cash Flow** (`30d` / `60d`): show actual history, dashed predicted estimate, shaded range band, dashed safety limit, and stress point marker.

### 1:55 – 2:35 · What-If Simulator (Non-Mutating)
- Switch to **What-If**:
  - Click **`Preset: New EMI ₹3,000 (day 15)`** → show baseline vs scenario on one chart + delta KPIs.
  - Click **`Preset: Spend ₹5,000 less (days 11–30)`** → show balance lifting clearly without modifying any database rows.
  - *(Mention deterministic Slide 2 test suite: Day 1 = `₹46,250`, Day 10 = `₹16,500`, alert Day 26 = `₹4,500`, Day 30 = `₹1,500`; `−₹5,000` spend → `₹6,500` no alert; `+₹3,000` EMI → `−₹1,500`.)*

### 2:35 – 3:00 · Natural-Language Assistant & Guardrails
- Switch to **Assistant**:
  - Click **`Can I afford a new EMI?`** → show deterministic clarification asking for amount and day of month.
  - Point to the 6 approved Pydantic-validated tools and note: *"If a local Ollama LLM invents any number missing from Python's output, our verifier blocks it and falls back to a deterministic template — and when Ollama is offline, the rest of FinPulse keeps working 100%."*
- Close on **Delete all my data** button (privacy control) and Q&A.
