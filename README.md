# GST ITC Reconciliation & Audit Copilot (Milestones 1-2: backend + UI)

Four agents (Intake, Policy, Verifier, Decision) reconcile a purchase register against GSTR-2B.
All numbers come from deterministic code in `backend/tools/`; the LLM only maps odd column names and
writes plain-language explanations, and the Verifier drops any explanation not tied to an engine-produced flag.
If both LLM providers fail, the run still completes with template explanations (degraded mode).

Prototype on synthetic data. Not a filing, not tax advice.

## Run locally

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env        # optional: add GEMINI_API_KEY / GROQ_API_KEY
export $(grep -v '^#' .env | xargs) 2>/dev/null
uvicorn main:app --reload
pytest                      # 41 tests, no network or keys needed
```

## Run the UI

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to localhost:8000
npm run build      # production build in dist/; set VITE_API_URL to the backend origin first
```

Pick a sample month, press Run audit, watch the tape, review each flag, then download the claim package.
On a cold free-tier host the UI shows a "starting the server" screen and waits up to about a minute.

## Demo scenarios

`clean`, `violations`, `complex` (40 invoices each) and `smoke` (5). Regenerate with
`python scripts/make_scenarios.py` and `python scripts/make_smoke.py`. Their `expected_results.json` files are
constructed by hand from the injected cases, and `tests/test_scenarios.py` checks the engine against them.

## Try the smoke scenario

```bash
RUN=$(curl -s -F scenario_id=smoke localhost:8000/api/runs | python3 -c "import sys,json;print(json.load(sys.stdin)['run_id'])")
curl -N localhost:8000/api/runs/$RUN/events        # replays persisted events, then closes on run_complete
curl -s localhost:8000/api/runs/$RUN | python3 -m json.tool
curl -s -X POST localhost:8000/api/runs/$RUN/approve -H 'content-type: application/json' \
  -d '{"decisions": {"<flag_id>": "approve"}}'     # flag_ids are in the run result
curl -o claim.xlsx localhost:8000/api/runs/$RUN/export   # unlocks once every flag has a decision
```

Upload your own files: `curl -F register=@register.csv -F gstr2b=@gstr2b.json -F buyer_gstin=<GSTIN> localhost:8000/api/runs`

## Before the demo (human checklist)

1. Fill `backend/rules/cbic_rules.yaml`: verify each rule against official CBIC text, then set `verified_by` and `verified_on`.
   Unverified rules only produce warnings; verified rules produce blocking flags.
2. Confirm `STATUTORY_SLABS` (config.py default is a permissive list) against current GST rate notifications.
3. Confirm `GEMINI_MODEL` / `GROQ_MODEL` against each provider's live model list.

## Layout

`backend/models.py` contracts · `tools/` deterministic checks · `agents/` four agents · `llm/router.py` Gemini->Groq failover + cache
· `orchestrator.py` state machine + persisted events · `main.py` API · `scripts/make_smoke.py` regenerates the fixture.
