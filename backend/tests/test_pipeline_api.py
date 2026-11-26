import json

from fastapi.testclient import TestClient

import config
from llm.router import LLMRouter, Provider
from main import app
from orchestrator import run_pipeline
from store import Store

SMOKE = config.SCENARIOS_DIR / "smoke"
EXPECTED = json.loads((SMOKE / "expected_results.json").read_text())
META = json.loads((SMOKE / "meta.json").read_text())


def inputs():
    return {"register_bytes": (SMOKE / "register.csv").read_bytes(), "register_name": "register.csv",
            "gstr2b_bytes": (SMOKE / "gstr2b.json").read_bytes(), "buyer_gstin": META["buyer_gstin"],
            "period": META["period"], "label": "smoke"}


def flags_of(result):
    return {f["flag_id"]: f["severity"] for f in result["flags"]}


def check_against_expected(result):
    assert flags_of(result) == EXPECTED["flags"]
    for k in ("matched", "unmatched_register", "unmatched_gstr2b", "total_register_itc", "at_risk_itc", "eligible_itc"):
        assert result[k] == EXPECTED[k], k


def test_pipeline_degraded_mode_still_completes_and_matches_expected():
    store = Store()
    run_id = store.create_run({})
    dead = {"gemini": Provider(lambda: False, None), "groq": Provider(lambda: False, None)}
    run_pipeline(run_id, inputs(), store, LLMRouter(store, dead))
    run = store.get_run(run_id)
    assert run["status"] == "awaiting_approval"
    check_against_expected(run["result"])
    assert run["result"]["explanation_source"] == "template"
    assert all(f["flag_id"] in run["result"]["explanations"] for f in run["result"]["flags"])
    steps = [(e["agent"], e["step"]) for e in store.get_events(run_id)]
    assert steps[0] == ("orchestrator", "run_started") and steps[-1] == ("orchestrator", "run_complete")


def test_llm_explanations_vetted_and_hallucinated_flag_rejected():
    store = Store()
    run_id = store.create_run({})
    inv_flag = next(k for k in EXPECTED["flags"] if k.endswith("RECON_MISSING_IN_2B"))
    reply = json.dumps({"explanations": {inv_flag: "Not in GSTR-2B yet.", "made:up:FLAG": "invented claim"}})
    prov = {"gemini": Provider(lambda: True, lambda p, t: reply), "groq": Provider(lambda: False, None)}
    run_pipeline(run_id, inputs(), store, LLMRouter(store, prov))
    result = store.get_run(run_id)["result"]
    assert result["explanation_source"] == "llm"
    assert result["explanations"][inv_flag] == "Not in GSTR-2B yet."
    assert any("made:up:FLAG" in r for r in result["rejected_llm_claims"])
    assert "made:up:FLAG" not in result["explanations"]


def test_bad_register_loops_back_then_needs_input():
    store = Store()
    run_id = store.create_run({})
    bad = {**inputs(), "register_bytes": b"Foo,Bar\n1,2\n"}
    dead = {"gemini": Provider(lambda: False, None), "groq": Provider(lambda: False, None)}
    run_pipeline(run_id, bad, store, LLMRouter(store, dead))
    run = store.get_run(run_id)
    steps = [e["step"] for e in store.get_events(run_id)]
    assert run["status"] == "needs_input" and steps.count("loop_back") == 2 and steps[-1] == "run_complete"


def test_api_end_to_end_with_late_sse_replay_approve_export():
    c = TestClient(app)
    assert c.get("/api/health").json()["status"] == "ok"
    assert [s["id"] for s in c.get("/api/scenarios").json()] == ["clean", "violations", "complex", "smoke"]

    r = c.post("/api/runs", data={"scenario_id": "smoke"})
    run_id = r.json()["run_id"]
    # TestClient runs the background task before returning, so the run is already finished
    # when we open the stream: events must still be replayed completely from SQLite.
    with c.stream("GET", f"/api/runs/{run_id}/events") as s:
        body = "".join(s.iter_text())
    events = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert events[0]["step"] == "run_started" and events[-1]["step"] == "run_complete"
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))

    run = c.get(f"/api/runs/{run_id}").json()
    check_against_expected(run["result"])
    assert c.get(f"/api/runs/{run_id}/export").status_code == 409  # gated until approved

    ids = list(EXPECTED["flags"])
    assert c.post(f"/api/runs/{run_id}/approve", json={"decisions": {"nope": "approve"}}).status_code == 400
    part = c.post(f"/api/runs/{run_id}/approve", json={"decisions": {ids[0]: "approve"}}).json()
    assert part["status"] == "awaiting_approval"
    done = c.post(f"/api/runs/{run_id}/approve", json={"decisions": {i: "reject" for i in ids[1:]}}).json()
    assert done["status"] == "approved"

    x = c.get(f"/api/runs/{run_id}/export")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    j = c.get(f"/api/runs/{run_id}/export", params={"format": "json"}).json()
    assert j["run"]["approvals"][ids[0]] == "approve" and j["audit_trail"]


def test_api_upload_path_and_validation_errors():
    c = TestClient(app)
    files = {"register": ("register.csv", (SMOKE / "register.csv").read_bytes()),
             "gstr2b": ("gstr2b.json", (SMOKE / "gstr2b.json").read_bytes())}
    run_id = c.post("/api/runs", data={"buyer_gstin": META["buyer_gstin"]}, files=files).json()["run_id"]
    result = c.get(f"/api/runs/{run_id}").json()["result"]
    assert result["period"] == "2026-10"  # inferred from invoice dates
    check_against_expected(result)
    assert c.post("/api/runs", data={}).status_code == 422
    assert c.post("/api/runs", data={"scenario_id": "../etc"}).status_code == 404
    assert c.get("/api/runs/unknown").status_code == 404


def test_template_text_reads_as_plain_sentence_not_python_repr():
    from agents.decision import template_text
    from tools.flags import make_flag
    f = make_flag("x/1", "GSTIN_INVALID", "block", 10.0,
                  {"problems": ["checksum character should be V, found 0", "14th character must be Z"]})
    text = template_text(f)
    assert "[" not in text and "'" not in text and "; 14th character must be Z" in text
