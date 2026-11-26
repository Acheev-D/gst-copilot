"""Decision agent: builds the ClaimPackage. Totals are computed here in Python; the LLM only
writes plain-language explanations, and degraded mode falls back to templates."""
from typing import Callable

from agents.verifier import vet_explanations
from llm.prompts import explanation_prompt
from llm.router import LLMRouter
from models import ClaimPackage, ExplanationSet, Flag, IntakeResult, VerifiedFindings
from tools.flags import tax_total

TEMPLATES = {
    "GSTIN_INVALID": "Supplier GSTIN fails validation: {problems}.",
    "RECON_MISSING_IN_2B": "This invoice is in your purchase register but not in GSTR-2B, so the credit is not yet available.",
    "RECON_VALUE_MISMATCH": "Tax per your register ({register_tax}) differs from GSTR-2B ({gstr2b_tax}).",
    "RECON_DUPLICATE": "This invoice number from the same supplier already appears in the register.",
    "RECON_WRONG_PERIOD": "Invoice date {invoice_date} is outside return period {return_period}.",
    "RECON_MISSING_IN_REGISTER": "This GSTR-2B invoice is not in your purchase register.",
    "RECON_FUZZY_MATCH": "Matched on a similar invoice number ({register_invoice_no} vs {gstr2b_invoice_no}); please confirm.",
    "ARITH_TAX_MISMATCH": "Tax on the invoice ({tax_on_invoice}) does not equal taxable value x stated rate ({expected_tax}).",
    "ARITH_CGST_SGST_UNEQUAL": "CGST ({cgst}) and SGST ({sgst}) should be equal on an intra-state invoice.",
    "RATE_NOT_IN_SLABS": "Stated rate {stated_rate}% is not in the configured list of slabs.",
    "RATE_HSN_INCONSISTENT": "Same supplier and HSN {hsn_code} appear with different rates across invoices.",
    "SUPPLY_IGST_ON_INTRASTATE": "IGST was charged although supplier and buyer are in the same state.",
    "SUPPLY_CGST_SGST_ON_INTERSTATE": "CGST/SGST was charged although supplier and buyer are in different states.",
    "BUYER_GSTIN_INVALID": "The GSTIN you entered for your business fails validation: {problems}.",
}


class _Safe(dict):
    def __missing__(self, key):
        return "?"


def template_text(flag: Flag) -> str:
    base = TEMPLATES.get(flag.rule_id)
    if base is None and flag.rule_id.startswith("S17_5"):
        status = "verified" if flag.evidence.get("rule_verified") else "UNVERIFIED rule"
        return f"Description matches a Section 17(5) blocked-credit category ({status}); check eligibility."
    # Lists (e.g. GSTIN problems) read as sentences, not as Python reprs.
    evidence = {k: "; ".join(map(str, v)) if isinstance(v, list) else v for k, v in flag.evidence.items()}
    return (base or flag.rule_id).format_map(_Safe(evidence))


def run_decision(intake: IntakeResult, findings: VerifiedFindings, router: LLMRouter, emit: Callable) -> ClaimPackage:
    total = round(sum(tax_total(i) for i in intake.register), 2)
    risk_by_invoice: dict[str, float] = {}
    for f in findings.flags:
        if f.severity == "block":
            risk_by_invoice[f.invoice_ref] = max(risk_by_invoice.get(f.invoice_ref, 0.0), f.itc_at_risk)
    at_risk = round(min(sum(risk_by_invoice.values()), total), 2)

    explanations = {f.flag_id: template_text(f) for f in findings.flags}
    source, rejected = "template", list(findings.rejected_llm_claims)
    llm_degraded = False
    if findings.flags:
        compact = [{"flag_id": f.flag_id, "rule_id": f.rule_id, "evidence": f.evidence} for f in findings.flags]
        res = router.complete_json("decision", explanation_prompt(compact), ExplanationSet, prefer="gemini")
        emit("decision", "llm_call", "done", res.event_payload("decision"))
        if res.data:
            kept, dropped = vet_explanations(findings, res.data.explanations)
            if dropped:
                emit("verifier", "rejected_llm_claims", "warn", {"rejected": dropped})
            explanations.update(kept)  # template stays for any flag the model skipped
            rejected += dropped
            source = "llm" if kept else "template"
        else:
            llm_degraded = True

    confidence = round(max(0.0, 1.0 - 0.1 * (findings.rounds - 1) - (0.1 if llm_degraded else 0.0)
                           - 0.05 * min(len(intake.parse_warnings), 4)), 2)
    return ClaimPackage(
        period=intake.period, total_register_itc=total, eligible_itc=round(total - at_risk, 2), at_risk_itc=at_risk,
        flags=findings.flags, explanations=explanations, explanation_source=source,
        matched=findings.matched, unmatched_register=findings.unmatched_register,
        unmatched_gstr2b=findings.unmatched_gstr2b, rejected_llm_claims=rejected,
        confidence=confidence, requires_approval=True)
