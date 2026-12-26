# Open-Source Dependency Licences

FinPulse uses only open-source libraries. All code in this repository is written from scratch for TechFiesta'27 (Team FinSyntax, `DMFT133_FinSyntax`).

> Note: Exact installed versions will be finalized and verified in Phase 8 (`docs/LICENSES.md` audit).

## Backend (Python)

| Library | Purpose | Licence |
| --- | --- | --- |
| Python 3.12 | Runtime & stdlib (`sqlite3`, `csv`, `hashlib`, `decimal`) | PSF-2.0 |
| FastAPI | Stateless local HTTP API | MIT |
| Uvicorn | ASGI server bound to `127.0.0.1` | BSD-3-Clause |
| Pydantic v2 | Request/response & tool-argument validation | MIT |
| python-multipart | Local CSV file upload parsing | Apache-2.0 |
| pandas | Tabular CSV/time-series manipulation | BSD-3-Clause |
| NumPy | Numerical array operations | BSD-3-Clause |
| scikit-learn | TF-IDF, Logistic Regression, Isolation Forest | BSD-3-Clause |
| statsmodels | Holt-Winters (`ExponentialSmoothing`) forecasting | BSD-3-Clause |
| httpx | Local HTTP client (Ollama + API test client) | BSD-3-Clause |
| pytest | Automated test suite | MIT |

## Frontend (Node / Browser, locally bundled)

| Library | Purpose | Licence |
| --- | --- | --- |
| React & React DOM | UI framework | MIT |
| TypeScript | Static typing | Apache-2.0 |
| Vite | Local dev server & production bundler | MIT |
| Recharts | Locally bundled SVG charts | MIT |
| Lucide React | Locally bundled UI icons (zero CDN) | ISC |

## Optional Local LLM Runtime

| Tool | Purpose | Licence |
| --- | --- | --- |
| Ollama | Optional localhost LLM inference (`127.0.0.1:11434`) | MIT |

*Zero cloud APIs, analytics scripts, CDN scripts, or web fonts are used.*
