"""One prompt per LLM task. The model maps columns and explains flags; it never computes numbers."""
import json
import re
from typing import Any

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


def sanitize_text(val: Any, limit: int = 160) -> str:
    """Strip control characters and truncate untrusted text before sending to an LLM."""
    s = _CTRL_RE.sub(" ", str(val))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def _sanitize_obj(obj: Any, limit: int = 160) -> Any:
    if isinstance(obj, str):
        return sanitize_text(obj, limit)
    if isinstance(obj, list):
        return [_sanitize_obj(x, limit) for x in obj]
    if isinstance(obj, dict):
        return {sanitize_text(k, 80) if isinstance(k, str) else k: _sanitize_obj(v, limit) for k, v in obj.items()}
    return obj


def column_mapping_prompt(headers: list[str], sample_rows: list[list], fields: list[str]) -> str:
    clean_headers = [sanitize_text(h, 160) for h in headers]
    clean_rows = [[sanitize_text(c, 160) for c in row] for row in sample_rows[:3]]
    return (
        "You map spreadsheet columns of an Indian GST purchase register to canonical field names.\n"
        f"Canonical fields: {fields}\n"
        f"Column headers: {json.dumps(clean_headers)}\n"
        f"Sample rows: {json.dumps(clean_rows, default=str)}\n"
        'Return {"mapping": {canonical_field: exact_header_text}} including only fields you are '
        "confident about. Use header text exactly as given. Do not invent headers."
    )


def explanation_prompt(flags: list[dict]) -> str:
    clean_flags = _sanitize_obj(flags, 160)
    return (
        "You explain GST input-tax-credit audit flags to a small-business owner in plain English, "
        "1-2 sentences each. Each flag was produced by a deterministic checker; use ONLY the facts in "
        "its evidence. Never add numbers, rates or legal claims that are not in the evidence. "
        "Do not decide eligibility.\n"
        f"Flags: {json.dumps(clean_flags, default=str)}\n"
        'Return {"explanations": {flag_id: text}} with exactly one entry per flag_id given.'
    )
