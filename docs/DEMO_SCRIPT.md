# 2-Minute Demo Script: GST ITC Audit Copilot

**Target Duration:** ~2:00  
**Scenario:** `Violation-heavy month` (40 purchase register invoices vs. 38 GSTR-2B invoices)  
**Live URL:** `https://gst-copilot-pearl.vercel.app`

---

## 0:00 – 0:20 | The Problem & Anti-Wrapper Hook
- **Screen:** Show the landing screen (`Choose a month to audit`).
- **Say:**
  > "Every month, over 1.65 crore Indian GST taxpayers and their CAs spend around 2.5 hours per client manually reconciling purchase registers against GSTR-2B—because claiming wrong Input Tax Credit triggers automated Rule 88D notices.
  > Most AI tools are thin chat wrappers that hallucinate tax numbers. Our **GST ITC Audit Copilot** never lets an LLM compute a single rupee or decide eligibility. Four agents coordinate the workflow, while 100% of math and rule checks run in deterministic Python."

## 0:20 – 0:50 | Run the "Violation-heavy month" & Watch the Live Audit Tape
- **Click:** Select **Violation-heavy month** → Click **Run audit**.
- **Screen:** Watch the live SSE **Audit tape** stream across the 4 agents:
  1. `Intake` (40 register invoices, 38 in GSTR-2B, period `2026-10`)
  2. `Policy` (`9 rules loaded, 9 verified by a human`)
  3. `Verifier` (`16 flags raised; 38 invoices matched`)
  4. `Decision` (`Totalling ITC and drafting explanations`)
- **Say:**
  > "Watch the live agent trace. Intake parses the register, Policy loads 9 human-verified Section 17(5) CBIC rules and GST 2.0 rate slabs, and Verifier runs deterministic GSTIN checksums, arithmetic, place-of-supply, and GSTR-2B matching. Notice that Decision uses Gemini Flash with automatic failover to Groq—and if both providers or our daily quota cap are hit, it seamlessly drops to deterministic templates so the audit never fails."

## 0:50 – 1:25 | Inspect Flagged Risks & Deterministic Traceability
- **Screen:** The **Report** pane opens automatically. Point to the top summary strip (`Eligible ITC`, `ITC at risk`, `Invoices matched 38 of 40`) and the **16 flags** grouped by severity (`Blocks credit` vs. `Review`).
- **Click:** Expand 2 flags—one `GSTIN_INVALID` or `RECON_MISSING_IN_2B` (`Blocks credit`), and one `S17_5_A_VEHICLES` / `S17_5_B_FOOD` (Section 17(5) verified rule) or `RATE_NOT_IN_SLABS` (7% vs. GST 2.0 `0/5/18/40%` slabs).
- **Say:**
  > "Every single flag traces directly to a rule ID, exact invoice reference, and the numbers compared—invalid GSTIN checksums, invoices missing in GSTR-2B, arithmetic mismatches, a non-GST-2.0 7% rate, and Section 17(5) blocked credits like passenger vehicles and canteen food. The LLM only writes plain-English summaries of the evidence, and the Verifier drops any claim not backed by an engine flag."

## 1:25 – 1:55 | Human Approval Gate & Hardened `.xlsx` Export
- **Screen:** Scroll to the bottom footer showing `0 of 16 flags reviewed` and the locked `Download claim package` button.
- **Click:** Approve/dismiss each flag until the footer reads `16 of 16 flags reviewed` and the green **Download claim package** link unlocks → Click **Download claim package**.
- **Say:**
  > "Crucially, the claim package stays locked until a human practitioner reviews and approves or dismisses every flag. Once all 16 are decided, the `.xlsx` workpaper unlocks—complete with Summary, Flags, Human Decisions, and the full Agent Audit Trail, hardened against Excel formula injection."

## 1:55 – 2:00 | Close
- **Screen:** Show the downloaded `.xlsx` file.
- **Say:**
  > "Hours of manual GSTR-2B audit reduced to seconds—deterministic, auditable, and human-approved."
