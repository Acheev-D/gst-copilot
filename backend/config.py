"""Runtime config. Everything is read at call time so tests and deployments can change env vars."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
RULES_PATH = BASE_DIR / "rules" / "cbic_rules.yaml"
SCENARIOS_DIR = BASE_DIR / "data" / "scenarios"

# Rounding tolerance in rupees for arithmetic and reconciliation comparisons.
TOLERANCE = 1.0

# Slabs the rate-sanity check accepts (GST 2.0 slabs effective 22 Sep 2025 per PIB NoteId 155151 & PRID 2279318).
# Override with env STATUTORY_SLABS="0,5,18,40".
DEFAULT_SLABS = [0.0, 5.0, 18.0, 40.0]


def statutory_slabs() -> list[float]:
    raw = os.getenv("STATUTORY_SLABS")
    if raw:
        return [float(x) for x in raw.split(",") if x.strip()]
    return DEFAULT_SLABS


def db_path() -> str:
    return os.getenv("DB_PATH", str(BASE_DIR / "gst_copilot.db"))


def gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "")


def groq_key() -> str:
    return os.getenv("GROQ_API_KEY", "")


# Model names are env-driven; check them against each provider's live model list before the demo.
def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def groq_model() -> str:
    return os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")


def llm_timeout() -> float:
    return float(os.getenv("LLM_TIMEOUT", "20"))


def retry_wait() -> float:
    return float(os.getenv("LLM_RETRY_WAIT", "1.0"))


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "*")
    return [o.strip() for o in raw.split(",") if o.strip()]


def rate_limit_per_min() -> int:
    return int(os.getenv("RATE_LIMIT_PER_MIN", "6"))


def rate_limit_per_hour() -> int:
    return int(os.getenv("RATE_LIMIT_PER_HOUR", "30"))


def max_daily_llm_calls() -> int:
    return int(os.getenv("MAX_DAILY_LLM_CALLS", "250"))


def max_upload_bytes() -> int:
    return int(os.getenv("MAX_UPLOAD_BYTES", "2097152"))


def max_invoice_rows() -> int:
    return int(os.getenv("MAX_INVOICE_ROWS", "500"))
