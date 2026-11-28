"""Task F bug-bash tests: messy registers, XLSX upload, empty/bad files, empty GSTR-2B, invalid GSTIN."""
import io
import json

from fastapi.testclient import TestClient
from openpyxl import Workbook

from main import app
from tools.gstin import make_gstin
from tools.parsers import parse_date, parse_register

BUYER = make_gstin("27", "AABCB1234C")
SUP = make_gstin("27", "AAACA1001A")


def _xlsx_bytes(headers: list[str], rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_messy_csv_alternate_columns_ddmmyyyy_and_commas():
    csv_data = (
        "Vendor GSTIN,Bill No,Dt,Txval,Central Tax,State Tax,Integrated Tax,GST %,HSN/SAC,Narration\n"
        f"{SUP},B-101,05/10/2026,\"1,20,000.00\",\"10,800\",\"₹10,800\",0,18%,4820,Office stationery\n"
    ).encode("utf-8")
    res = parse_register(csv_data, "messy.csv")
    assert res.missing == []
    assert len(res.records) == 1
    rec = res.records[0]
    assert rec.invoice_date == "2026-10-05"
    assert rec.taxable_value == 120000.0
    assert rec.cgst == 10800.0 and rec.sgst == 10800.0
    assert rec.stated_rate == 18.0


def test_parse_date_excel_timestamp_string():
    assert parse_date("2026-10-05 00:00:00") == "2026-10-05"


def test_xlsx_upload_succeeds():
    xlsx = _xlsx_bytes(
        ["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST", "Rate", "HSN", "Description"],
        [[SUP, "XLS-1", "05/10/2026", "10,000", 900, 900, 0, 18, "4820", "Office stationery"]],
    )
    g2b = json.dumps({
        "period": "2026-10",
        "invoices": [{
            "supplier_gstin": SUP, "invoice_no": "XLS-1", "invoice_date": "2026-10-05",
            "taxable_value": 10000, "cgst": 900, "sgst": 900, "igst": 0, "stated_rate": 18,
        }],
    }).encode("utf-8")
    c = TestClient(app)
    res = c.post(
        "/api/runs",
        data={"buyer_gstin": BUYER},
        files={"register": ("reg.xlsx", xlsx), "gstr2b": ("gstr2b.json", g2b)},
    )
    assert res.status_code == 200
    run = c.get(f"/api/runs/{res.json()['run_id']}").json()
    assert run["status"] == "awaiting_approval"
    assert run["result"]["matched"] == 1


def test_empty_gstr2b_returns_needs_input_cleanly():
    xlsx = _xlsx_bytes(
        ["Supplier GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST", "Rate", "HSN", "Description"],
        [[SUP, "XLS-1", "05/10/2026", "10,000", 900, 900, 0, 18, "4820", "Office stationery"]],
    )
    c = TestClient(app)
    res = c.post(
        "/api/runs",
        data={"buyer_gstin": BUYER},
        files={"register": ("reg.xlsx", xlsx), "gstr2b": ("gstr2b.json", b'{"period":"2026-10","invoices":[]}')},
    )
    assert res.status_code == 200
    run_id = res.json()["run_id"]
    run = c.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "needs_input"
    with c.stream("GET", f"/api/runs/{run_id}/events") as s:
        body = "".join(s.iter_text())
    assert "no invoices parsed from GSTR-2B" in body


def test_empty_file_and_wrong_file_type_rejected_cleanly():
    c = TestClient(app)
    empty_res = c.post(
        "/api/runs",
        data={"buyer_gstin": BUYER},
        files={"register": ("reg.csv", b""), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert empty_res.status_code == 400
    assert "empty" in empty_res.json()["detail"].lower()

    bad_type = c.post(
        "/api/runs",
        data={"buyer_gstin": BUYER},
        files={"register": ("reg.pdf", b"%PDF-1.4"), "gstr2b": ("gstr2b.json", b'{"invoices":[]}')},
    )
    assert bad_type.status_code == 400
