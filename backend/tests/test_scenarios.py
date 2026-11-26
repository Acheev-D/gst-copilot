"""Cross-check the engine against hand-constructed expected results for every demo scenario."""
import json

import pytest

import config
from llm.router import LLMRouter, Provider
from orchestrator import run_pipeline
from store import Store

IDS = sorted(d.name for d in config.SCENARIOS_DIR.iterdir() if (d / "expected_results.json").exists())


def test_all_demo_scenarios_present():
    assert {"smoke", "clean", "violations", "complex"} <= set(IDS)


@pytest.mark.parametrize("sid", IDS)
def test_engine_matches_expected(sid):
    d = config.SCENARIOS_DIR / sid
    meta = json.loads((d / "meta.json").read_text())
    exp = json.loads((d / "expected_results.json").read_text())
    store = Store()
    run_id = store.create_run({})
    dead = {"gemini": Provider(lambda: False, None), "groq": Provider(lambda: False, None)}
    run_pipeline(run_id, {
        "register_bytes": (d / "register.csv").read_bytes(), "register_name": "register.csv",
        "gstr2b_bytes": (d / "gstr2b.json").read_bytes(), "buyer_gstin": meta["buyer_gstin"],
        "period": meta["period"]}, store, LLMRouter(store, dead))
    res = store.get_run(run_id)["result"]
    got = {f["flag_id"]: f["severity"] for f in res["flags"]}
    assert got == exp["flags"], {"missing": set(exp["flags"]) - set(got), "unexpected": set(got) - set(exp["flags"])}
    for k in ("matched", "unmatched_register", "unmatched_gstr2b"):
        assert res[k] == exp[k], k
    for k in ("total_register_itc", "at_risk_itc", "eligible_itc"):
        assert res[k] == pytest.approx(exp[k], abs=0.01), k


@pytest.mark.parametrize("sid", ["clean", "violations", "complex"])
def test_demo_scenarios_have_forty_register_invoices(sid):
    meta = json.loads((config.SCENARIOS_DIR / sid / "meta.json").read_text())
    assert meta["register_invoices"] == 40
