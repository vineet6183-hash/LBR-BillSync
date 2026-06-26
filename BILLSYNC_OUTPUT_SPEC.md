# BillSync Output Specification

Use this document as a reference when building a parser for LBR law-firm invoice files. The goal is to extract line-item data from an LBR audit invoice and produce a single Excel (.xlsx) file in the exact format described below.

---

## Input: What the Source File Contains

LBR invoice files (PDF or other formats) contain:

1. **Header / metadata** — invoice-level fields such as invoice number, date, law firm name, matter, claim number, etc.
2. **Line-item tables** — rows of billed work with columns like Date, Timekeeper, Description, Hours/Units, Rate, Amount, Reduced Amount, and an audit Code.
3. **Audit code explanations** — a section titled "Explanation of Audit Codes" that maps numeric codes to text descriptions.
4. **Invoice summary** — totals for Billed, LBR Adjusted, and Law Firm Adjusted amounts.

---

## Output: Excel File Format

### File Structure

- **File type:** `.xlsx`
- **Sheet name:** `Line Items`
- **Row 1:** Header row (bold, white text on blue `#366092` background, centered, wrap-text, thin borders, row height 30)
- **Row 2+:** One row per qualifying line item

### Filtering Rule

**Only include line items where `Reduced Amount > 0`.** These are the "disputable" lines — items that were reduced during the LBR audit. All other line items are excluded from the Excel output.

---

### Column Definitions (22 columns, in order)

| # | Column Header | Source / Rule | Format | Example |
|---|--------------|---------------|--------|---------|
| 1 | **Invoice Number** | From header: regex `Invoice #(\d+)` or `Law Firm Invoice #(\d+)` | Text (numeric) | `854353` |
| 2 | **Company** | Leave blank | Text | `` |
| 3 | **User** | Leave blank | Text | `` |
| 4 | **Invoice Date** | From header: regex `Invoice Date: (\d{1,2}/\d{1,2}/\d{4})` | `MM/DD/YYYY`, centered | `02/11/2026` |
| 5 | **Working Timekeeper** | From line item: the Timekeeper ID/name column | Text | `4521` |
| 6 | **Billing Timekeeper** | Leave blank | Text | `` |
| 7 | **Description** | Leave blank | Text | `` |
| 8 | **Date of Item** | From line item: the Date column, converted to `MM/DD/YYYY` | `MM/DD/YYYY`, centered | `01/15/2026` |
| 9 | **Last Date to add Attorney Information** | Leave blank | Text | `` |
| 10 | **Appeal Status** | Leave blank | Text | `` |
| 11 | **Matter Number** | Leave blank | Text | `` |
| 12 | **Task ID** | Leave blank | Text | `` |
| 13 | **Item Type** | `"Fees"` if the line has a Timekeeper value; `"Expenses"` if Timekeeper is empty | Text | `Fees` |
| 14 | **UNITS** | From line item: Hours or Units value | Number `0.00`, centered | `2.50` |
| 15 | **RATE** | From line item: Hourly Rate (strip `$` and `,`) | Currency `$#,##0.00` | `$350.00` |
| 16 | **AMOUNT** | From line item: Billed Amount (strip `$` and `,`) | Currency `$#,##0.00` | `$875.00` |
| 17 | **Reduced Amount** | From line item: the Reduced/Adjustment amount (strip `$` and `,`) | Currency `$#,##0.00` | `$437.50` |
| 18 | **Total Invoice Amount** | Leave blank | Text | `` |
| 19 | **Narrative** | Line item Description + Audit Reason (see below) | Text, wrap-text | See below |
| 20 | **Attorney Comment** | Leave blank | Text | `` |
| 21 | **Attachment** | Leave blank | Text | `` |
| 22 | **Attachment : URL** | Leave blank | Text | `` |

### Column Widths

| Column | A | B | C | D | E | F | G | H | I | J | K | L | M | N | O | P | Q | R | S | T | U | V |
|--------|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Width  |15 |20 |15 |14 |22 |22 |15 |14 |15 |14 |18 |12 |12 |10 |12 |12 |15 |15 |60 |40 |15 |30 |

