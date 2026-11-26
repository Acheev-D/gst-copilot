"""Shared helpers for building Flags. Flags are created only by deterministic tools."""
from models import Flag, InvoiceRecord


def ref_of(inv: InvoiceRecord) -> str:
    return inv.ref or f"{inv.supplier_gstin}/{inv.invoice_no}"


def tax_total(inv: InvoiceRecord) -> float:
    return round(inv.cgst + inv.sgst + inv.igst, 2)


def make_flag(invoice_ref: str, rule_id: str, severity: str, itc_at_risk: float, evidence: dict) -> Flag:
    return Flag(
        flag_id=f"{invoice_ref}:{rule_id}",
        invoice_ref=invoice_ref,
        rule_id=rule_id,
        severity=severity,
        itc_at_risk=round(float(itc_at_risk), 2),
        evidence=evidence,
    )
