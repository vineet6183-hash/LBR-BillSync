"""
BillSync Excel Generator for LBR Invoices
Generates Excel output in the 22-column BillSync format.
"""

import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

BILLSYNC_HEADERS = [
    "Invoice Number",
    "Company",
    "User",
    "Invoice Date",
    "Working Timekeeper",
    "Billing Timekeeper",
    "Description",
    "Date of Item",
    "Last Date to add Attorney Information",
    "Appeal Status",
    "Matter Number",
    "Task ID",
    "Item Type",
    "UNITS",
    "RATE",
    "AMOUNT",
    "Reduced Amount",
    "Total Invoice Amount",
    "Narrative",
    "Attorney Comment",
    "Attachment",
    "Attachment : URL",
]


def generate_billsync_excel(parsed_invoices):
    """
    Generate a BillSync-format Excel workbook from a list of parsed LBR invoices.
    Only Disputable Lines (items with reductions) are included.

    Args:
        parsed_invoices: list of dicts returned by parse_lbr_invoice()

    Returns:
        bytes — the .xlsx file content
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Line Items"

    # ── Header row styling ────────────────────────────────────────────────────
    hdr_font = Font(bold=True, size=11, color="FFFFFF")
    hdr_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    for col, title in enumerate(BILLSYNC_HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = hdr_align
        cell.border = thin_border
    ws.row_dimensions[1].height = 30

    # ── Data rows ─────────────────────────────────────────────────────────────
    row_idx = 2
    for inv in parsed_invoices:
        header = inv.get("header", {})
        invoice_number = header.get("invoice_number", "")
        invoice_date = header.get("invoice_date", "")
        audit_codes = inv.get("audit_codes", {})

        for item in inv.get("disputable_lines", []):
            reduced = item.get("reduced", 0)
            if reduced <= 0:
                continue

            # Build narrative
            desc = item.get("description", "")
            code_desc = item.get("code_description", "")
            code = item.get("code", "")
            narrative = desc
            if code and code_desc:
                narrative += f"\nAudit Reason : {code} - {code_desc}"
            elif code:
                narrative += f"\nAudit Reason : {code}"

            tk = item.get("timekeeper", "")
            item_type = "Fees" if tk else "Expenses"

            values = [
                invoice_number,                 # 1  Invoice Number
                "",                             # 2  Company
                "",                             # 3  User
                invoice_date,                   # 4  Invoice Date
                tk,                             # 5  Working Timekeeper
                "",                             # 6  Billing Timekeeper
                "",                             # 7  Description
                item.get("date", ""),           # 8  Date of Item
                "",                             # 9  Last Date
                "",                             # 10 Appeal Status
                "",                             # 11 Matter Number
                "",                             # 12 Task ID
                item_type,                      # 13 Item Type
                item.get("hours", 0),           # 14 UNITS
                item.get("rate", 0),            # 15 RATE
                item.get("amount", 0),          # 16 AMOUNT
                reduced,                        # 17 Reduced Amount
                "",                             # 18 Total Invoice Amount
                narrative,                      # 19 Narrative
                "",                             # 20 Attorney Comment
                "",                             # 21 Attachment
                "",                             # 22 Attachment : URL
            ]

            for col, val in enumerate(values, start=1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                if col in (15, 16, 17):
                    cell.number_format = "$#,##0.00"
                if col == 14:
                    cell.number_format = "0.00"
                if col in (4, 8, 14):
                    cell.alignment = Alignment(horizontal="center")

            row_idx += 1

    # ── Column widths ─────────────────────────────────────────────────────────
    widths = {
        "A": 15, "B": 20, "C": 15, "D": 14, "E": 22, "F": 22,
        "G": 15, "H": 14, "I": 15, "J": 14, "K": 18, "L": 12,
        "M": 12, "N": 10, "O": 12, "P": 12, "Q": 15, "R": 15,
        "S": 60, "T": 40, "U": 15, "V": 30,
    }
    for col_letter, w in widths.items():
        ws.column_dimensions[col_letter].width = w

    # ── Write to bytes ────────────────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
