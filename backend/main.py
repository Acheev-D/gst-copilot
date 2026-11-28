"""FastAPI app. POST /api/runs starts a run; GET /api/runs/{id}/events replays persisted events
first and then streams live ones, so fast or cached runs never get missed by a late browser."""
import asyncio
import io
import json
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Body, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

# Load backend/.env if present; never override variables already set in the environment.
ENV_FILE = Path(__file__).resolve().parent / ".env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)

import config
from llm.router import LLMRouter
from orchestrator import TERMINAL_STEP, run_pipeline
from store import Store
from tools import parsers
from tools.gstin import validate_gstin

app = FastAPI(title="GST ITC Reconciliation Copilot")
app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _safe_cell(val):
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@"):
        return f"'{val}"
    return val


def _count_gstr2b_invoices(raw: bytes) -> int:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(400, "gstr2b file is not valid JSON")
    if isinstance(data, dict) and isinstance(data.get("invoices"), list):
        return len(data["invoices"])
    if isinstance(data, dict):
        b2b = ((data.get("data") or {}).get("docdata") or {}).get("b2b") or data.get("b2b")
        if isinstance(b2b, list):
            return sum(len(sup.get("inv", [])) for sup in b2b if isinstance(sup, dict))
    return 0


def get_store() -> Store:
    return Store()


def get_router(store: Store) -> LLMRouter:
    return LLMRouter(store)


def _scenario_dir(scenario_id: str):
    d = config.SCENARIOS_DIR / scenario_id
    if "/" in scenario_id or ".." in scenario_id or not d.is_dir():
        raise HTTPException(404, f"unknown scenario '{scenario_id}'")
    return d


@app.get("/api/health")
def health():
    from llm.router import default_providers
    providers = {k: p.configured() for k, p in default_providers().items()}
    return {"status": "ok", "providers_configured": providers}


@app.get("/api/scenarios")
def scenarios():
    out = []
    if config.SCENARIOS_DIR.is_dir():
        for d in sorted(config.SCENARIOS_DIR.iterdir()):
            meta = d / "meta.json"
            if meta.exists():
                out.append(json.loads(meta.read_text(encoding="utf-8")))
    return sorted(out, key=lambda m: (m.get("order", 99), m["id"]))


