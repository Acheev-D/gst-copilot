"""Reconcile the purchase register against GSTR-2B."""
import re
from difflib import SequenceMatcher

from models import Flag, InvoiceRecord
from tools.flags import make_flag, ref_of, tax_total


def norm_invoice_no(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper()).lstrip("0")


def reconcile(register: list[InvoiceRecord], gstr2b: list[InvoiceRecord], period: str, tol: float = 1.0):
    """Returns (flags, counts). counts = matched / unmatched_register / unmatched_gstr2b."""
    flags: list[Flag] = []
    index: dict[tuple, list[InvoiceRecord]] = {}
    for g in gstr2b:
        index.setdefault((g.supplier_gstin, norm_invoice_no(g.invoice_no)), []).append(g)

    used: set[int] = set()
    seen: set[tuple] = set()
    matched = unmatched_reg = 0

    for r in register:
        ref = ref_of(r)
        key = (r.supplier_gstin, norm_invoice_no(r.invoice_no))
        if key in seen:
            flags.append(make_flag(ref, "RECON_DUPLICATE", "block", tax_total(r), {
                "message": "same supplier GSTIN and invoice number already present in the register",
                "row_ref": r.row_ref}))
            continue
        seen.add(key)

        if period and not r.invoice_date.startswith(period):
            flags.append(make_flag(ref, "RECON_WRONG_PERIOD", "warn", 0.0, {
                "invoice_date": r.invoice_date, "return_period": period}))

        cand = next((g for g in index.get(key, []) if id(g) not in used), None)
        fuzzy = False
        if cand is None:
            for g in gstr2b:
                # Fuzzy matching is conservative: same supplier, same date AND same taxable value,
                # otherwise consecutive invoice numbers (INV-0010 / INV-0011) would pair up wrongly.
                if (id(g) in used or g.supplier_gstin != r.supplier_gstin or g.invoice_date != r.invoice_date
                        or abs(g.taxable_value - r.taxable_value) > tol):
                    continue
                ratio = SequenceMatcher(None, norm_invoice_no(r.invoice_no), norm_invoice_no(g.invoice_no)).ratio()
                if ratio >= 0.85:
                    cand, fuzzy = g, True
                    break
        if cand is None:
            unmatched_reg += 1
            flags.append(make_flag(ref, "RECON_MISSING_IN_2B", "block", tax_total(r), {
                "message": "invoice in purchase register not found in GSTR-2B",
                "taxable_value": r.taxable_value, "tax": tax_total(r)}))
            continue

        used.add(id(cand))
        matched += 1
        if fuzzy:
            flags.append(make_flag(ref, "RECON_FUZZY_MATCH", "info", 0.0, {
                "register_invoice_no": r.invoice_no, "gstr2b_invoice_no": cand.invoice_no}))
        taxable_diff = round(r.taxable_value - cand.taxable_value, 2)
        tax_diff = round(tax_total(r) - tax_total(cand), 2)
        if abs(taxable_diff) > tol or abs(tax_diff) > tol:
            at_risk = max(0.0, tax_diff)
            flags.append(make_flag(ref, "RECON_VALUE_MISMATCH", "block" if at_risk > 0 else "warn", at_risk, {
                "register_taxable": r.taxable_value, "gstr2b_taxable": cand.taxable_value,
                "register_tax": tax_total(r), "gstr2b_tax": tax_total(cand),
                "taxable_diff": taxable_diff, "tax_diff": tax_diff}))

    for g in gstr2b:
        if id(g) not in used:
            flags.append(make_flag(ref_of(g), "RECON_MISSING_IN_REGISTER", "info", 0.0, {
                "message": "invoice in GSTR-2B not found in purchase register",
                "tax": tax_total(g)}))
    unmatched_2b = sum(1 for g in gstr2b if id(g) not in used)
    return flags, {"matched": matched, "unmatched_register": unmatched_reg, "unmatched_gstr2b": unmatched_2b}
