# System Architecture: GST ITC Audit Copilot

## 1. Design Philosophy (Anti-Wrapper Architecture)

The GST ITC Audit Copilot is a **deterministic-first, four-agent audit pipeline** built for Indian MSMEs and tax practitioners. Unlike thin LLM chat wrappers, **the LLM never computes a rupee figure, never validates a GSTIN checksum, and never decides ITC eligibility**:

- **All numbers, matching, and flags** are produced by deterministic Python modules in `backend/tools/`.
- **The LLM is strictly bounded** to two non-numeric tasks:
  1. Mapping unfamiliar spreadsheet column headers when deterministic alias matching fails (`Intake`).
  2. Writing 1–2 sentence plain-English explanations of flags already raised by the deterministic engine (`Decision`).
- **The Verifier** acts as a hard gate: it drops any LLM explanation whose `flag_id` does not exist in the engine's `VerifiedFindings`.
- **No hardcoded HSN-to-rate table**: tax rates change frequently; instead, the engine checks internal arithmetic (`tax == taxable_value × stated_rate`), GST 2.0 statutory slab membership (`[0.0, 5.0, 18.0, 40.0]`), and cross-invoice HSN consistency for the same supplier.

---

## 2. Pipeline Flow

```mermaid
flowchart TD
    U["User / Demo Scenario (CSV, XLSX, GSTR-2B JSON)"] --> API["FastAPI POST /api/runs (Rate Limit + Upload Validation)"]
    API --> I["1. Intake Agent (tools/parsers.py)"]
    I -->|"Missing required columns"| LLM_M["LLM Column Mapping (Groq / Gemini)"]
    LLM_M --> I
    I -->|"IntakeResult"| VG{"2. Verifier Intake Gate"}
    VG -->|"Loop back (max 2x)"| I
    VG -->|"Unreadable after 2 loops"| NI["Status: needs_input"]
    VG -->|"Valid"| P["3. Policy Agent (rules/cbic_rules.yaml)"]
    P -->|"RuleContext"| V["4. Verifier Agent (tools/gstin, arithmetic, supply, reconcile, blocked_credits)"]
    V -->|"VerifiedFindings"| D["5. Decision Agent (Python Totals + Explanation Vetting)"]
    D -->|"Cached?"| C["SQLite LLM Cache"]
    D -->|"Uncached & Under Quota"| LLM_E["Gemini Primary -> Groq Failover"]
    D -->|"Cap / Providers Unavailable"| TMPL["Deterministic Template Mode"]
    C --> D
    LLM_E --> D
    TMPL --> D
    D -->|"ClaimPackage"| GATE{"6. Human Approval Gate"}
    GATE -->|"All flags decided"| EXP["7. Hardened .xlsx / JSON Export"]
```

---

## 3. Agents, Contracts & Tools

All inter-agent contracts are typed Pydantic v2 models in `backend/models.py`:

| Agent | Module | Input Contract | Output Contract | Tools / Sources Permitted |
| --- | --- | --- | --- | --- |
| **Intake** | `backend/agents/intake.py` | Raw upload bytes + `buyer_gstin` + optional `period` | `IntakeResult` | `tools/parsers.py` (`parse_register`, `parse_gstr2b`, `infer_period`); `LLMRouter` (`ColumnMapping`, only if required headers are missing) |
| **Policy** | `backend/agents/policy.py` | `IntakeResult` | `RuleContext` | `tools/blocked_credits.py` (`load_rules` from `rules/cbic_rules.yaml`), `config.statutory_slabs()` |
| **Verifier** | `backend/agents/verifier.py` | `IntakeResult` + `RuleContext` | `VerifiedFindings` | `tools/gstin.py`, `tools/arithmetic.py`, `tools/supply.py`, `tools/reconcile.py`, `tools/blocked_credits.py`; `vet_explanations()` drops hallucinated `flag_id`s |
| **Decision** | `backend/agents/decision.py` | `IntakeResult` + `VerifiedFindings` | `ClaimPackage` | `tools/flags.py` (`tax_total`), Python risk aggregation, `LLMRouter` (`ExplanationSet`), deterministic `TEMPLATES` fallback |

---

## 4. LLM Routing, Failover, Quota Guard & Degraded Mode

Handled by `backend/llm/router.py` and `backend/store.py`:

1. **SQLite Cache First:** Requests are hashed by `(agent | prompt | JSON schema)` in SQLite (`cache` table). Repeated runs of the 4 demo scenarios hit the cache and consume **0 external API calls**.
2. **Daily Quota Guard:** `MAX_DAILY_LLM_CALLS` (default `250`, tracked in SQLite `llm_quota` table) caps uncached external calls. If reached, the router automatically returns `degraded=True, fallback_reason="quota_guard"` so evaluators still receive a complete deterministic audit using templates.
3. **Primary → Fallback Failover:**
   - `Decision` prefers **Gemini** (`gemini-2.5-flash`), then fails over to **Groq** (`openai/gpt-oss-20b`).
   - Retriable HTTP errors (`408, 429, 500, 502, 503, 504`) are retried once before failing over.
   - Non-retriable errors (e.g. `400/401` invalid key) fail over immediately.
4. **Degraded Mode:** If both providers fail or are unconfigured, `Decision` populates every flag with deterministic `TEMPLATES` text (`explanation_source: "template"`) and reduces confidence by `0.10`.

---

## 5. Trust, Auditability & Security Hardening

- **Deterministic Flag IDs:** Every flag has `flag_id = f"{invoice_ref}:{rule_id}"` (repeated supplier+invoice pairs get `#2`, `#3` suffixes via `assign_refs()`).
- **Human-Verified Legal Rules:** `backend/rules/cbic_rules.yaml` contains 9 Section 17(5) CGST Act rules verified against the official CBIC Act text (`verified_by: "ACHEEV"`, `verified_on: "2026-11-27"`). Unverified rules (`PENDING`) emit `warn` instead of `block`.
- **Mandatory Human Approval Gate:** `GET /api/runs/{id}/export` returns `HTTP 409` until every flag has an `approve` or `reject` decision via `POST /api/runs/{id}/approve`.
- **Security & Abuse Protection:**
  - Per-IP sliding-window rate limiter on `POST /api/runs` (`RATE_LIMIT_PER_MIN=6`, `RATE_LIMIT_PER_HOUR=30`, respecting `X-Forwarded-For`).
  - Upload caps (`MAX_UPLOAD_BYTES=2MB`, `MAX_INVOICE_ROWS=500`), extension checks, upfront GSTIN/period validation.
  - Control-character stripping and 160-char truncation (`sanitize_text`) on untrusted invoice text before LLM prompts.
  - Excel/CSV formula-injection escaping (`'=` / `'+'` / `'-'` / `'@'`) on all `.xlsx` export cells.
  - Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) and generic `500` error responses.

---

## 6. Honest Scope Limits

- **Synthetic Demo Data:** Scenarios are synthetic fixtures; not connected to live GSTN / GSP APIs.
- **Return Scope:** Covers purchase register vs. GSTR-2B B2B reconciliation and Section 17(5) keyword screening; does not cover GSTR-1/3B filing, RCM, ISD, or the 180-day unpaid-supplier ITC reversal rule (roadmap).
- **Keyword Screening:** Section 17(5) rules match invoice descriptions via keywords and still require practitioner judgment (enforced by the human approval gate).
- **Ephemeral Free-Tier Storage:** On Render's free tier, SQLite at `/tmp/gst_copilot.db` resets on redeploy or spin-down restart.
