"""Local configuration for FinPulse.

All defaults bind strictly to 127.0.0.1 with zero cloud endpoints.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("FINPULSE_DATA_DIR", str(PROJECT_ROOT / "backend" / ".data")))
DB_PATH = Path(os.environ.get("FINPULSE_DB_PATH", str(DATA_DIR / "finpulse.db")))
SYNTHETIC_DIR = PROJECT_ROOT / "data" / "synthetic"

HOST = "127.0.0.1"
PORT = int(os.environ.get("FINPULSE_PORT", "8000"))

ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
]

# Financial defaults (integer paise: 100 paise = ₹1)
DEFAULT_SAFETY_LIMIT_PAISE = 500_000  # ₹5,000
DEFAULT_AS_OF_DATE = "2026-10-31"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

# Optional local Ollama settings (used in Phase 6)
OLLAMA_URL = os.environ.get("FINPULSE_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("FINPULSE_OLLAMA_MODEL", "")
