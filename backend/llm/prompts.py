"""One prompt per LLM task. The model maps columns and explains flags; it never computes numbers."""
import json


def column_mapping_prompt(headers: list[str], sample_rows: list[list], fields: list[str]) -> str:
    return (
        "You map spreadsheet columns of an Indian GST purchase register to canonical field names.\n"
        f"Canonical fields: {fields}\n"
        f"Column headers: {json.dumps(headers)}\n"
        f"Sample rows: {json.dumps(sample_rows[:3], default=str)}\n"
        'Return {"mapping": {canonical_field: exact_header_text}} including only fields you are '
        "confident about. Use header text exactly as given. Do not invent headers."
    )


def explanation_prompt(flags: list[dict]) -> str:
    return (
        "You explain GST input-tax-credit audit flags to a small-business owner in plain English, "
        "1-2 sentences each. Each flag was produced by a deterministic checker; use ONLY the facts in "
        "its evidence. Never add numbers, rates or legal claims that are not in the evidence. "
        "Do not decide eligibility.\n"
        f"Flags: {json.dumps(flags, default=str)}\n"
        'Return {"explanations": {flag_id: text}} with exactly one entry per flag_id given.'
    )
