"""
LBR Invoice PDF Parser — Readable (non-OCR) mode
For PDFs that have an extractable text layer and table structure.
Uses pdfplumber for direct text and table extraction.
"""

import re
import io
import pdfplumber
from datetime import datetime


def _money(s):
    if not s:
        return 0.0
    return float(str(s).replace("$", "").replace(",", "").strip())


def _extract_header(text):
    header = {}

    m = re.search(r"(?:Invoice|Law Firm Invoice)\s*#\s*(\d+)", text)
    header["invoice_number"] = m.group(1) if m else ""

    m = re.search(r"Invoice Date:\s*(\d{1,2}/\d{1,2}/\d{4})", text)
    if m:
        try:
            header["invoice_date"] = datetime.strptime(m.group(1), "%m/%d/%Y").strftime("%m/%d/%Y")
        except ValueError:
            header["invoice_date"] = m.group(1)
    else:
        header["invoice_date"] = ""

    m = re.search(r"Matter:\s*(.+?)(?:\n|Date of Loss)", text, re.DOTALL)
    header["matter"] = m.group(1).strip().replace("\n", " ") if m else ""

    m = re.search(r"Dates of Service:\s*(.+?)(?:\n|LBR)", text)
    header["service_dates"] = m.group(1).strip() if m else ""

    m = re.search(r"Pay to Law Firm:\s*\$?([\d,]+\.?\d*)", text)
    header["pay_to_law_firm"] = _money(m.group(1)) if m else 0.0

    m = re.search(r"LBR ID\s*#?\s*(\d+)", text)
    header["lbr_id"] = m.group(1) if m else ""

    m = re.search(r"Audit Date:\s*(\d+/\d+/\d+)", text)
    header["audit_date"] = m.group(1) if m else ""

    m = re.search(r"Law Firm:\s*(.+?)(?:\n|Tax)", text)
    header["law_firm"] = m.group(1).strip() if m else ""

    m = re.search(r"Claim Number:\s*(\d+)", text)
    header["claim_number"] = m.group(1) if m else ""

    m = re.search(r"Client:\s*(.+)", text)
    header["client"] = m.group(1).strip() if m else ""

    m = re.search(r"Case Type:\s*(.+)", text)
    header["case_type"] = m.group(1).strip() if m else ""

    m = re.search(r"Adjuster:\s*(.+)", text)
    header["adjuster"] = m.group(1).strip() if m else ""

    m = re.search(r"Employer:\s*(.+)", text)
    header["employer"] = m.group(1).strip() if m else ""

    m = re.search(r"Date of Loss:\s*(\d+/\d+/\d+)", text)
    header["date_of_loss"] = m.group(1) if m else ""

    m = re.search(r"Venue:\s*(.+)", text)
    header["venue"] = m.group(1).strip() if m else ""

    return header


def _extract_audit_codes(text):
    codes = {}
    if "Explanation of Audit Codes" not in text:
        return codes

    audit_section = text.split("Explanation of Audit Codes")[1]
    audit_section = audit_section.split("Remaining Lines")[0].split("Pending Enquiries")[0]
    for m in re.finditer(r"(\d+)\s+([A-Z].*?)(?=\n\d+\s+[A-Z]|$)", audit_section, re.DOTALL):
        code_num = m.group(1).strip()
        desc = m.group(2).replace("\n", " ").strip()
        desc = re.sub(r"^Description\s+", "", desc)
        if desc and not re.match(r"Date of|Service|Timekeeper|Hrs|Hourly", desc):
            codes[code_num] = desc
    return codes


