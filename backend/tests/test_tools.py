import pytest

from models import InvoiceRecord
from tools.arithmetic import check_invoice_math, check_rate_slab, hsn_rate_consistency
from tools.blocked_credits import check_blocked_credits, load_rules
from tools.gstin import make_gstin, state_code, validate_gstin
from tools.parsers import assign_refs, parse_date, parse_gstr2b, parse_number, parse_register
from tools.reconcile import norm_invoice_no, reconcile
from tools.supply import check_place_of_supply

G27 = make_gstin("27", "AAACS1111A")
G29 = make_gstin("29", "AAACT2222B")
BUYER = make_gstin("27", "AABCB1234C")


def inv(source="register", g=G27, no="INV-1", date="2026-10-05", tv=10000, c=900, s=900, i=0, rate=18, **kw):
    r = InvoiceRecord(source=source, supplier_gstin=g, invoice_no=no, invoice_date=date, taxable_value=tv,
                      cgst=c, sgst=s, igst=i, stated_rate=rate, row_ref="t:1", **kw)
    return r


# --- GSTIN --------------------------------------------------------------
def test_known_valid_gstin():
    assert validate_gstin("27AAPFU0939F1ZV") == []


@pytest.mark.parametrize("bad", ["27AAPFU0939F1ZX", "27AAPFU0939F1Z", "99ZZZZZ", "", "00AAPFU0939F1ZV", "27aapfu0939f1zv!"])
def test_bad_gstins(bad):
    assert validate_gstin(bad)


def test_make_gstin_roundtrip_and_state():
    assert validate_gstin(G29) == []
    assert state_code(G29) == "29"
    assert validate_gstin("27AAPFU0939F0ZV")  # entity number 0
    assert validate_gstin("27AAPFU0939F1AV")  # 14th char not Z


# --- arithmetic ---------------------------------------------------------
def test_math_ok_and_rounding_tolerance():
    assert check_invoice_math(inv()) == []
    assert check_invoice_math(inv(tv=10000.4, c=900.4, s=900.4)) == []  # within +-1


def test_math_mismatch_and_unequal_split():
    f = check_invoice_math(inv(c=600, s=600))
    assert [x.rule_id for x in f] == ["ARITH_TAX_MISMATCH"]
    assert f[0].evidence["expected_tax"] == 1800 and f[0].evidence["tax_on_invoice"] == 1200
    assert "ARITH_CGST_SGST_UNEQUAL" in [x.rule_id for x in check_invoice_math(inv(c=1000, s=800))]


def test_rate_slab_and_hsn_consistency():
    assert check_rate_slab(inv(rate=18), [5, 18]) == []
    assert check_rate_slab(inv(rate=7), [5, 18])[0].rule_id == "RATE_NOT_IN_SLABS"
    a = inv(no="A", rate=18, hsn_code="1111")
    b = inv(no="B", rate=18, hsn_code="1111")
    c = inv(no="C", rate=5, hsn_code="1111")
    for n, r in enumerate((a, b, c)):
        r.ref = f"x{n}"
    flags = hsn_rate_consistency([a, b, c])
    assert [f.invoice_ref for f in flags] == ["x2"] and flags[0].severity == "info"


# --- supply -------------------------------------------------------------
def test_supply_intra_and_inter():
    assert check_place_of_supply(inv(), BUYER) == []
    assert check_place_of_supply(inv(c=0, s=0, i=1800), BUYER)[0].rule_id == "SUPPLY_IGST_ON_INTRASTATE"
    assert check_place_of_supply(inv(g=G29, c=0, s=0, i=1800), BUYER) == []
    assert check_place_of_supply(inv(g=G29), BUYER)[0].rule_id == "SUPPLY_CGST_SGST_ON_INTERSTATE"
    assert check_place_of_supply(inv(g="BAD"), BUYER) == []  # reported by GSTIN check instead


# --- blocked credits ----------------------------------------------------
def test_blocked_credits_unverified_is_warn_and_verified_is_block():
    rules = load_rules()
    assert len(rules) == 9
    assert all(r["verified_by"] == "ACHEEV" and r["verified_on"] == "2026-11-27" for r in rules)

    # Verified rules in cbic_rules.yaml produce "block"
    f = check_blocked_credits(inv(description="Staff canteen food"), rules)
    assert f[0].rule_id == "S17_5_B_FOOD" and f[0].severity == "block" and f[0].evidence["rule_verified"]

    # Unverified rule (verified_by: PENDING) produces "warn"
    unverified = [{**r, "verified_by": "PENDING", "verified_on": None} for r in rules]
    uf = check_blocked_credits(inv(description="Staff canteen food"), unverified)
    assert uf[0].severity == "warn" and not uf[0].evidence["rule_verified"]

    assert check_blocked_credits(inv(description="Office chairs"), rules) == []
    assert check_blocked_credits(inv(), rules) == []


@pytest.mark.parametrize("desc,expected_rule", [
    ("Motor vehicle hire for passenger car", "S17_5_A_VEHICLES"),
    ("Car insurance and vehicle servicing", "S17_5_AB_VEH_SVC"),
    ("Staff canteen food supplies", "S17_5_B_FOOD"),
    ("Annual club membership fee", "S17_5_B_CLUB"),
    ("Employee leave travel benefit", "S17_5_B_TRAVEL"),
    ("Works contract for building construction", "S17_5_C_D_CONSTRUCTION"),
    ("Corporate social responsibility CSR spend", "S17_5_FA_CSR"),
    ("Goods for personal consumption", "S17_5_G_PERSONAL"),
    ("Free sample distribution and gifts", "S17_5_H_GIFTS_LOST"),
])
def test_blocked_credits_all_nine_rules(desc, expected_rule):
    rules = load_rules()
    flags = check_blocked_credits(inv(description=desc), rules)
    assert [f.rule_id for f in flags] == [expected_rule]
    assert flags[0].severity == "block"
    assert flags[0].evidence["rule_verified"] is True


