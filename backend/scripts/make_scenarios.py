"""Generate the three demo scenarios (synthetic data, fictional GSTINs with valid checksums).

Expected results are written by hand-construction: every injected case below states the flag it
should raise and the ITC at risk, independently of the engine. tests/test_scenarios.py then checks
the engine against these files, so they act as a real cross-check.

Run from /backend:  python scripts/make_scenarios.py
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.gstin import make_gstin  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "data" / "scenarios"
BUYER = make_gstin("27", "AABCB1234C")
PERIOD = "2026-10"

# state, PAN, rate %, HSN, description. Buyer is in state 27, so suppliers in 27 are intra-state.
SUPPLIERS = [
    ("27", "AAACA1001A", 18, "4820", "Office supplies"),
    ("27", "AAACB1002B", 5, "7318", "Steel fasteners"),
    ("27", "AAACC1003C", 5, "4819", "Packaging material"),
    ("27", "AAACD1004D", 18, "9983", "Software subscription"),
    ("27", "AAACE1005E", 18, "8471", "Computer peripherals"),
    ("29", "AAACF1006F", 18, "9965", "Freight services"),
    ("24", "AAACG1007G", 5, "4911", "Printing services"),
    ("07", "AAACH1008H", 18, "6907", "Ceramic tiles"),
    ("27", "AAACJ1009J", 18, "3402", "Cleaning chemicals"),
    ("27", "AAACK1010K", 5, "5208", "Cotton fabric"),
    ("27", "AAACL1011L", 18, "9987", "Maintenance services"),  # used once only, for the odd-rate case
]


def gstin_of(si):
    return make_gstin(SUPPLIERS[si][0], SUPPLIERS[si][1])


def corrupt(g):
    return g[:-1] + ("0" if g[-1] != "0" else "1")


class Builder:
    def __init__(self):
        self.reg, self.g2b = [], []
        self.exp, self.risk = {}, {}
        self.matched = self.unmatched_reg = self.unmatched_2b = 0
        self.seq = {}

    def _no(self, si):
        self.seq[si] = self.seq.get(si, 0) + 1
        return f"S{si + 1}/{self.seq[si]:04d}"

    def _tax(self, si, taxable, rate):
        intra = SUPPLIERS[si][0] == "27"
        if intra:
            half = round(taxable * rate / 200, 2)
            return {"cgst": half, "sgst": half, "igst": 0.0}
        return {"cgst": 0.0, "sgst": 0.0, "igst": round(taxable * rate / 100, 2)}

    def add(self, si, taxable, day=None, desc=None, rate=None, gstin=None, in2b=True, tax=None,
            g2b=None, no=None, g2b_no=None, date=None, hsn=None):
        rate = SUPPLIERS[si][2] if rate is None else rate
        row = {"gstin": gstin or gstin_of(si), "no": no or self._no(si),
               "date": date or f"2026-10-{(day or (len(self.reg) * 3) % 28 + 1):02d}",
               "taxable": taxable, **(tax or self._tax(si, taxable, rate)), "rate": rate,
               "hsn": hsn or SUPPLIERS[si][3], "desc": desc or SUPPLIERS[si][4]}
        self.reg.append(row)
        if in2b:
            self.matched += 1
            c = {**row, **(g2b or {})}
            if g2b_no:
                c["no"] = g2b_no
            self.g2b.append(c)
        else:
            self.unmatched_reg += 1
        return row

    @staticmethod
    def tax_of(row):
        return round(row["cgst"] + row["sgst"] + row["igst"], 2)

    def ref(self, row, suffix=""):
        return f"{row['gstin']}/{row['no']}{suffix}"

    def expect(self, ref, rule, sev, risk=0.0):
        self.exp[f"{ref}:{rule}"] = sev
        if sev == "block":
            self.risk[ref] = max(self.risk.get(ref, 0.0), risk)

    def dup(self, row):
        self.reg.append(dict(row))
        self.expect(self.ref(row, "#2"), "RECON_DUPLICATE", "block", self.tax_of(row))

    def only_in_2b(self, si, taxable, day):
        row = {"gstin": gstin_of(si), "no": self._no(si), "date": f"2026-10-{day:02d}", "taxable": taxable,
               **self._tax(si, taxable, SUPPLIERS[si][2]), "rate": SUPPLIERS[si][2]}
        self.g2b.append(row)
        self.unmatched_2b += 1
        self.expect(self.ref(row), "RECON_MISSING_IN_REGISTER", "info")

    def write(self, sid, title, description, order=0):
        out = ROOT / sid
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "register.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST",
                        "Rate", "HSN", "Description"])
            for r in self.reg:
                w.writerow([r["gstin"], r["no"], r["date"], r["taxable"], r["cgst"], r["sgst"], r["igst"],
                            r["rate"], r["hsn"], r["desc"]])
        (out / "gstr2b.json").write_text(json.dumps({"period": PERIOD, "invoices": [
            {"supplier_gstin": r["gstin"], "invoice_no": r["no"], "invoice_date": r["date"],
             "taxable_value": r["taxable"], "cgst": r["cgst"], "sgst": r["sgst"], "igst": r["igst"],
             "stated_rate": r["rate"]} for r in self.g2b]}, indent=1), encoding="utf-8")
        (out / "meta.json").write_text(json.dumps({
            "id": sid, "order": order, "title": title, "description": description, "buyer_gstin": BUYER, "period": PERIOD,
            "register_invoices": len(self.reg), "gstr2b_invoices": len(self.g2b)}, indent=2), encoding="utf-8")
        total = round(sum(self.tax_of(r) for r in self.reg), 2)
        at_risk = round(sum(self.risk.values()), 2)
        (out / "expected_results.json").write_text(json.dumps({
            "flags": self.exp, "matched": self.matched, "unmatched_register": self.unmatched_reg,
            "unmatched_gstr2b": self.unmatched_2b, "total_register_itc": total, "at_risk_itc": at_risk,
            "eligible_itc": round(total - at_risk, 2)}, indent=2), encoding="utf-8")
        print(f"{sid}: {len(self.reg)} register / {len(self.g2b)} GSTR-2B invoices, {len(self.exp)} flags")


def base(b, n):
    for i in range(n):
        b.add(i % 10, 5000 + (i * 1370) % 45000 // 100 * 100)


def clean():
    b = Builder()
    base(b, 38)
    r = b.add(1, 24000, in2b=False)  # supplier has not filed it yet
    b.expect(b.ref(r), "RECON_MISSING_IN_2B", "block", b.tax_of(r))
    r = b.add(3, 20000, g2b={"cgst": 900.0, "sgst": 900.0})  # supplier reported half the tax
    b.expect(b.ref(r), "RECON_VALUE_MISMATCH", "block", 1800.0)
    b.only_in_2b(6, 15000, 21)
    b.write("clean", "Clean month", "40 invoices, almost all matching. One missing from GSTR-2B, one tax mismatch, one GSTR-2B-only invoice.", 1)


def violations():
    b = Builder()
    base(b, 24)
    for si in (0, 4, 8):  # three invalid supplier GSTINs
        r = b.add(si, 10000 + si * 1000, gstin=corrupt(gstin_of(si)))
        b.expect(b.ref(r), "GSTIN_INVALID", "block", b.tax_of(r))
    r = b.add(0, 8000, desc="Annual club membership fee")
    b.expect(b.ref(r), "S17_5_B_CLUB", "block", b.tax_of(r))
    r = b.add(4, 6000, desc="Staff canteen food supplies")
    b.expect(b.ref(r), "S17_5_B_FOOD", "block", b.tax_of(r))
    r = b.add(8, 30000, desc="Motor vehicle hire for passenger car")
    b.expect(b.ref(r), "S17_5_A_VEHICLES", "block", b.tax_of(r))
    for k in range(3):  # tax lower than taxable x stated rate
        r = b.add(0, 10000 + k * 2000, tax={"cgst": 700.0 + k * 100, "sgst": 700.0 + k * 100, "igst": 0.0})
        b.expect(b.ref(r), "ARITH_TAX_MISMATCH", "warn")
    r = b.add(0, 10000, tax={"cgst": 1000.0, "sgst": 800.0, "igst": 0.0})  # total right, split wrong
    b.expect(b.ref(r), "ARITH_CGST_SGST_UNEQUAL", "warn")
    for k in range(2):
        r = b.add(2, 18000 + k * 4000, in2b=False)
        b.expect(b.ref(r), "RECON_MISSING_IN_2B", "block", b.tax_of(r))
    r = b.add(0, 10000, tax={"cgst": 0.0, "sgst": 0.0, "igst": 1800.0})  # IGST within the same state
    b.expect(b.ref(r), "SUPPLY_IGST_ON_INTRASTATE", "warn")
    r = b.add(5, 10000, tax={"cgst": 900.0, "sgst": 900.0, "igst": 0.0})  # CGST+SGST across states
    b.expect(b.ref(r), "SUPPLY_CGST_SGST_ON_INTERSTATE", "warn")
    r = b.add(10, 10000, rate=7)  # 7% is not a configured slab
    b.expect(b.ref(r), "RATE_NOT_IN_SLABS", "warn")
    r = b.add(3, 40000, g2b={"taxable": 36000, "cgst": 3240.0, "sgst": 3240.0})
    b.expect(b.ref(r), "RECON_VALUE_MISMATCH", "block", b.tax_of(r) - 6480.0)
    b.write("violations", "Violation-heavy month", "40 invoices with invalid GSTINs, blocked-credit categories, arithmetic and place-of-supply errors, and unmatched invoices.", 2)


def complex_():
    b = Builder()
    base(b, 25)
    r = b.add(0, 15000)
    b.dup(r)  # same invoice entered twice
    r = b.add(4, 22000)
    b.dup(r)
    r = b.add(2, 12000, no="S3/FZ-0045", g2b_no="S3/FZ045")  # near-identical invoice numbers
    b.expect(b.ref(r), "RECON_FUZZY_MATCH", "info")
    r = b.add(9, 9000, no="BILL 778", g2b_no="BILL-0778")
    b.expect(b.ref(r), "RECON_FUZZY_MATCH", "info")
    b.add(1, 7000, no="A-1002", g2b_no="A1002")  # formatting only: matches with no flag
    r = b.add(0, 14000, date="2026-09-30")  # period boundary
    b.expect(b.ref(r), "RECON_WRONG_PERIOD", "warn")
    r = b.add(3, 16000, date="2026-11-01")
    b.expect(b.ref(r), "RECON_WRONG_PERIOD", "warn")
    r = b.add(4, 30000, g2b={"cgst": 1800.0, "sgst": 1800.0})  # supplier reported less tax
    b.expect(b.ref(r), "RECON_VALUE_MISMATCH", "block", b.tax_of(r) - 3600.0)
    r = b.add(0, 10000, g2b={"taxable": 12000, "cgst": 1080.0, "sgst": 1080.0})  # supplier reported more
    b.expect(b.ref(r), "RECON_VALUE_MISMATCH", "warn")
    b.only_in_2b(3, 18000, 12)
    b.only_in_2b(8, 11000, 25)
    r = b.add(1, 26000, in2b=False)
    b.expect(b.ref(r), "RECON_MISSING_IN_2B", "block", b.tax_of(r))
    r = b.add(8, 13000, gstin=corrupt(gstin_of(8)))
    b.expect(b.ref(r), "GSTIN_INVALID", "block", b.tax_of(r))
    r = b.add(0, 10000, tax={"cgst": 650.0, "sgst": 650.0, "igst": 0.0})
    b.expect(b.ref(r), "ARITH_TAX_MISMATCH", "warn")
    r = b.add(4, 10000, rate=5)  # same supplier and HSN, different rate from its other invoices
    b.expect(b.ref(r), "RATE_HSN_INCONSISTENT", "info")
    b.write("complex", "Complex month", "40 invoices with duplicates, near-identical invoice numbers, period-boundary dates, partial matches and GSTR-2B-only entries.", 3)


if __name__ == "__main__":
    clean()
    violations()
    complex_()