def _parse_tables(pdf):
    """Extract line items from PDF tables using pdfplumber."""
    items = []

    for page in pdf.pages:
        tables = page.extract_tables()
        for table in tables:
            if not table or len(table) < 2:
                continue

            h_row = [str(h).replace("\n", " ").strip() for h in table[0]]
            if not any("Description" in h for h in h_row):
                continue

            try:
                idx_date = next(i for i, h in enumerate(h_row) if "Date" in h)
                idx_desc = next(i for i, h in enumerate(h_row) if "Description" in h)
                idx_tk = next(i for i, h in enumerate(h_row) if "Timekeeper" in h)
                idx_units = next(i for i, h in enumerate(h_row) if "Hrs" in h or "Units" in h)
                idx_rate = next(i for i, h in enumerate(h_row) if "Rate" in h)
                idx_amt = next(i for i, h in enumerate(h_row) if "Amount" in h and "Reduced" not in h)
                idx_reduced = next((i for i, h in enumerate(h_row) if "Reduced" in h), -1)
                idx_code = next((i for i, h in enumerate(h_row) if "Code" in h), -1)
            except StopIteration:
                continue

            current_item = None
            for row in table[1:]:
                if not row or not any(row):
                    continue
                row_str = " ".join(str(c) for c in row if c)
                if any(kw in row_str for kw in ("Subtotal", "Total", "Page")):
                    continue

                val_date = str(row[idx_date]).strip() if row[idx_date] else ""
                if re.match(r"\d{4}-\d{2}-\d{2}", val_date) or re.match(r"\d{1,2}/\d{1,2}/\d{2,4}", val_date):
                    if current_item:
                        items.append(current_item)

                    try:
                        from pandas import to_datetime
                        formatted_date = to_datetime(val_date).strftime("%m/%d/%Y")
                    except Exception:
                        formatted_date = val_date

                    task_id = ""
                    if idx_code != -1 and row[idx_code]:
                        task_id = re.sub(r"[^\d]", "", str(row[idx_code]))

                    desc = str(row[idx_desc]).replace("\n", " ").strip() if row[idx_desc] else ""
                    tk = str(row[idx_tk]).strip() if row[idx_tk] else ""
                    hours_str = str(row[idx_units]).strip() if row[idx_units] else ""
                    rate_str = str(row[idx_rate]).replace("$", "").replace(",", "").strip() if row[idx_rate] else ""
                    amt_str = str(row[idx_amt]).replace("$", "").replace(",", "").strip() if row[idx_amt] else ""
                    red_str = ""
                    if idx_reduced != -1 and row[idx_reduced]:
                        red_str = str(row[idx_reduced]).replace("$", "").replace(",", "").strip()

                    current_item = {
                        "date": formatted_date,
                        "timekeeper": tk,
                        "description": desc,
                        "hours": float(hours_str) if hours_str else 0.0,
                        "rate": float(rate_str) if rate_str else 0.0,
                        "amount": float(amt_str) if amt_str else 0.0,
                        "reduced": float(red_str) if red_str else 0.0,
                        "code": f"Code {task_id}" if task_id else "",
                        "_task_id": task_id,
                    }
                elif current_item and row[idx_desc]:
                    current_item["description"] += " " + str(row[idx_desc]).replace("\n", " ").strip()

            if current_item:
                items.append(current_item)

    return items


def parse_lbr_invoice_readable(pdf_bytes):
    """
    Parse a readable (non-OCR) LBR invoice PDF.
    Returns the same dict structure as parse_lbr_invoice() for compatibility.
    """
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        full_text = ""
        for page in pdf.pages:
            text = page.extract_text() or ""
            full_text += text + "\n"

        header = _extract_header(full_text)
        audit_codes = _extract_audit_codes(full_text)
        all_items = _parse_tables(pdf)

    disputable = []
    remaining = []

    for item in all_items:
        task_id = item.pop("_task_id", "")
        if task_id and task_id in audit_codes:
            item["code_description"] = audit_codes[task_id]

        if item.get("reduced", 0) > 0:
            disputable.append(item)
        else:
            remaining.append(item)

    summary = {}
    total_billed = sum(it.get("amount", 0) for it in all_items)
    total_reduced = sum(it.get("reduced", 0) for it in disputable)
    summary["billed_total"] = total_billed
    summary["lbr_adjusted_total"] = total_reduced

    return {
        "header": header,
        "summary": summary,
        "disputable_lines": disputable,
        "remaining_lines": remaining,
        "audit_codes": audit_codes,
        "raw_text": full_text,
    }


def is_readable_pdf(pdf_bytes):
    """Check if a PDF has extractable text (i.e., doesn't need OCR)."""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            text = ""
            for page in pdf.pages[:2]:
                text += (page.extract_text() or "")
            return len(text.strip()) > 100
    except Exception:
        return False