# --- reconcile ----------------------------------------------------------
def pair(**kw):
    r = inv(**kw)
    g = inv(source="gstr2b", **kw)
    return r, g


def test_exact_match_has_no_flags():
    r, g = pair()
    flags, counts = reconcile([r], [g], "2026-10")
    assert flags == [] and counts == {"matched": 1, "unmatched_register": 0, "unmatched_gstr2b": 0}


def test_missing_in_2b_and_in_register():
    r = inv()
    other = inv(source="gstr2b", g=G29, c=0, s=0, i=1800, no="X-9")
    flags, counts = reconcile([r], [other], "2026-10")
    assert {f.rule_id for f in flags} == {"RECON_MISSING_IN_2B", "RECON_MISSING_IN_REGISTER"}
    assert counts["unmatched_register"] == 1 and counts["unmatched_gstr2b"] == 1
    assert next(f for f in flags if f.rule_id == "RECON_MISSING_IN_2B").itc_at_risk == 1800


def test_value_mismatch_duplicate_wrong_period_fuzzy():
    r, g = pair()
    g.cgst = g.sgst = 450  # supplier reported less tax
    flags, _ = reconcile([r], [g], "2026-10")
    mm = flags[0]
    assert mm.rule_id == "RECON_VALUE_MISMATCH" and mm.severity == "block" and mm.itc_at_risk == 900

    r1, g1 = pair()
    r2 = inv()
    assign_refs([r1, r2])
    flags, _ = reconcile([r1, r2], [g1], "2026-10")
    dup = [f for f in flags if f.rule_id == "RECON_DUPLICATE"]
    assert len(dup) == 1 and dup[0].invoice_ref.endswith("#2")

    r, g = pair(date="2026-09-30")
    assert "RECON_WRONG_PERIOD" in [f.rule_id for f in reconcile([r], [g], "2026-10")[0]]

    r = inv(no="INV-0001")
    g = inv(source="gstr2b", no="INV0001x")
    flags, counts = reconcile([r], [g], "2026-10")
    assert norm_invoice_no("INV-0001") == "INV0001" and "RECON_FUZZY_MATCH" in [f.rule_id for f in flags]
    assert counts["matched"] == 1

    # consecutive invoice numbers with a different amount must NOT fuzzy-match each other
    r = inv(no="INV-0010", tv=10000)
    g = inv(source="gstr2b", no="INV-0011", tv=25000, c=2250, s=2250)
    flags, counts = reconcile([r], [g], "2026-10")
    assert counts["matched"] == 0 and "RECON_MISSING_IN_2B" in [f.rule_id for f in flags]


# --- parsers ------------------------------------------------------------
def test_parse_helpers():
    assert parse_date("05/10/2026") == "2026-10-05" and parse_date("05-Oct-2026") == "2026-10-05"
    assert parse_number("₹1,234.50") == 1234.5 and parse_number("18%") == 18 and parse_number("") == 0
    with pytest.raises(ValueError):
        parse_date("not a date")


def test_register_alias_mapping_and_bad_rows():
    csv_text = (f"GSTIN of Supplier,Bill No,Date,Taxable Amount,Central Tax,State Tax,Item\n"
                f"{G27},B-1,05/10/2026,\"10,000\",900,900,Chairs\n"
                f"{G27},B-2,garbage,500,0,0,x\n").encode()
    res = parse_register(csv_text, "r.csv")
    assert not res.missing and len(res.records) == 1 and len(res.warnings) == 1
    assert res.records[0].taxable_value == 10000 and res.records[0].invoice_date == "2026-10-05"
    assert res.records[0].ref == f"{G27}/B-1"


def test_register_missing_columns_reported_and_override():
    csv_text = f"Foo,Bar,Date,Amount\n{G27},B-1,2026-10-05,100\n".encode()
    res = parse_register(csv_text, "r.csv")
    assert set(res.missing) == {"supplier_gstin", "invoice_no", "taxable_value"} and res.records == []
    res = parse_register(csv_text, "r.csv", {"supplier_gstin": "Foo", "invoice_no": "Bar", "taxable_value": "Amount"})
    assert not res.missing and len(res.records) == 1


def test_gstr2b_flat_and_nested():
    flat = f'{{"invoices":[{{"supplier_gstin":"{G27}","invoice_no":"A","invoice_date":"2026-10-01","taxable_value":100}}]}}'
    assert len(parse_gstr2b(flat.encode()).records) == 1
    nested = ('{"data":{"docdata":{"b2b":[{"ctin":"%s","inv":[{"inum":"A","dt":"01-10-2026","itms":'
              '[{"itm_det":{"txval":100,"rt":18,"camt":9,"samt":9,"iamt":0}}]}]}]}}}' % G27)
    rec = parse_gstr2b(nested.encode()).records[0]
    assert rec.cgst == 9 and rec.stated_rate == 18 and rec.invoice_date == "2026-10-01"
    assert parse_gstr2b(b"not json").warnings
