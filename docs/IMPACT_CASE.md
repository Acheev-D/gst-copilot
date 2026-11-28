# Impact Case: GST ITC Audit Copilot

## 1. Target Users & Problem Sizing

Indian MSMEs and the Chartered Accountants / GST practitioners who manage their monthly compliance face high-friction, error-prone Input Tax Credit (ITC) reconciliation every month before GSTR-3B filing.

- **Taxpayer Base:** **1.65 crore** active GST taxpayers in India as of May 2026, generating **₹22.27 lakh crore** in gross GST collections in FY 2025-26 (*PIB PRID 2279318, 30 Jun 2026*).
- **MSME Footprint:** Over **10 crore** MSME registrations on Udyam + UAP as of 30 Oct 2026 (*PIB PRID 2341216, 25 Nov 2026*), contributing **~30% of India's GDP** and **45%+ of exports** (*PIB NoteId 154772*).
- **Compliance Pain:** Practitioners spend an average of **~2.5 hours per client per month** on manual GSTR-2B compliance and reconciliation (*Tally Solutions, 3 Nov 2026; Business Standard, 1 Jul 2026*).
- **Regulatory Stakes:** Under **Rule 88D (Form DRC-01C)**, excess ITC claimed in GSTR-3B over GSTR-2B triggers automated system-generated intimation notices, and under **IMS (Invoice Management System, Notification No. 16/2025-CT)**, unreviewed invoices risk deemed acceptance—making pre-filing audit accuracy critical.
- **GST 2.0 Transition:** Following GST 2.0 rate rationalization effective 22 Sep 2025 (*PIB NoteId 155151 & PRID 2279318*), India consolidated into **0%, 5%, 18%, and 40%** slabs, requiring rapid checks against legacy 12%/28% billing errors.

---

## 2. Measured Prototype Performance

All figures below were measured directly on this prototype (local + deployed Render free tier + Vercel):

| Metric | Measured Value | Source / Condition |
| --- | --- | --- |
| **Audit runtime (40-invoice month, live Gemini)** | **4.87s – 16.73s** (`clean`: 4.87s local / 7.04s remote; `complex`: 14.89s local / 16.73s remote) | Measured end-to-end via `e2e_remote.py` & local runs |
| **Audit runtime (Groq failover)** | **2.08s** (`1,913 ms` LLM latency on `smoke`) | Measured with invalid Gemini key → Groq `openai/gpt-oss-20b` |
| **Audit runtime (Degraded template mode)** | **0.68s** (`smoke`) | Measured with both keys invalid / `quota_guard` |
| **Deterministic checks executed** | **14 check types** (GSTIN checksum, 9 verified Section 17(5) rules, arithmetic, GST 2.0 slabs, HSN consistency, place of supply, GSTR-2B exact/fuzzy/period/duplicate matching) | `backend/tools/` + `backend/rules/cbic_rules.yaml` |
| **Hallucinated / rejected LLM claims** | **0%** (0 rejected across all 4 scenarios) | Verifier `vet_explanations()` cross-check |
| **Automated test coverage** | **60+ unit, API, scenario & security tests** | `pytest -q` |

- **Time Savings:** Compresses the ~2.5 hours/client/month manual GSTR-2B review (*Tally Solutions / Business Standard*) into **<20 seconds** of automated deterministic verification plus human review of only the flagged exceptions. *(Exact human-in-the-loop review minutes on real client ledgers: `[TO SOURCE]` via practitioner pilot).*

---

## 3. Commercial Feasibility & Unit Economics

- **Zero-Cost Prototype Architecture:** Built on free-tier inference (Gemini Flash + Groq), SQLite caching (0 external LLM calls on repeat runs), Render free web service, and Vercel hobby hosting—**₹0 infrastructure cost** for the MVP.
- **Go-to-Market Path:**
  1. **B2B2B (CA & Tax Practitioner Firms):** A mid-sized CA practice managing 50–200 MSME clients saves ~125–500 hours/month at peak filing week (11th–20th of every month).
  2. **Freemium SaaS Tiering:** Free tier for micro-MSMEs (<50 invoices/month, template mode / cached checks); paid practitioner tier (`[TO SOURCE]` ₹/client/month pricing benchmarked against existing GST SaaS) for multi-GSTIN batching, Tally/Zoho Books connectors, and audit-ready `.xlsx` workpapers.

---

## 4. 2036 Scalability Path

1. **Direct GSTN / GSP & ERP Connectors:** Replace manual CSV/JSON uploads with automated GSTR-2B / IMS API pulls and direct Tally / Zoho / Busy sync.
2. **Expanded Statutory Coverage:** Add 180-day unpaid-supplier ITC reversal (Rule 37), Reverse Charge Mechanism (RCM) verification, and Rule 42/43 proportionate reversal for exempt supplies.
3. **Immutable Practitioner Audit Logs:** Upgrade SQLite to managed Postgres with role-based sign-off logs suitable for GST departmental audits and DRC-01C responses.
4. **Vernacular MSME Explanations:** Leverage multilingual LLMs (preserving deterministic Python calculations) so MSME owners can review flagged credit risks in Hindi, Gujarati, Marathi, Tamil, and other regional languages.
