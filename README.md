# FinPulse — Offline Personal Financial Health & Cash-Flow Copilot

**Team FinSyntax (`DMFT133_FinSyntax`) · TechFiesta'27 (PICT) · Problem Statement FT-05**

FinPulse runs **100% locally** on your device with zero cloud APIs, zero analytics, zero CDN scripts, and zero web fonts. All financial calculations run deterministically in Python using **integer paise** (`100 paise = ₹1`) and render in Indian numbering format (`₹1,23,456` / `−₹1,500`).

> **Disclaimer:** Forecasts are **estimates shown as a range**, never exact. FinPulse is an **informational tool, not financial advice**.

---

## Quick Start (Fresh Clone — Windows, macOS & Linux)

### Prerequisites
- **Node.js 18+** and **npm** (tested on **v22.17.1** / **npm 10.9.2**)
- **Python 3.11+** (tested on **3.12.10**)
- *(Optional)* **Ollama** running locally on `http://127.0.0.1:11434` for natural-language Q&A. FinPulse starts and works completely offline without Ollama.

### 1. Setup (One-Time)
From the project root (works in PowerShell, CMD, macOS Terminal, and Linux shell — no manual venv activation needed):
```bash
npm install
npm run setup
```
`npm run setup` automatically:
1. Creates `backend/.venv` using Python 3.11+ (if missing)
2. Installs Python dependencies from `backend/requirements.txt`
3. Generates seeded synthetic demo CSVs (`seed=42`) if missing
4. Installs frontend npm packages inside `frontend/`

### 2. Run Both Servers With One Command
```bash
npm run dev
```
- Starts **FastAPI** (`http://127.0.0.1:8000`) and **Vite** (`http://127.0.0.1:5173`) together with labelled logs (`[backend ]` and `[frontend]`).
- Automatically creates the SQLite database and tables if missing (existing data is never overwritten).
- Frontend communicates with the backend strictly through the **Vite `/api` proxy** — no hard-coded API URLs.
- Press **`Ctrl+C`** once to stop both servers cleanly.
- Prints clear instructions if setup has not been run, Python/Node is missing, or port `8000` / `5173` is already busy.

### 3. Open the App
- **Dashboard:** `http://127.0.0.1:5173`
- **API Docs:** `http://127.0.0.1:8000/docs`

### 4. Run Tests & Production Build
```bash
npm test
npm run build
```

> **Windows note:** You can still use `powershell -ExecutionPolicy Bypass -File scripts\start_windows.ps1` if preferred, though `npm run dev` is recommended because it streams labelled logs in one terminal and stops both servers on `Ctrl+C`.

---

## Optional Local LLM Setup (Ollama)

FinPulse **never** downloads an LLM model automatically and **never** calls cloud LLM APIs.
1. Install Ollama locally and ensure it binds to `http://127.0.0.1:11434`.
2. Pull a tool-calling local model of your choice (e.g., via `ollama pull <model>`).
3. Optionally set `FINPULSE_OLLAMA_MODEL=<model>` before launching the backend.
4. Every numeric claim in the assistant's reply is verified against Python tool output; any unverified number is blocked and replaced with a deterministic Python template.

---

## Architecture & Pages

| Page | Capabilities |
| --- | --- |
| **Overview** | Opening balance, lowest projected balance, Day-30 estimate + range, safety-limit alert & drivers, Smart Action suggestions, honest backtest metrics, health indicators (savings rate & EMI ratio w/ formulas), Isolation Forest anomalies, goals |
| **Cash Flow** | 15/30/60/90-day Recharts projection (actual history, predicted central line, shaded backtest error range, dashed safety limit, stress point) + day-by-day table |
| **Upload & Mapping** | Account baseline (`as_of_date`, balance, safety limit ₹5,000), 2-step CSV preview & flexible column mapper (signed or debit/credit, preamble detection), rejected row reasons, idempotent deduplication |
| **Transactions** | Rules + TF-IDF/Logistic Regression categoriser, Review Queue, Refunds & Transfers separation, Unusual spending filter, inline category correction that updates matching merchants & retrains immediately |
| **Recurring** | Income & expense cadence detection (`weekly`/`biweekly`/`monthly`/`quarterly`), confirm/dismiss/delete, manual recurring rules, upcoming planned items (`≥ as_of_date`), financial goals |
| **What-If** | Non-mutating scenario builder (new EMI, spending reduction, income change, one-time expense, move/cancel payment), baseline vs scenario overlay on one chart, delta KPIs |
| **Assistant** | Local Ollama tool-calling over 6 Pydantic-validated functions, missing-EMI clarification prompt, numeric verifier blocking invented figures, prompt-injection defence, graceful offline mode |

---

## Measured Prototype Metrics (`synthetic_6m`, 460 rows, seed 42)

*All metrics measured directly on this repo — nothing faked or hard-coded:*

- **TF-IDF + Logistic Regression fit:** `48.8 ms` (`473` samples including seed corpus & rule labels)
- **Isolation Forest fit:** `245.4 ms` (`383` variable debits, `10` flagged)
- **Holt-Winters (`ExponentialSmoothing`, weekly=7) fit:** `26.9 ms` (`195` daily observations)
- **Rolling-origin backtest** (`6` cutoffs × `7` days, `233.3 ms`):
  - Holt-Winters MAE: **`₹1,065.03`/day** (RMSE: `₹1,632.51`/day)
  - Simple average MAE: **`₹1,024.24`/day** (RMSE: `₹1,478.61`/day)
  - On this noisy synthetic dataset with large planted anomalies, **`simple_average`** achieved `₹40.79`/day lower MAE — reported honestly in the UI.

---

## Repository Layout

- `backend/` — Stateless FastAPI + SQLite + ML/forecasting services + pytest suite
- `frontend/` — React + TypeScript + Vite + Recharts (100% locally bundled)
- `data/synthetic/` — Seeded synthetic CSVs (`bank_format_a.csv`, `bank_format_b.csv`, `sample_bad_rows.csv`, `deck_30day_fixture.json`)
- `docs/` — Pitch deck, `LICENSES.md`, `DEMO_SCRIPT.md`, `CLAIMS_MATRIX.md`
- `scripts/` — `generate_synthetic.py`, `start_windows.ps1`

See [docs/LICENSES.md](docs/LICENSES.md) for all open-source dependency licences.
