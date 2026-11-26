# ANTIGRAVITY BRIEF: GST ITC Audit Copilot (BUILD 2036, Track 01)

You are the coding agent in Google Antigravity working with one human (a solo hackathon participant, the "orchestrator").
Read this whole file before doing anything. It is the single source of truth for context, current state, rules and the task list.
Today is Thursday 26 November 2026. Submission closes Monday 30 November 2026.

---------------------------------------------------------------------
## 1. The competition (facts to respect)

- **BUILD 2036**, official hackathon of the 11th TiE Global Summit 2026, run by Hack2skill and TiE Indore. Free to enter.
- **Track:** 01 Applied AI & Agentic Intelligence (autonomous multi-agent systems, vertical copilots, reasoning engines).
- **Required deliverables:** (1) a working AI prototype that is live and testable on the web, (2) a system architecture (diagram plus component explanation), (3) an impact case (target users, measurable impact, commercial feasibility, 2036 scalability).
- **Judging weights are not published.** Evaluators open the live link on 1-2 December. Top 10 teams are announced 5 December. Finalists demo in person in Indore on 14 December.
- **Hard constraints:** budget is zero rupees (free tiers only), no model training, no hardware, no proprietary data. It must not look like a thin chat wrapper.
- **Team size:** the event page is inconsistent (the badge says Solo, other text says form a team). The human is building solo.
- **Timeline:** feature freeze Saturday 28 Nov at 10 pm. Sunday 29 Nov is deployment, the backup video and submission. Monday 30 Nov morning is buffer only.

---------------------------------------------------------------------
## 2. The product

**GSTR-2B ITC Reconciliation and Audit Copilot for Indian MSMEs.**
A user supplies a purchase register (CSV or XLSX) and a GSTR-2B JSON plus their own GSTIN. Four agents reconcile them, flag invoices where input tax credit (ITC) is at risk, and produce a claim package. A human approves or dismisses each flag before the package can be downloaded.

**Pitch:** a monthly ITC review that takes an accountant hours runs in seconds, and every flag traces to a rule and to the numbers compared.

**The central design decision (do not undo it):** the LLM never computes a number and never decides eligibility. All numbers and flags come from deterministic Python in `backend/tools/`. The LLM only (a) maps unfamiliar spreadsheet column names when deterministic mapping fails and (b) writes plain-language explanations of flags the engine already produced. The Verifier rejects any LLM explanation not tied to an engine-produced flag.

