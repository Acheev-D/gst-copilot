"""Tax arithmetic and rate-sanity checks. No tax-rate table is hardcoded: the rate on the
invoice is only checked for internal consistency and against a configurable list of slabs."""
from collections import Counter, defaultdict

from models import Flag, InvoiceRecord
from tools.flags import make_flag, ref_of, tax_total


def check_invoice_math(inv: InvoiceRecord, tol: float = 1.0) -> list[Flag]:
    flags: list[Flag] = []
    ref, tax = ref_of(inv), tax_total(inv)
    if inv.stated_rate is not None:
        expected = round(inv.taxable_value * inv.stated_rate / 100, 2)
        if abs(expected - tax) > tol:
            flags.append(make_flag(ref, "ARITH_TAX_MISMATCH", "warn", abs(tax - expected), {
                "taxable_value": inv.taxable_value, "stated_rate": inv.stated_rate,
                "expected_tax": expected, "tax_on_invoice": tax,
            }))
    if inv.cgst or inv.sgst:
        if abs(inv.cgst - inv.sgst) > tol:
            flags.append(make_flag(ref, "ARITH_CGST_SGST_UNEQUAL", "warn", abs(inv.cgst - inv.sgst), {
                "cgst": inv.cgst, "sgst": inv.sgst,
            }))
    return flags


def check_rate_slab(inv: InvoiceRecord, slabs: list[float]) -> list[Flag]:
    if inv.stated_rate is None:
        return []
    if any(abs(inv.stated_rate - s) < 1e-9 for s in slabs):
        return []
    return [make_flag(ref_of(inv), "RATE_NOT_IN_SLABS", "warn", 0.0, {
        "stated_rate": inv.stated_rate, "configured_slabs": slabs,
    })]


def hsn_rate_consistency(invoices: list[InvoiceRecord]) -> list[Flag]:
    """Info note when the same supplier + HSN appears with different stated rates.
    This is a data comparison, not a claim about what the rate should be."""
    groups: dict[tuple, list[InvoiceRecord]] = defaultdict(list)
    for inv in invoices:
        if inv.hsn_code and inv.stated_rate is not None:
            groups[(inv.supplier_gstin, inv.hsn_code)].append(inv)
    flags: list[Flag] = []
    for (gstin, hsn), invs in groups.items():
        rates = Counter(i.stated_rate for i in invs)
        if len(rates) < 2:
            continue
        common = rates.most_common(1)[0][0]
        for inv in invs:
            if inv.stated_rate != common:
                flags.append(make_flag(ref_of(inv), "RATE_HSN_INCONSISTENT", "info", 0.0, {
                    "hsn_code": hsn, "this_invoice_rate": inv.stated_rate,
                    "most_common_rate_for_supplier_hsn": common,
                    "rates_seen": {str(k): v for k, v in rates.items()},
                }))
    return flags
