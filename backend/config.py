"""Runtime config. Everything is read at call time so tests and deployments can change env vars."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
RULES_PATH = BASE_DIR / "rules" / "cbic_rules.yaml"
SCENARIOS_DIR = BASE_DIR / "data" / "scenarios"

# Rounding tolerance in rupees for arithmetic and reconciliation comparisons.
TOLERANCE = 1.0

# Slabs the rate-sanity check accepts. VERIFY against the current GST rate notifications
# before the demo; this is a permissive union of historical and current slabs, not a claim
# about any HSN code's rate. Override with env STATUTORY_SLABS="0,5,18,40".
DEFAULT_SLABS = [0, 0.1, 0.25, 1.5, 3, 5, 12, 18, 28, 40]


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
