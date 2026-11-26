"""FastAPI app. POST /api/runs starts a run; GET /api/runs/{id}/events replays persisted events
first and then streams live ones, so fast or cached runs never get missed by a late browser."""
import asyncio
import io
import json
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Body, FastAPI, File, Form, Header, HTTPException, UploadFile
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
from tools.gstin import validate_gstin

app = FastAPI(title="GST ITC Reconciliation Copilot")
app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["*"], allow_headers=["*"])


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
    background: BackgroundTasks,
    scenario_id: Optional[str] = Form(None),
    buyer_gstin: Optional[str] = Form(None),
    period: Optional[str] = Form(None),
    register: Optional[UploadFile] = File(None),
    gstr2b: Optional[UploadFile] = File(None),
):
    if scenario_id:
        d = _scenario_dir(scenario_id)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        reg_file = next(d.glob("register.*"))
        inputs = {
            "register_bytes": reg_file.read_bytes(), "register_name": reg_file.name,
            "gstr2b_bytes": (d / "gstr2b.json").read_bytes(), "gstr2b_name": "gstr2b.json",
            "buyer_gstin": buyer_gstin or meta["buyer_gstin"], "period": period or meta.get("period"),
            "label": meta.get("title", scenario_id)}
    else:
        if not (register and gstr2b and buyer_gstin):
            raise HTTPException(422, "provide scenario_id, or register + gstr2b files and buyer_gstin")
        inputs = {
            "register_bytes": await register.read(), "register_name": register.filename or "register.csv",
            "gstr2b_bytes": await gstr2b.read(), "gstr2b_name": gstr2b.filename or "gstr2b.json",
            "buyer_gstin": buyer_gstin, "period": period, "label": "uploaded files"}

    problems = validate_gstin(inputs["buyer_gstin"])
    store = get_store()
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
        ws.append(row)
    fl = wb.create_sheet("Flags")
    fl.append(["flag_id", "invoice", "rule", "severity", "itc_at_risk", "human_decision", "explanation", "evidence"])
    for f in r["flags"]:
        fl.append([f["flag_id"], f["invoice_ref"], f["rule_id"], f["severity"], f["itc_at_risk"],
                   run["approvals"].get(f["flag_id"], ""), r["explanations"].get(f["flag_id"], ""),
                   json.dumps(f["evidence"], default=str)])
    au = wb.create_sheet("Audit trail")
    au.append(["seq", "agent", "step", "status", "payload"])
    for e in events:
        au.append([e["seq"], e["agent"], e["step"], e["status"], json.dumps(e["payload"], default=str)[:2000]])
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