---

## Narrative Field Construction

The **Narrative** column (col 19) is built as follows:

```
<line item description text>
Audit Reason : <Code> - <Code Description>
```

Rules:
- Start with the full description text from the line item (multi-line descriptions should be joined with spaces).
- If the line item has an audit code AND a matching description from the "Explanation of Audit Codes" section, append on a new line: `Audit Reason : Code <N> - <description>`
- If the line item has an audit code but NO matching description, append: `Audit Reason : Code <N>`
- If no audit code exists, use only the description text.

**Example:**
```
Review and respond to correspondence from opposing counsel regarding discovery requests
Audit Reason : Code 12 - Excessive time for routine correspondence review
```

---

## How to Extract Data from the Input File

### Step 1: Extract Full Text

- If the file is a **readable PDF** (has selectable/extractable text): use a library like `pdfplumber` to extract text and tables directly.
- If the file is an **image-based PDF** (scanned, no text layer): render pages to images and use OCR (e.g., Tesseract).
- For **other formats** (CSV, Excel, etc.): read directly using appropriate libraries.

### Step 2: Parse Header Fields

Search the full text for these patterns:
- **Invoice Number:** `Invoice #(\d+)` or `Law Firm Invoice #(\d+)`
- **Invoice Date:** `Invoice Date: (\d{1,2}/\d{1,2}/\d{4})`
- **Matter:** `Matter: (.+)` (used for display, not placed in output columns)

### Step 3: Parse Audit Code Explanations

Look for a section starting with `"Explanation of Audit Codes"`. Extract each code-description pair:
- Pattern: lines matching `(\d+)\s+([A-Z].+)` within that section
- Build a mapping: `{ "12": "Excessive time for routine correspondence review", ... }`

### Step 4: Parse Line Items from Tables

Locate tables with headers containing `Date`, `Timekeeper`, `Description`, `Hrs`/`Units`, `Rate`, `Amount`, and optionally `Reduced` and `Code`.

For each data row:
- A new line item starts when the Date column has a valid date (`YYYY-MM-DD` or `MM/DD/YYYY`).
- If a row has no date but has description text, it is a **continuation** of the previous item's description — append it.
- Skip rows containing `Subtotal`, `Total`, or `Page`.
- Convert all dates to `MM/DD/YYYY` format.
- Strip `$` and `,` from all monetary values and convert to float.
- Extract the numeric part of the Code column (e.g., `"Code 12"` or just `"12"`).

### Step 5: Filter and Enrich

- **Filter:** Only keep items where `Reduced Amount > 0`.
- **Enrich:** For each kept item, look up its audit code in the code mapping from Step 3 and build the Narrative field.

### Step 6: Write Excel Output

- Create a workbook with a single sheet named `"Line Items"`.
- Write the 22-column header row with the styling described above.
- Write one row per filtered line item, mapping fields to columns as defined in the table above.
- Apply number formats: `$#,##0.00` for RATE, AMOUNT, Reduced Amount; `0.00` for UNITS.
- Set column widths as specified.

---

## Example Row

Given this input line item from a PDF:

| Date | Timekeeper | Description | Hrs | Rate | Amount | Reduced | Code |
|------|-----------|-------------|-----|------|--------|---------|------|
| 2026-01-15 | 4521 | Review discovery documents and prepare summary | 2.50 | $350.00 | $875.00 | $437.50 | Code 12 |

And this audit code explanation:
> 12 - Excessive time for routine document review

The output Excel row would be:

| Invoice Number | Company | User | Invoice Date | Working Timekeeper | Billing Timekeeper | Description | Date of Item | Last Date... | Appeal Status | Matter Number | Task ID | Item Type | UNITS | RATE | AMOUNT | Reduced Amount | Total Invoice Amount | Narrative | Attorney Comment | Attachment | Attachment : URL |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 854353 | | | 02/11/2026 | 4521 | | | 01/15/2026 | | | | | Fees | 2.50 | $350.00 | $875.00 | $437.50 | | Review discovery documents and prepare summary\nAudit Reason : Code 12 - Excessive time for routine document review | | | |