@app.post("/api/runs")
async def create_run(
    request: Request,
    background: BackgroundTasks,
    scenario_id: Optional[str] = Form(None),
    buyer_gstin: Optional[str] = Form(None),
    period: Optional[str] = Form(None),
    register: Optional[UploadFile] = File(None),
    gstr2b: Optional[UploadFile] = File(None),
):
    store = get_store()
    retry_after = store.check_and_record_rate_limit(
        _client_ip(request), config.rate_limit_per_min(), config.rate_limit_per_hour()
    )
    if retry_after is not None:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please try again later."},
            headers={"Retry-After": str(retry_after)},
        )

    if period is not None and period.strip():
        if not _PERIOD_RE.fullmatch(period.strip()):
            raise HTTPException(400, "Invalid period format; expected YYYY-MM")
        period = period.strip()
    else:
        period = None

    if scenario_id:
        d = _scenario_dir(scenario_id)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        reg_file = next(d.glob("register.*"))
        inputs = {
            "register_bytes": reg_file.read_bytes(), "register_name": reg_file.name,
            "gstr2b_bytes": (d / "gstr2b.json").read_bytes(), "gstr2b_name": "gstr2b.json",
            "buyer_gstin": buyer_gstin or meta["buyer_gstin"], "period": period or meta.get("period"),
            "label": meta.get("title", scenario_id)}
        problems = validate_gstin(inputs["buyer_gstin"])
    else:
        if not (register and gstr2b and buyer_gstin):
            raise HTTPException(422, "provide scenario_id, or register + gstr2b files and buyer_gstin")
        problems = validate_gstin(buyer_gstin)
        if problems:
            raise HTTPException(400, f"Invalid buyer_gstin: {'; '.join(problems)}")

        reg_name = register.filename or "register.csv"
        g2b_name = gstr2b.filename or "gstr2b.json"
        if not reg_name.lower().endswith((".csv", ".xlsx")):
            raise HTTPException(400, "register file must be .csv or .xlsx")
        if not g2b_name.lower().endswith(".json"):
            raise HTTPException(400, "gstr2b file must be .json")

        max_bytes = config.max_upload_bytes()
        reg_bytes = await register.read()
        g2b_bytes = await gstr2b.read()
        if not reg_bytes or not g2b_bytes:
            raise HTTPException(400, "uploaded file is empty")
        if len(reg_bytes) > max_bytes or len(g2b_bytes) > max_bytes:
            raise HTTPException(413, f"file exceeds maximum allowed size of {max_bytes} bytes")

        max_rows = config.max_invoice_rows()
        try:
            _, reg_rows = parsers._read_rows(reg_bytes, reg_name)
        except Exception:
            raise HTTPException(400, "register file could not be parsed")
        if len(reg_rows) > max_rows:
            raise HTTPException(400, f"register exceeds maximum of {max_rows} rows")
        if _count_gstr2b_invoices(g2b_bytes) > max_rows:
            raise HTTPException(400, f"gstr2b exceeds maximum of {max_rows} invoices")

        inputs = {
            "register_bytes": reg_bytes, "register_name": reg_name,
            "gstr2b_bytes": g2b_bytes, "gstr2b_name": g2b_name,
            "buyer_gstin": buyer_gstin, "period": period, "label": "uploaded files"}

    run_id = store.create_run({"label": inputs["label"], "buyer_gstin": inputs["buyer_gstin"],
                               "period": inputs["period"], "buyer_gstin_problems": problems})
    background.add_task(run_pipeline, run_id, inputs, store, get_router(store))
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run = get_store().get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, after: int = 0, max_seconds: int = 300,
                     last_event_id: Optional[str] = Header(None)):
    if last_event_id and last_event_id.isdigit():
        after = max(after, int(last_event_id))  # browsers resend this header when an SSE stream reconnects
    store = get_store()
    if not store.get_run(run_id):
        raise HTTPException(404, "run not found")

    async def stream():
        last, waited = after, 0.0
        while waited < max_seconds:
            events = store.get_events(run_id, last)  # replay first, then live: same code path
            for e in events:
                last = e["seq"]
                yield f"id: {e['seq']}\nevent: agent_event\ndata: {json.dumps(e)}\n\n"
                if e["step"] == TERMINAL_STEP:
                    return
            if not events:
                await asyncio.sleep(0.2)
                waited += 0.2

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/runs/{run_id}/approve")
def approve(run_id: str, body: dict = Body(...)):
    store = get_store()
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    if not run["result"]:
        raise HTTPException(409, f"run is {run['status']}; nothing to approve yet")
    decisions = body.get("decisions", {})
    valid = {f["flag_id"] for f in run["result"]["flags"]}
    unknown = [k for k in decisions if k not in valid]
    bad = [k for k, v in decisions.items() if v not in ("approve", "reject")]
    if unknown or bad:
        raise HTTPException(400, {"unknown_flag_ids": unknown, "invalid_decisions": bad})
    approvals = {**run["approvals"], **decisions}
    complete = valid.issubset(approvals)
    store.update_run(run_id, approvals=approvals, status="approved" if complete else "awaiting_approval")
    store.add_event(run_id, "human", "approval", "approved" if complete else "partial",
                    {"decided": len(approvals), "total": len(valid)})
    return {"status": "approved" if complete else "awaiting_approval", "decided": len(approvals), "total": len(valid)}


def _build_xlsx(run: dict, events: list[dict]) -> bytes:
    from openpyxl import Workbook
    r, wb = run["result"], Workbook()
    ws = wb.active
    ws.title = "Summary"
    for row in [("Period", r["period"]), ("Total ITC per register", r["total_register_itc"]),
                ("Eligible ITC (after approvals)", r["eligible_itc"]), ("ITC at risk", r["at_risk_itc"]),
                ("Matched invoices", r["matched"]), ("Missing in GSTR-2B", r["unmatched_register"]),
                ("In GSTR-2B only", r["unmatched_gstr2b"]), ("Confidence", r["confidence"]),
                ("Explanations by", r["explanation_source"]),
                ("Note", "Prototype output on the supplied data; not a filing and not tax advice.")]:
        ws.append([_safe_cell(c) for c in row])
    fl = wb.create_sheet("Flags")
    fl.append(["flag_id", "invoice", "rule", "severity", "itc_at_risk", "human_decision", "explanation", "evidence"])
    for f in r["flags"]:
        fl.append([_safe_cell(c) for c in [
            f["flag_id"], f["invoice_ref"], f["rule_id"], f["severity"], f["itc_at_risk"],
            run["approvals"].get(f["flag_id"], ""), r["explanations"].get(f["flag_id"], ""),
            json.dumps(f["evidence"], default=str),
        ]])
    au = wb.create_sheet("Audit trail")
    au.append(["seq", "agent", "step", "status", "payload"])
    for e in events:
        au.append([_safe_cell(c) for c in [
            e["seq"], e["agent"], e["step"], e["status"], json.dumps(e["payload"], default=str)[:2000],
        ]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@app.get("/api/runs/{run_id}/export")
def export(run_id: str, format: str = "xlsx"):
    store = get_store()
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    if run["status"] != "approved":
        raise HTTPException(409, "export unlocks after every flag has an approve/reject decision")
    events = store.get_events(run_id)
    if format == "json":
        return JSONResponse({"run": run, "audit_trail": events})
    from fastapi.responses import Response
    return Response(_build_xlsx(run, events),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="itc_claim_{run_id}.xlsx"'})
