"""Tests for rate limiting, daily LLM quota guard, upload/input hardening, formula escaping, and security headers."""
import io
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook

import config
from llm.prompts import column_mapping_prompt, explanation_prompt, sanitize_text
from llm.router import LLMRouter, Provider
from main import _build_xlsx, app
from models import ExplanationSet
from orchestrator import run_pipeline
from store import Store

SMOKE = config.SCENARIOS_DIR / "smoke"
META = json.loads((SMOKE / "meta.json").read_text())


def test_rate_limit_per_ip_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "2")
    monkeypatch.setenv("RATE_LIMIT_PER_HOUR", "10")
    c = TestClient(app)

    assert c.post("/api/runs", data={"scenario_id": "smoke"}, headers={"X-Forwarded-For": "203.0.113.5"}).status_code == 200
    assert c.post("/api/runs", data={"scenario_id": "smoke"}, headers={"X-Forwarded-For": "203.0.113.5"}).status_code == 200

    blocked = c.post("/api/runs", data={"scenario_id": "smoke"}, headers={"X-Forwarded-For": "203.0.113.5"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1

    # Different IP is not blocked
    other = c.post("/api/runs", data={"scenario_id": "smoke"}, headers={"X-Forwarded-For": "203.0.113.6"})
    assert other.status_code == 200


def test_oversized_file_and_bad_extensions_and_gstin_rejected(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "100")
    c = TestClient(app)
    g2b_bytes = (SMOKE / "gstr2b.json").read_bytes()

    # Oversized register (> 100 bytes)
    big_csv = b"Supplier GSTIN,Invoice No,Invoice Date,Taxable Value,CGST,SGST,IGST,Rate,HSN,Description\n" + b"x" * 120
    res = c.post(
        "/api/runs",
        data={"buyer_gstin": META["buyer_gstin"]},
        files={"register": ("register.csv", big_csv), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert res.status_code == 413

    # Bad extension
    res_ext = c.post(
        "/api/runs",
        data={"buyer_gstin": META["buyer_gstin"]},
        files={"register": ("register.txt", b"a,b\n1,2\n"), "gstr2b": ("gstr2b.json", g2b_bytes[:50])},
    )
    assert res_ext.status_code == 400

    # Bad buyer GSTIN upfront
    res_gstin = c.post(
        "/api/runs",
        data={"buyer_gstin": "INVALIDGSTIN"},
        files={"register": ("register.csv", b"a\n1\n"), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert res_gstin.status_code == 400

    # Bad period format upfront
    res_period = c.post(
        "/api/runs",
        data={"buyer_gstin": META["buyer_gstin"], "period": "10-2026"},
        files={"register": ("register.csv", b"a\n1\n"), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert res_period.status_code == 400


def test_over_max_rows_rejected(monkeypatch):
    monkeypatch.setenv("MAX_INVOICE_ROWS", "500")
    c = TestClient(app)

    header = "Supplier GSTIN,Invoice No,Invoice Date,Taxable Value,CGST,SGST,IGST,Rate,HSN,Description\n"
    row = f"{META['buyer_gstin']},INV-1,2026-10-01,100,9,9,0,18,4820,Pens\n"
    csv_501 = (header + row * 501).encode("utf-8")

    res = c.post(
        "/api/runs",
        data={"buyer_gstin": META["buyer_gstin"]},
        files={"register": ("register.csv", csv_501), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert res.status_code == 400
    assert "500" in res.json()["detail"]


def test_daily_llm_quota_guard_routes_to_template_mode(monkeypatch):
    monkeypatch.setenv("MAX_DAILY_LLM_CALLS", "1")
    store = Store()
    calls = []

    def fake_gem(prompt, timeout):
        calls.append(prompt)
        return '{"explanations": {"a": "ok"}}'

    prov = {"gemini": Provider(lambda: True, fake_gem), "groq": Provider(lambda: False, None)}
    router = LLMRouter(store, prov)

    # First uncached call consumes the 1 daily quota slot
    r1 = router.complete_json("decision", "prompt-1", ExplanationSet)
    assert r1.provider == "gemini" and not r1.degraded

    # Identical cached prompt still hits cache (0 external calls)
    r_cached = router.complete_json("decision", "prompt-1", ExplanationSet)
    assert r_cached.provider == "cache" and r_cached.cache_hit and len(calls) == 1

    # Second uncached call hits quota_guard -> degraded template mode
    run_id = store.create_run({})
    inputs = {
        "register_bytes": (SMOKE / "register.csv").read_bytes(),
        "register_name": "register.csv",
        "gstr2b_bytes": (SMOKE / "gstr2b.json").read_bytes(),
        "buyer_gstin": META["buyer_gstin"],
        "period": META["period"],
        "label": "smoke",
    }
    run_pipeline(run_id, inputs, store, router)
    run = store.get_run(run_id)
    assert run["status"] == "awaiting_approval"
    assert run["result"]["explanation_source"] == "template"
    llm_ev = [e["payload"] for e in store.get_events(run_id) if e["step"] == "llm_call"][0]
    assert llm_ev["fallback_reason"] == "quota_guard"
    assert llm_ev["degraded"] is True


def test_xlsx_formula_injection_escaped():
    run = {
        "approvals": {"f1": "approve"},
        "result": {
            "period": "=CMD|' /C calc'!A0",
            "total_register_itc": 100.0,
            "eligible_itc": 0.0,
            "at_risk_itc": 100.0,
            "matched": 1,
            "unmatched_register": 0,
            "unmatched_gstr2b": 0,
            "confidence": 1.0,
            "explanation_source": "template",
            "flags": [{
                "flag_id": "f1",
                "invoice_ref": "+SUM(1,2)",
                "rule_id": "-1+1",
                "severity": "block",
                "itc_at_risk": 100.0,
                "evidence": {"description": "@evil()"},
            }],
            "explanations": {"f1": "=HYPERLINK(\"http://evil.com\")"},
        },
    }
    xlsx_bytes = _build_xlsx(run, [{"seq": 1, "agent": "a", "step": "s", "status": "ok", "payload": {"x": "=1+1"}}])
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    assert wb["Summary"]["B1"].value == "'=CMD|' /C calc'!A0"
    flags_row = [cell.value for cell in wb["Flags"][2]]
    assert flags_row[1] == "'+SUM(1,2)"
    assert flags_row[2] == "'-1+1"
    assert flags_row[6].startswith("'=")


def test_prompt_sanitization_and_security_headers():
    dirty = "Motor\x00\x07 vehicle\n\t" + "A" * 200
    cleaned = sanitize_text(dirty, 160)
    assert "\x00" not in cleaned and "\x07" not in cleaned and len(cleaned) == 160

    p1 = column_mapping_prompt([dirty], [[dirty]], ["description"])
    p2 = explanation_prompt([{"flag_id": "f1", "rule_id": "R", "evidence": {"description": dirty}}])
    assert "\x00" not in p1 and "\x00" not in p2

    c = TestClient(app)
    resp = c.get("/api/health")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
