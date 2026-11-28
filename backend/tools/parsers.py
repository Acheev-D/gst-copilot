"""Parse the purchase register (CSV/XLSX) and GSTR-2B JSON into InvoiceRecords."""
import csv
import io
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from models import InvoiceRecord

REQUIRED = ["supplier_gstin", "invoice_no", "invoice_date", "taxable_value"]
FIELDS = REQUIRED + ["cgst", "sgst", "igst", "stated_rate", "hsn_code", "description"]
ALIASES = {
    "supplier_gstin": ["supplier gstin", "gstin of supplier", "gstin", "ctin", "vendor gstin", "gstin/uin"],
    "invoice_no": ["invoice no", "invoice number", "inv no", "inum", "bill no", "invoice #", "invoice"],
    "invoice_date": ["invoice date", "date", "dt", "inv date", "bill date"],
    "taxable_value": ["taxable value", "taxable amount", "txval", "taxable"],
    "cgst": ["cgst", "central tax", "camt", "cgst amount"],
    "sgst": ["sgst", "state tax", "samt", "sgst amount", "sgst/utgst"],
    "igst": ["igst", "integrated tax", "iamt", "igst amount"],
    "stated_rate": ["rate", "tax rate", "gst rate", "rt", "gst %", "rate %"],
    "hsn_code": ["hsn", "hsn code", "hsn/sac", "sac"],
    "description": ["description", "item", "item description", "particulars", "narration", "goods/services"],
}


@dataclass
class ParseResult:
    records: list[InvoiceRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # required fields with no mapped column


def _norm_header(h: str) -> str:
    return re.sub(r"\s+", " ", str(h or "").replace("_", " ").strip().lower())


def map_headers(headers: list[str], override: Optional[dict] = None) -> dict[str, str]:
    """canonical field -> source header. `override` (e.g. from the LLM) wins when the header exists."""
    by_norm = {_norm_header(h): h for h in headers}
    mapping: dict[str, str] = {}
    for fld in FIELDS:
        names = [fld.replace("_", " ")] + ALIASES.get(fld, [])
        for n in names:
            if n in by_norm:
                mapping[fld] = by_norm[n]
                break
    for fld, header in (override or {}).items():
        if fld in FIELDS and header in headers:
            mapping[fld] = header
    return mapping


def parse_date(value) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    s = str(value).strip()
    if len(s) > 10 and s[10] in (" ", "T") and re.match(r"^\d{4}-\d{2}-\d{2}", s):
        s = s[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s[:11] if fmt == "%d-%b-%Y" else s, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{s}'")


def parse_number(value) -> float:
    if value is None or str(value).strip() == "":
        return 0.0
    s = re.sub(r"[₹,\s]|Rs\.?", "", str(value))
    if s.endswith("%"):
        s = s[:-1]
    return float(s)


def assign_refs(records: list[InvoiceRecord]) -> None:
    """Unique invoice reference; a repeated supplier+invoice gets a #2, #3 suffix."""
    counts: Counter = Counter()
    for r in records:
        base = f"{r.supplier_gstin}/{r.invoice_no}"
        counts[base] += 1
        r.ref = base if counts[base] == 1 else f"{base}#{counts[base]}"


def _read_rows(content: bytes, filename: str) -> tuple[list[str], list[list]]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(content), data_only=True).active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        text = content.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(str(c).strip() for c in r if c is not None)]
    if not rows:
        return [], []
    return [str(h).strip() if h is not None else "" for h in rows[0]], rows[1:]


