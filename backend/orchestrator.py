"""State machine: intake -> policy -> verifier (loop-back, max 2) -> decision -> approval gate.
Every step is persisted as an event so the SSE endpoint can replay it for late subscribers."""
import traceback

from agents.decision import run_decision
from agents.intake import run_intake
from agents.policy import run_policy
from agents.verifier import intake_problems, run_checks
from llm.router import LLMRouter
from store import Store

MAX_LOOPBACKS = 2
TERMINAL_STEP = "run_complete"


def run_pipeline(run_id: str, inputs: dict, store: Store, router: LLMRouter) -> None:
    def emit(agent: str, step: str, status: str, payload: dict | None = None) -> None:
        store.add_event(run_id, agent, step, status, payload or {})

    try:
        store.update_run(run_id, status="running")
        emit("orchestrator", "run_started", "ok", {"period": inputs.get("period"), "label": inputs.get("label")})

        rounds = 0
        while True:
            rounds += 1
            emit("intake", "parse", "running", {"round": rounds})
            intake = run_intake(inputs, router, emit, force_llm=rounds > 1)
            emit("intake", "parse", "done", {
                "register_invoices": len(intake.register), "gstr2b_invoices": len(intake.gstr2b),
                "period": intake.period, "warnings": intake.parse_warnings})

            problems = intake_problems(intake)
            if not problems:
                emit("verifier", "intake_gate", "pass", {"round": rounds})
                break
            if rounds > MAX_LOOPBACKS:
                emit("verifier", "intake_gate", "fail", {"problems": problems})
                store.update_run(run_id, status="needs_input")
                emit("orchestrator", "run_complete", "needs_input", {"problems": problems})
                return
            emit("verifier", "loop_back", "retry", {"problems": problems, "round": rounds})

        emit("policy", "load_rules", "running")
        ctx = run_policy(intake)
        emit("policy", "load_rules", "done", {"rules": [
            {"id": r["id"], "verified": str(r.get("verified_by", "PENDING")).upper() != "PENDING"} for r in ctx.rules]})

        emit("verifier", "run_checks", "running")
        findings = run_checks(ctx, rounds)
        emit("verifier", "run_checks", "done", {
            "flags": len(findings.flags), "matched": findings.matched,
            "unmatched_register": findings.unmatched_register, "unmatched_gstr2b": findings.unmatched_gstr2b})
        for f in findings.flags:
            emit("verifier", "flag", f.severity, f.model_dump())

        emit("decision", "build_package", "running")
        package = run_decision(intake, findings, router, emit)
        emit("decision", "build_package", "done", {
            "eligible_itc": package.eligible_itc, "at_risk_itc": package.at_risk_itc,
            "confidence": package.confidence, "explanation_source": package.explanation_source})

        store.update_run(run_id, status="awaiting_approval", result=package.model_dump())
        emit("decision", "approval_gate", "waiting", {"flags_to_review": len(package.flags)})
        emit("orchestrator", "run_complete", "awaiting_approval", {})
    except Exception as e:  # never leave a run hanging: the SSE stream must see a terminal event
        store.update_run(run_id, status="error")
        emit("orchestrator", "run_complete", "error", {"error": str(e), "trace": traceback.format_exc()[-600:]})
