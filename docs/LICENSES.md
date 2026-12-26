# Open-Source Dependency Licences

FinPulse uses only open-source libraries. All application code in this repository is written from scratch for TechFiesta'27 (Team FinSyntax, `DMFT133_FinSyntax`).

*Versions verified on this machine during `release/hardening`.*

## Backend (Python 3.12.10)

| Library | Installed Version | Purpose | Licence |
| --- | --- | --- | --- |
| Python | `3.12.10` | Runtime & stdlib (`sqlite3`, `csv`, `hashlib`, `decimal`) | PSF-2.0 |
| FastAPI | `0.168.5` | Stateless local HTTP API | MIT |
| Uvicorn | `0.58.0` | ASGI server bound to `127.0.0.1` | BSD-3-Clause |
| Pydantic | `2.14.4` | Request/response & LLM tool-argument validation | MIT |
| python-multipart | `0.0.37` | Local CSV upload parsing | Apache-2.0 |
| pandas | `2.3.3` | Tabular CSV/time-series manipulation | BSD-3-Clause |
| NumPy | `2.5.5` | Numerical array operations | BSD-3-Clause |
| scikit-learn | `1.10.0` | TF-IDF, Logistic Regression, Isolation Forest | BSD-3-Clause |
| statsmodels | `0.15.0` | Holt-Winters (`ExponentialSmoothing`) forecasting | BSD-3-Clause |
| httpx | `0.29.0` | Local HTTP client (Ollama + FastAPI TestClient) | BSD-3-Clause |
| pytest | `8.4.2` | Automated test suite | MIT |

## Frontend (Locally Bundled via Vite)

| Library | Declared Range | Purpose | Licence |
| --- | --- | --- | --- |
| React / React DOM | `^18.3.1` | UI framework | MIT |
| TypeScript | `^5.7.2` | Static typing | Apache-2.0 |
| Vite | `^6.0.5` (`6.4.6` built) | Local dev server & production bundler | MIT |
| Recharts | `^2.15.0` | Locally bundled SVG charts | MIT |
| Lucide React | `^0.468.0` | Locally bundled UI icons (zero CDN) | ISC |

## Optional Local LLM Runtime

| Tool | Purpose | Licence |
| --- | --- | --- |
| Ollama | Optional localhost LLM inference (`127.0.0.1:11434`, not bundled/auto-downloaded) | MIT |

*Zero cloud APIs, analytics scripts, CDN scripts, or web fonts are used.*
