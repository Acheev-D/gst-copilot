"""End-to-end verification script against a local or deployed GST Copilot backend.

Usage:
  python scripts/e2e_remote.py http://127.0.0.1:8000
  python scripts/e2e_remote.py https://gst-copilot-api.onrender.com
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx

SCENARIOS_DIR = Path(__file__).resolve().parent.parent / "data" / "scenarios"
DEFAULT_SCENARIOS = ["smoke", "clean", "violations", "complex"]


def verify_scenario(client: httpx.Client, base: str, sid: str, timeout_s: float = 90.0) -> dict:
    expected = json.loads((SCENARIOS_DIR / sid / "expected_results.json").read_text(encoding="utf-8"))

    r = client.post(f"{base}/api/runs", data={"scenario_id": sid}, timeout=30.0)
    r.raise_for_status()
    run_id = r.json()["run_id"]

    deadline = time.time() + timeout_s
    run = None
    while time.time() < deadline:
        res = client.get(f"{base}/api/runs/{run_id}", timeout=20.0)
        res.raise_for_status()
        run = res.json()
        if run["status"] in ("awaiting_approval", "done", "error", "needs_input"):
            break
        time.sleep(0.75)

    assert run is not None, f"{sid}: no response"
    assert run["status"] == "awaiting_approval", f"{sid}: unexpected status {run['status']} ({run.get('error')})"

    result = run["result"]
    actual_flags = {f["flag_id"]: f["severity"] for f in result["flags"]}
    assert actual_flags == expected["flags"], f"{sid}: flag mismatch\n  actual={actual_flags}\n  expected={expected['flags']}"

    for key in ("matched", "unmatched_register", "unmatched_gstr2b", "total_register_itc", "at_risk_itc", "eligible_itc"):
        assert result[key] == expected[key], f"{sid}: {key} mismatch ({result[key]} != {expected[key]})"

    # Approve all flags
    decisions = {f["flag_id"]: "approve" for f in result["flags"]}
    app_res = client.post(f"{base}/api/runs/{run_id}/approve", json={"decisions": decisions}, timeout=20.0)
    app_res.raise_for_status()

    # Download XLSX export
    xlsx_res = client.get(f"{base}/api/runs/{run_id}/export", timeout=30.0)
    xlsx_res.raise_for_status()
    assert xlsx_res.content[:2] == b"PK", f"{sid}: export is not a valid XLSX archive"
    assert len(xlsx_res.content) > 1000, f"{sid}: export unexpectedly small ({len(xlsx_res.content)} bytes)"

    return {
        "scenario": sid,
        "run_id": run_id,
        "flags": len(actual_flags),
        "explanation_source": result.get("explanation_source"),
        "xlsx_bytes": len(xlsx_res.content),
    }


def main():
    parser = argparse.ArgumentParser(description="E2E verification against a GST Copilot backend URL.")
    parser.add_argument("base_url", help="Base URL of the backend (no trailing slash), e.g. http://127.0.0.1:8000")
    parser.add_argument("--scenarios", nargs="+", default=DEFAULT_SCENARIOS)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    with httpx.Client() as client:
        health = client.get(f"{base}/api/health", timeout=65.0)
        health.raise_for_status()
        print("Health:", health.json())

        for sid in args.scenarios:
            t0 = time.time()
            summary = verify_scenario(client, base, sid)
            summary["elapsed_s"] = round(time.time() - t0, 2)
            print("PASS:", summary)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
