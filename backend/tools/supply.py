"""Intra- vs inter-state check from supplier and buyer GSTIN state codes."""
from models import Flag, InvoiceRecord
from tools.flags import make_flag, ref_of
from tools.gstin import state_code


def check_place_of_supply(inv: InvoiceRecord, buyer_gstin: str, tol: float = 1.0) -> list[Flag]:
    supplier_state, buyer_state = state_code(inv.supplier_gstin), state_code(buyer_gstin)
    if supplier_state is None or buyer_state is None:
        return []  # invalid state codes are reported by the GSTIN check
    intra = supplier_state == buyer_state
    ref = ref_of(inv)
    evidence = {"supplier_state": supplier_state, "buyer_state": buyer_state,
                "cgst": inv.cgst, "sgst": inv.sgst, "igst": inv.igst}
    if intra and inv.igst > tol:
        return [make_flag(ref, "SUPPLY_IGST_ON_INTRASTATE", "warn", inv.igst, evidence)]
    if not intra and (inv.cgst + inv.sgst) > tol:
        return [make_flag(ref, "SUPPLY_CGST_SGST_ON_INTERSTATE", "warn", inv.cgst + inv.sgst, evidence)]
    return []
