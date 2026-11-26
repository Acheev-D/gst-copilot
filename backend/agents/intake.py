"""Intake agent: raw uploads -> IntakeResult. Deterministic column mapping first; the LLM
only helps when required columns cannot be mapped (or on a verifier loop-back)."""
from typing import Callable

from llm.prompts import column_mapping_prompt
from llm.router import LLMRouter
from models import ColumnMapping, IntakeResult
from tools import parsers

Emit = Callable[..., None]


def run_intake(inputs: dict, router: LLMRouter, emit: Emit, force_llm: bool = False) -> IntakeResult:
    name = inputs.get("register_name", "register.csv")
    reg = parsers.parse_register(inputs["register_bytes"], name)

    if (reg.missing or force_llm) and reg.headers:
        emit("intake", "llm_column_mapping", "running", {"missing": reg.missing})
        rows = parsers._read_rows(inputs["register_bytes"], name)[1]
        res = router.complete_json("intake", column_mapping_prompt(reg.headers, rows, parsers.FIELDS),
                                   ColumnMapping, prefer="groq")
        emit("intake", "llm_call", "done", res.event_payload("intake"))
        if res.data:
            reg = parsers.parse_register(inputs["register_bytes"], name, res.data.mapping)
            reg.warnings.append("column mapping assisted by LLM")
        else:
            reg.warnings.append("LLM unavailable for column mapping; using deterministic mapping only")

    g2b = parsers.parse_gstr2b(inputs["gstr2b_bytes"], inputs.get("gstr2b_name", "gstr2b.json"))
    period = inputs.get("period") or parsers.infer_period(reg.records) or parsers.infer_period(g2b.records)
    return IntakeResult(period=period, buyer_gstin=inputs["buyer_gstin"].strip().upper(),
                        register=reg.records, gstr2b=g2b.records,
                        parse_warnings=reg.warnings + g2b.warnings)