**The second decision:** there is NO hardcoded HSN-to-rate table, because rates change and a stale table gives confident wrong answers. The engine only checks structure, arithmetic, place of supply, GSTR-2B matching, and a small verified rule set (Section 17(5) style blocked credits). Stated rates are only checked for internal consistency (tax equals value times the invoice's own rate, and the rate is one of a configurable list of slabs).

---------------------------------------------------------------------
## 3. Current state: what already exists and works

Everything below was built and tested before this brief.

**Verified:**
- 41 backend tests pass with no network and no API keys (`python -m pytest -q` in `backend/`).
- The backend and the built frontend were run together in a real browser: pick a scenario, run, watch the tape, review flags, download an .xlsx. There were no console errors and no horizontal overflow at phone width. The download correctly stays locked until every flag has an approve or dismiss decision.
- That browser run used degraded mode (no LLM keys), so explanations came from built-in templates.

**NOT verified (be honest about these):**
- Nothing has been run against real Gemini or Groq. Failover is only tested with fake providers.
- Gemini and Groq model names in config are defaults that may be wrong or retired. Check them against each provider's live model list.
- Free-tier rate limits for both providers are unverified. Do not hardcode limits.
- The three Section 17(5) rules in `backend/rules/cbic_rules.yaml` are placeholders with `verified_by: PENDING`.
- The rate slab list in `backend/config.py` (`DEFAULT_SLABS`) is deliberately permissive and unverified.
- Nothing is deployed.

### Repository layout
```
gst-copilot/
  README.md  ANTIGRAVITY_BRIEF.md  .gitignore
  backend/
    main.py            FastAPI app and all endpoints
    models.py          ALL Pydantic contracts (source of truth)
    config.py          env-driven config, tolerance, slabs, model names
    store.py           SQLite: runs, ordered events, LLM cache
    orchestrator.py    state machine; persists every event
    agents/            intake.py policy.py verifier.py decision.py
    tools/             gstin.py arithmetic.py supply.py reconcile.py
                       blocked_credits.py parsers.py flags.py   (deterministic, no LLM)
    llm/               router.py (Gemini primary, Groq fallback, cache, degraded mode), prompts.py
    rules/cbic_rules.yaml
    data/scenarios/    smoke (5 invoices), clean, violations, complex (40 each)
                       each has register.csv, gstr2b.json, meta.json, expected_results.json
    scripts/           make_smoke.py, make_scenarios.py   (regenerate fixtures)
    tests/             test_tools.py test_router.py test_pipeline_api.py test_scenarios.py
  frontend/            Vite + React + TypeScript + Tailwind v4
    src/App.tsx  src/components/{UploadPane,TracePane,ReportPane}.tsx
    src/lib/{api,types,labels}.ts
```

### Data flow
upload or scenario -> **Intake** (parse, map columns; LLM only if required columns are missing) -> **Verifier intake gate** (loops back to Intake up to 2 times, then stops with status `needs_input`) -> **Policy** (loads rules) -> **Verifier** runs all deterministic checks -> **Decision** (totals computed in Python; LLM explanations vetted; template fallback) -> human approval gate -> export.

### Key contracts (in `backend/models.py`; do not change without updating tests)
`InvoiceRecord`, `IntakeResult` (includes `buyer_gstin`), `RuleContext`, `Flag` (has deterministic `flag_id = f"{invoice_ref}:{rule_id}"`), `VerifiedFindings`, `ClaimPackage`. `InvoiceRecord` also has an optional `ref` field: a unique reference where a repeated supplier and invoice number gets a `#2` suffix, so flag ids stay unique.

### API
| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | status and which providers have keys |
| `GET /api/scenarios` | list demo scenarios |
| `POST /api/runs` | form data: `scenario_id`, or `register` + `gstr2b` files + `buyer_gstin`; optional `period` |
| `GET /api/runs/{id}/events` | SSE: replays all persisted events first, then streams live ones, closes after `run_complete`; honours `Last-Event-ID` |
| `GET /api/runs/{id}` | full run state and result |
| `POST /api/runs/{id}/approve` | body `{"decisions": {flag_id: "approve"|"reject"}}` |
| `GET /api/runs/{id}/export` | .xlsx (or `?format=json`); only after every flag is decided |

### Behaviours that are intentional
- Unverified rules in `cbic_rules.yaml` produce `warn` flags. Only rules with `verified_by` set to a real name produce `block` flags.
- Fuzzy invoice-number matching requires the same supplier, same date AND same taxable value (otherwise consecutive invoice numbers pair up wrongly).
- If both LLM providers fail, the run still completes with template explanations, and the trace shows "Models unavailable".
- The 180-day unpaid-supplier ITC reversal rule is OUT of MVP scope (roadmap only).
- The demo scenarios' `expected_results.json` were built by hand from the injected cases and act as an independent cross-check of the engine.

---------------------------------------------------------------------
## 4. Rules of engagement for you (the agent)

1. **Read before you write.** Start with `README.md`, `backend/models.py`, everything in `backend/tools/`, `backend/agents/`, and `backend/tests/`.
2. **Never move a calculation into an LLM prompt.** Never add an HSN-to-rate table. Never let an LLM-produced claim change a flag, a total or an eligibility result.
3. **Do not change `backend/tools/` logic or `backend/models.py` without updating or adding tests in the same change.** Run `python -m pytest -q` after every backend change. All 41 must stay green. Run `npm run build` in `frontend/` after every frontend change.
4. **Small steps.** One task at a time. After each task, report what changed, which files, and the test result.
5. **Do not invent legal or tax content.** You must not write or "fill in" CBIC rules, section numbers, rates or citations from memory. The human verifies those against official sources. You may help find the official CBIC / GST portal pages and quote what they say, with the URL, so the human can confirm.
6. **No secrets in the repo.** Never commit keys. Keys live in environment variables only.
7. **Report honestly.** If something fails, say what failed and the exact error. Do not say "should work". Say what you actually ran.
8. **Do not add features** after Saturday 28 Nov, 10 pm. Only bug fixes.
9. **Zero cost.** Do not add any paid service.

---------------------------------------------------------------------
## 5. Your task list (in order)

### Task A: Environment setup and baseline (do now)
1. Confirm Python 3.11+ and Node 20.19+ or 22.12+.
2. In `backend/`: create a virtual environment, `pip install -r requirements.txt`, run `python -m pytest -q`. Expect 41 passed. Report the result.
3. In `frontend/`: `npm install`, then `npm run build`. Expect success.
4. `git init`, then commit the baseline so changes can be reviewed. `.gitignore` already excludes secrets, `node_modules`, `dist` and databases.
5. Run backend (`uvicorn main:app --port 8000`) and frontend (`npm run dev`). Open the app, run the "Violation-heavy month", review all flags, download the file. Report anything that differs from this brief.

### Task B: Make environment variables easy
The backend reads config only from environment variables and does NOT load `.env` files. Add `python-dotenv` loading at startup in `main.py` (load `backend/.env` if present, never override variables already set), add it to `requirements.txt`, and add a test that config still works with no `.env`. Keep `.env.example` current. This is the one allowed small improvement to config handling.

### Task C: Real LLM verification (needs the human's keys)
The human will provide `GEMINI_API_KEY` and `GROQ_API_KEY` as environment variables or in `backend/.env`.
1. Look up each provider's CURRENT free-tier model list and rate limits from official pages (state the URLs and date). Propose correct default values for `GEMINI_MODEL` and `GROQ_MODEL`. Ask the human to confirm before changing defaults.
2. Run one scenario with both keys set and confirm: the tape shows "Gemini answered" with a latency, the explanations read sensibly, and `explanation_source` is `llm`.
3. Test failover for real: run with a deliberately invalid Gemini key and confirm Groq answers and the trace shows a failover badge. Then run with both invalid and confirm degraded mode still completes.
4. Run each of the four scenarios once. Report provider, latency and any run where explanations referenced facts not in the flag evidence (report any such hallucination as a bug; the Verifier should only keep explanations tied to a real `flag_id`, but check the text does not add numbers or legal claims). If the model adds numbers not in the evidence, tighten the prompt in `backend/llm/prompts.py` and add a test.
5. Record measured numbers the human will quote in the submission: seconds per scenario run, number of checks, share of LLM output rejected, and failover behaviour.

### Task D: Rule file support (human verifies, you assist)
1. Open `backend/rules/cbic_rules.yaml`. Do NOT edit citations or mark anything verified yourself.
2. Find the official CBIC / GST portal text for Section 17(5) and report, for each existing entry, the exact official wording and the URL, so the human can confirm each rule and then set `verified_by` and `verified_on` themselves.
3. If the human supplies extra verified rules (maximum about 10 total), add them to the YAML and add a test per rule.
4. Check `DEFAULT_SLABS` in `backend/config.py` against the current GST rate notifications on the official site and report any discrepancy. Let the human decide the final list.

### Task E: Milestone 3, deployment (Friday-Saturday)
1. Backend to Render's free web service via a `render.yaml`: start command `uvicorn main:app --host 0.0.0.0 --port $PORT`, env vars for keys and `CORS_ORIGINS`, and `DB_PATH` set to a writable path. Note that free-tier disk is ephemeral and SQLite data is lost on redeploy or restart; this is acceptable because the demo scenarios are static files in the repo, but write it in `DEPLOY.md`. If Render fails, fall back to Hugging Face Spaces and document it.
2. Frontend to Vercel: root directory `frontend`, build command `npm run build`, output `dist`, environment variable `VITE_API_URL` set to the Render URL (no trailing slash). Set backend `CORS_ORIGINS` to the Vercel URL.
3. The frontend already shows a "starting the server" screen while the free backend wakes. Confirm it works against a cold backend.
4. Write `backend/scripts/e2e_remote.py` that takes a base URL, runs all four scenarios against it, approves all flags, downloads the export, and asserts results match each scenario's `expected_results.json`. Run it against the deployed URL and against a deployed instance with the Gemini key removed, and with both keys removed.
5. Add a free uptime-monitor ping to `/api/health` (document the setup) so the backend is warm during evaluation on 1-2 December.
6. Write `DEPLOY.md` with live URLs, environment variables, troubleshooting and known free-tier limits.

### Task F: Bug bash (Saturday)
Test on a phone-width browser and a slow connection. Test uploading a real-looking messy register (different column names, dates as 05/10/2026, amounts with commas, an .xlsx file) and fix parser bugs with tests. Try an empty file, a wrong file type, a GSTR-2B with no invoices, and a wrong GSTIN, and make sure each shows a clear message in the UI and not a crash. Fix only bugs. After the freeze, do not add features.

### Task G: Submission materials (Sunday; draft only, the human finalises)
1. `docs/ARCHITECTURE.md`: system diagram (Mermaid is fine), a table of agents with input and output models, the tools each may call, the failover and degraded-mode design, the trust and audit design (rule ids, source rows, human approval), and honest limits (one return type, no live GSTN integration, synthetic data, rules reviewed by a human on a stated date).
2. `docs/IMPACT_CASE.md` as a structured TEMPLATE. Include sections for problem sizing, pain, unit economics, commercial path and 2036 scale path. Every statistic must be marked `[TO SOURCE]` with a note on where to find it (official GST or MSME data). Do not invent market statistics. Fill in only figures measured from this project's own runs.
3. `docs/DEMO_SCRIPT.md`: a 2-minute script for the backup video (what to click, what to say, in order) using the Violation-heavy scenario, and showing the failover badge and the verifier override stamp.

---------------------------------------------------------------------
## 6. What only the human can do (remind them; do not try to do these)

- Register on Hack2skill and lock Track 01 before Monday 30 Nov, and check whether solo entry is allowed.
- Create the Gemini and Groq keys, and the GitHub, Render and Vercel accounts.
- Verify the CBIC rules and the rate slabs against official sources, and sign them off.
- Source the impact-case statistics from official sources.
- Record the 2-minute backup video and submit on the Hack2skill platform.
- Test the live URL from their phone on Monday morning.

---------------------------------------------------------------------
## 7. Reporting format

After each task, reply with:
1. **What I did** (files changed).
2. **What I ran and the result** (commands, test counts, any errors verbatim).
3. **What I could not verify and why.**
4. **What the human must do next.**

Start with Task A now. Do not begin Task C until the human confirms their keys are set.
