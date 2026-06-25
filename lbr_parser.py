"""
LBR Invoice PDF Parser
Extracts structured data from LBR law-firm invoice PDFs using OCR.
These PDFs are vector/path-based with no extractable text layer.
"""

import re
import io
import fitz  # PyMuPDF
import pytesseract
from PIL import Image


def pdf_page_to_image(page, dpi=300):
    """Render a PyMuPDF page to a PIL Image at the given DPI."""
    pix = page.get_pixmap(dpi=dpi)
    return Image.open(io.BytesIO(pix.tobytes("png")))


def ocr_page(image):
    """Run Tesseract OCR on a PIL Image and return the text."""
    return pytesseract.image_to_string(image, config="--psm 6")


def extract_text_from_pdf(pdf_bytes):
    """Extract full OCR text from every page of a PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages_text = []
    for page in doc:
        img = pdf_page_to_image(page)
        text = ocr_page(img)
        pages_text.append(text)
    doc.close()
    return "\n".join(pages_text)


def _money(s):
    """Parse a dollar string like '$1,234.56' to float."""
    if not s:
        return 0.0
    return float(s.replace("$", "").replace(",", "").strip())


def _safe(match, group=1, default=""):
    """Safely extract a regex match group."""
    return match.group(group).strip() if match else default


def parse_header(text):
    """Extract header fields from the OCR text."""
    header = {}

    m = re.search(r"(?:Invoice|Law Firm Invoice)\s*#\s*(\d+)", text)
    header["invoice_number"] = _safe(m)

    m = re.search(r"Invoice Date:\s*(\d+/\d+/\d+)", text)
    header["invoice_date"] = _safe(m)

    m = re.search(r"Dates of Service:\s*(.+?)(?:\n|LBR)", text)
    header["service_dates"] = _safe(m)

    m = re.search(r"Pay to Law Firm:\s*\$?([\d,]+\.?\d*)", text)
    header["pay_to_law_firm"] = _money(_safe(m)) if m else 0.0

    m = re.search(r"LBR ID\s*#?\s*(\d+)", text)
    header["lbr_id"] = _safe(m)

    m = re.search(r"Audit Date:\s*(\d+/\d+/\d+)", text)
    header["audit_date"] = _safe(m)

    m = re.search(r"Law Firm:\s*(.+?)(?:\n|Tax)", text)
    header["law_firm"] = _safe(m)

    m = re.search(r"Claim Number:\s*(\d+)", text)
    header["claim_number"] = _safe(m)

    m = re.search(r"Client:\s*(.+)", text)
    header["client"] = _safe(m)

    m = re.search(r"Case Type:\s*(.+)", text)
    header["case_type"] = _safe(m)

    m = re.search(r"Adjuster:\s*(.+)", text)
    header["adjuster"] = _safe(m)

    m = re.search(r"Employer:\s*(.+)", text)
    header["employer"] = _safe(m)

    m = re.search(r"Matter:\s*(.+?)(?:\n|Date of Loss)", text, re.DOTALL)
    header["matter"] = _safe(m).replace("\n", " ")

    m = re.search(r"Date of Loss:\s*(\d+/\d+/\d+)", text)
    header["date_of_loss"] = _safe(m)

    m = re.search(r"Venue:\s*(.+)", text)
    header["venue"] = _safe(m)

    return header


def parse_invoice_summary(text):
    """Extract the Invoice Summary totals (Billed / LBR Adjusted / Law Firm Adjusted)."""
    summary = {}

    m = re.search(r"Billed\s+\$?([\d,]+\.?\d*)\s+\$?([\d,]+\.?\d*)\s+\$?([\d,]+\.?\d*)", text)
    if m:
        summary["billed_total"] = _money(m.group(1))
        summary["billed_fees"] = _money(m.group(2))
        summary["billed_expenses"] = _money(m.group(3))

    m = re.search(r"LBR Adjusted\s+\$?([\d,]+\.?\d*)\s+\$?([\d,]+\.?\d*)\s+\$?([\d,]+\.?\d*)", text)
    if m:
        summary["lbr_adjusted_total"] = _money(m.group(1))
        summary["lbr_adjusted_fees"] = _money(m.group(2))
        summary["lbr_adjusted_expenses"] = _money(m.group(3))

    m = re.search(r"Law Firm Adjusted\s+\$?([\d,]+\.?\d*)", text)
    if m:
        summary["law_firm_adjusted"] = _money(m.group(1))

    m = re.search(r"Total Billed to Date:\s*\$?([\d,]+\.?\d*)", text)
    if m:
        summary["total_billed_to_date"] = _money(m.group(1))

    m = re.search(r"After Audit:\s*\$?([\d,]+\.?\d*)", text)
    if m:
        summary["after_audit"] = _money(m.group(1))

    return summary


def parse_line_items(text, section_name):
    """
    Parse line items from a named section (Disputable Lines or Remaining Lines).
    Returns a list of dicts with: date, timekeeper, description, hours, rate, amount,
    and optionally reduced + code for Disputable Lines.
    """
    is_disputable = "disputable" in section_name.lower()

    pattern = re.compile(
        r"(\d{4}-\d{2}-\d{2})\s+(\d{4})\s+"
        r"(.+?)\s+"
        r"(\d+\.\d+)\s+\$?([\d,]+\.?\d*)\s+\$?([\d,]+\.?\d*)"
        + (r"\s+\$?([\d,]+\.?\d*)\s+(Code\s*\d+)" if is_disputable else r""),
        re.DOTALL,
    )

    # Extract the relevant section text
    if is_disputable:
        sec_match = re.search(
            r"Disputable Lines:?\s*\n(.*?)(?=Explanation of Audit|Remaining Lines|$)",
            text, re.DOTALL | re.IGNORECASE,
        )
    else:
        sec_match = re.search(
            r"Remaining Lines:?\s*\n(.*?)$",
            text, re.DOTALL | re.IGNORECASE,
        )

    if not sec_match:
        return []

    section_text = sec_match.group(1)
    items = []

    # More flexible line-by-line parsing
    lines = section_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        date_match = re.match(r"(\d{4}-\d{2}-\d{2})\s+(\d{3,4})\b", line)
        if not date_match:
            i += 1
            continue

        date = date_match.group(1)
        timekeeper = date_match.group(2)
        rest = line[date_match.end():].strip()

        # Collect continuation lines (description may span multiple lines)
        i += 1
        while i < len(lines):
            next_line = lines[i].strip()
            if re.match(r"\d{4}-\d{2}-\d{2}", next_line):
                break
            if re.match(r"(Accept|Begin|Cancel|Explanation|Remaining|Disputable)", next_line, re.IGNORECASE):
                break
            if not next_line:
                i += 1
                continue
            rest += " " + next_line
            i += 1

        # Extract numbers from end of combined text
        if is_disputable:
            nums = re.findall(r"\$?([\d,]+\.\d{2})", rest)
            code_m = re.search(r"(Code\s*\d+)", rest)
            code = code_m.group(1) if code_m else ""

            # Remove numbers and code from description
            desc = rest
            for n in nums:
                desc = desc.replace("$" + n, "").replace(n, "")
            if code:
                desc = desc.replace(code, "")
            desc = re.sub(r"\s+", " ", desc).strip()

            if len(nums) >= 3:
                hours_m = re.search(r"(\d+\.\d+)\s+\$", rest)
                hours = float(hours_m.group(1)) if hours_m else 0.0
                rate = _money(nums[-3]) if len(nums) >= 3 else 0.0
                amount = _money(nums[-2]) if len(nums) >= 2 else 0.0
                reduced = _money(nums[-1]) if len(nums) >= 1 else 0.0

                if rate > 100:
                    items.append({
                        "date": date,
                        "timekeeper": timekeeper,
                        "description": desc,
                        "hours": hours,
                        "rate": rate,
                        "amount": amount,
                        "reduced": reduced,
                        "code": code,
                    })
        else:
            nums = re.findall(r"\$?([\d,]+\.\d{2})", rest)
            desc = rest
            for n in nums:
                desc = desc.replace("$" + n, "").replace(n, "")
            desc = re.sub(r"\s+", " ", desc).strip()

            if len(nums) >= 2:
                hours_m = re.search(r"(\d+\.\d+)\s+\$", rest)
                hours = float(hours_m.group(1)) if hours_m else 0.0
                rate = _money(nums[-2])
                amount = _money(nums[-1])

                if rate > 100:
                    items.append({
                        "date": date,
                        "timekeeper": timekeeper,
                        "description": desc,
                        "hours": hours,
                        "rate": rate,
                        "amount": amount,
                    })

    return items


def parse_audit_codes(text):
    """Extract audit code explanations."""
    codes = {}
    sec = re.search(
        r"Explanation of Audit Codes:?\s*\n(.*?)(?=Remaining Lines|Disputable Lines|$)",
        text, re.DOTALL | re.IGNORECASE,
    )
    if sec:
        for m in re.finditer(r"(\d+)\s+(.+)", sec.group(1)):
            code_num = m.group(1).strip()
            desc = m.group(2).strip()
            if desc and not re.match(r"Date of|Service|Timekeeper|Hrs|Hourly", desc):
                codes[code_num] = desc
    return codes


def parse_lbr_invoice(pdf_bytes):
    """
    Main entry point: parse an LBR invoice PDF into structured data.
    Returns a dict with: header, summary, disputable_lines, remaining_lines, audit_codes.
    """
    text = extract_text_from_pdf(pdf_bytes)

    header = parse_header(text)
    summary = parse_invoice_summary(text)
    audit_codes = parse_audit_codes(text)
    disputable = parse_line_items(text, "Disputable Lines")
    remaining = parse_line_items(text, "Remaining Lines")

    # Enrich disputable lines with audit code descriptions
    for item in disputable:
        code_num = re.search(r"(\d+)", item.get("code", ""))
        if code_num and code_num.group(1) in audit_codes:
            item["code_description"] = audit_codes[code_num.group(1)]

    return {
        "header": header,
        "summary": summary,
        "disputable_lines": disputable,
        "remaining_lines": remaining,
        "audit_codes": audit_codes,
        "raw_text": text,
    }
