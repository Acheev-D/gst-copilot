"""All Pydantic contracts passed between agents. Agents never pass free text."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class InvoiceRecord(BaseModel):
    source: Literal["register", "gstr2b"]
    supplier_gstin: str
    invoice_no: str
    invoice_date: str  # ISO date YYYY-MM-DD
    taxable_value: float
    cgst: float = 0
    sgst: float = 0
    igst: float = 0
    stated_rate: Optional[float] = None
    hsn_code: Optional[str] = None  # only used for the cross-invoice rate-consistency note
    description: Optional[str] = None
    row_ref: str  # file + row, for the audit trail
    ref: Optional[str] = None  # unique invoice reference, set by assign_refs()


class IntakeResult(BaseModel):  # Intake -> Policy
    period: str  # e.g. "2026-10"
    buyer_gstin: str  # the filer; its state code drives intra vs inter-state
    register: list[InvoiceRecord]
    gstr2b: list[InvoiceRecord]
    parse_warnings: list[str] = Field(default_factory=list)


class RuleContext(BaseModel):  # Policy -> Verifier
    intake: IntakeResult
    rules: list[dict]


class Flag(BaseModel):  # produced ONLY by deterministic tools
    flag_id: str  # f"{invoice_ref}:{rule_id}"
    invoice_ref: str
    rule_id: str
    severity: Literal["info", "warn", "block"]
    itc_at_risk: float
    evidence: dict


class VerifiedFindings(BaseModel):  # Verifier -> Decision
    flags: list[Flag]
    matched: int
    unmatched_register: int
    unmatched_gstr2b: int
    rejected_llm_claims: list[str] = Field(default_factory=list)
    rounds: int = 1


class ClaimPackage(BaseModel):  # Decision -> human gate
    period: str
    total_register_itc: float
    eligible_itc: float
    at_risk_itc: float
    flags: list[Flag]
    explanations: dict[str, str]  # keyed by flag_id
    explanation_source: Literal["llm", "template"] = "template"
    matched: int = 0
    unmatched_register: int = 0
    unmatched_gstr2b: int = 0
    rejected_llm_claims: list[str] = Field(default_factory=list)
    confidence: float
    requires_approval: bool = True


# --- LLM response schemas -------------------------------------------------
class ColumnMapping(BaseModel):
    mapping: dict[str, str]  # canonical field -> source column header


class ExplanationSet(BaseModel):
    explanations: dict[str, str]  # flag_id -> plain-language explanation