def parse_register(content: bytes, filename: str = "register.csv", mapping_override: Optional[dict] = None) -> ParseResult:
    result = ParseResult()
    headers, rows = _read_rows(content, filename)
    result.headers = headers
    if not headers:
        result.warnings.append("register file is empty")
        result.missing = list(REQUIRED)
        return result
    mapping = map_headers(headers, mapping_override)
    result.missing = [f for f in REQUIRED if f not in mapping]
    if result.missing:
        result.warnings.append(f"could not map required columns: {', '.join(result.missing)}")
        return result
    idx = {fld: headers.index(h) for fld, h in mapping.items()}

    def cell(row, fld):
        i = idx.get(fld)
        return row[i] if i is not None and i < len(row) else None

    for n, row in enumerate(rows, start=2):
        row_ref = f"{filename}:row{n}"
        try:
            inv = InvoiceRecord(
                source="register",
                supplier_gstin=str(cell(row, "supplier_gstin")).strip().upper(),
                invoice_no=str(cell(row, "invoice_no")).strip(),
                invoice_date=parse_date(cell(row, "invoice_date")),
                taxable_value=parse_number(cell(row, "taxable_value")),
                cgst=parse_number(cell(row, "cgst")), sgst=parse_number(cell(row, "sgst")),
                igst=parse_number(cell(row, "igst")),
                stated_rate=parse_number(cell(row, "stated_rate")) if cell(row, "stated_rate") not in (None, "") else None,
                hsn_code=str(cell(row, "hsn_code")).strip() if cell(row, "hsn_code") not in (None, "") else None,
                description=str(cell(row, "description")).strip() if cell(row, "description") not in (None, "") else None,
                row_ref=row_ref,
            )
            result.records.append(inv)
        except (ValueError, TypeError) as e:
            result.warnings.append(f"{row_ref}: skipped ({e})")
    assign_refs(result.records)
    return result


def _to_record(ctin, inv, itm_list, row_ref) -> InvoiceRecord:
    txval = sum(parse_number(i.get("txval")) for i in itm_list)
    rate = itm_list[0].get("rt") if itm_list else None
    return InvoiceRecord(
        source="gstr2b", supplier_gstin=str(ctin).strip().upper(),
        invoice_no=str(inv.get("inum", "")).strip(), invoice_date=parse_date(inv.get("dt")),
        taxable_value=txval,
        cgst=sum(parse_number(i.get("camt")) for i in itm_list),
        sgst=sum(parse_number(i.get("samt")) for i in itm_list),
        igst=sum(parse_number(i.get("iamt")) for i in itm_list),
        stated_rate=parse_number(rate) if rate is not None else None, row_ref=row_ref)


def parse_gstr2b(content: bytes, filename: str = "gstr2b.json") -> ParseResult:
    """Accepts the portal-style nested format (data.docdata.b2b[].inv[].itms[].itm_det)
    or a flat {"invoices": [...]} list with the canonical field names."""
    result = ParseResult()
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as e:
        result.warnings.append(f"GSTR-2B JSON could not be read: {e}")
        return result
    n = 0
    flat = data.get("invoices") if isinstance(data, dict) else None
    if flat is not None:
        for item in flat:
            n += 1
            try:
                result.records.append(InvoiceRecord(
                    source="gstr2b", supplier_gstin=str(item["supplier_gstin"]).strip().upper(),
                    invoice_no=str(item["invoice_no"]).strip(), invoice_date=parse_date(item["invoice_date"]),
                    taxable_value=parse_number(item["taxable_value"]), cgst=parse_number(item.get("cgst")),
                    sgst=parse_number(item.get("sgst")), igst=parse_number(item.get("igst")),
                    stated_rate=item.get("stated_rate"), row_ref=f"{filename}:invoice{n}"))
            except (KeyError, ValueError, TypeError) as e:
                result.warnings.append(f"{filename}:invoice{n}: skipped ({e})")
    else:
        b2b = ((data.get("data") or {}).get("docdata") or {}).get("b2b", []) if isinstance(data, dict) else []
        for sup in b2b:
            for inv in sup.get("inv", []):
                n += 1
                try:
                    itms = [i.get("itm_det", i) for i in inv.get("itms", [])]
                    result.records.append(_to_record(sup.get("ctin"), inv, itms, f"{filename}:invoice{n}"))
                except (ValueError, TypeError) as e:
                    result.warnings.append(f"{filename}:invoice{n}: skipped ({e})")
    if not result.records:
        result.warnings.append("no invoices found in GSTR-2B JSON")
    assign_refs(result.records)
    return result


def infer_period(records: list[InvoiceRecord]) -> str:
    months = Counter(r.invoice_date[:7] for r in records if r.invoice_date)
    return months.most_common(1)[0][0] if months else ""
