"""Generate the 5-invoice smoke scenario (synthetic, fictional GSTINs with valid checksums).
Run from /backend:  python scripts/make_smoke.py"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.gstin import make_gstin  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "scenarios" / "smoke"
OUT.mkdir(parents=True, exist_ok=True)

buyer = make_gstin("27", "AABCB1234C")
sup = {n: make_gstin("27", pan) for n, pan in {
    1: "AAACS1111A", 2: "AAACT2222B", 3: "AAACU3333C", 4: "AAACV4444D", 5: "AAACW5555E"}.items()}
bad_gstin = sup[2][:-1] + ("0" if sup[2][-1] != "0" else "1")  # corrupt the checksum character

# (supplier, invoice_no, taxable, rate, cgst, sgst, hsn, description, in_2b)
rows = [
    (sup[1], "INV-001", 10000, 18, 900, 900, "4820", "Office stationery", True),
    (bad_gstin, "INV-002", 5000, 18, 450, 450, "9983", "Consulting services", True),
    (sup[3], "INV-003", 8000, 18, 600, 600, "8471", "Laptop accessories", True),  # tax should be 1440 total
    (sup[4], "INV-004", 12000, 18, 1080, 1080, "9954", "Warehouse fit-out work", False),  # not in GSTR-2B
    (sup[5], "INV-005", 3000, 5, 75, 75, "2106", "Staff canteen food supplies", True),  # S17(5) keyword
]

with open(OUT / "register.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST", "Rate", "HSN", "Description"])
    for i, (g, no, tv, rate, c, s, hsn, desc, _) in enumerate(rows, start=1):
        w.writerow([g, no, f"2026-10-{i + 2:02d}", tv, c, s, 0, rate, hsn, desc])

invoices = [{"supplier_gstin": g, "invoice_no": no, "invoice_date": f"2026-10-{i + 2:02d}", "taxable_value": tv,
             "cgst": c, "sgst": s, "igst": 0, "stated_rate": rate}
            for i, (g, no, tv, rate, c, s, hsn, desc, in2b) in enumerate(rows, start=1) if in2b]
(OUT / "gstr2b.json").write_text(json.dumps({"period": "2026-10", "invoices": invoices}, indent=2), encoding="utf-8")

(OUT / "meta.json").write_text(json.dumps({
    "id": "smoke", "order": 9, "title": "Smoke test (5 invoices)", "buyer_gstin": buyer, "period": "2026-10",
    "description": "Synthetic: 1 clean, 1 invalid GSTIN, 1 arithmetic error, 1 missing in GSTR-2B, 1 canteen-food item."},
    indent=2), encoding="utf-8")

expected = {
    "flags": {
        f"{bad_gstin}/INV-002:GSTIN_INVALID": "block",
        f"{sup[3]}/INV-003:ARITH_TAX_MISMATCH": "warn",
        f"{sup[4]}/INV-004:RECON_MISSING_IN_2B": "block",
        f"{sup[5]}/INV-005:S17_5_FOOD_BEVERAGE": "warn",
    },
    "matched": 4, "unmatched_register": 1, "unmatched_gstr2b": 0,
    "total_register_itc": 6210.0, "at_risk_itc": 3060.0, "eligible_itc": 3150.0,
}
(OUT / "expected_results.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
print("wrote", OUT)
