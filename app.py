"""
LBR Extraction to BillSync — Streamlit App
Upload LBR law-firm invoice PDFs, extract structured data via OCR,
and download the results as a BillSync-format Excel file.
"""

import streamlit as st
import pandas as pd
from datetime import datetime

from lbr_parser import parse_lbr_invoice
from readable_parser import parse_lbr_invoice_readable, is_readable_pdf
from excel_generator import generate_billsync_excel

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="LBR Extraction to BillSync",
    page_icon="📄",
    layout="wide",
)

# ── Password gate ─────────────────────────────────────────────────────────────
PASSWORD = st.secrets.get("app_password", "ScanLogic2026")

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.markdown(
        """
        <div style="display:flex;justify-content:center;align-items:center;min-height:60vh;">
        <div style="text-align:center;max-width:420px;">
        <h1 style="color:#1b2a4a;margin-bottom:4px;">LBR Extraction to BillSync</h1>
        <p style="color:#64748b;font-size:14px;margin-bottom:28px;">
        Enter the access password to continue.</p>
        </div></div>
        """,
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns([1, 1, 1])
    with col2:
        pwd = st.text_input("Password", type="password", label_visibility="collapsed",
                            placeholder="Enter password...")
        if st.button("Unlock", use_container_width=True, type="primary"):
            if pwd == PASSWORD:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Incorrect password.")
    st.stop()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📄 LBR to BillSync")
    st.divider()
    uploaded_files = st.file_uploader(
        "Upload LBR Invoice PDF(s)",
        type=["pdf"],
        accept_multiple_files=True,
        help="Upload one or more LBR law-firm invoice PDFs for extraction.",
    )
    st.divider()
    if uploaded_files:
        process_clicked = st.button("Process Files", use_container_width=True, type="primary")
    st.divider()
    st.caption("LBR Extraction to BillSync v1.0")

# ── Main ──────────────────────────────────────────────────────────────────────
st.title("LBR Extraction to BillSync")

if not uploaded_files:
    st.info("Upload one or more LBR invoice PDFs in the sidebar to begin.")
    st.stop()

if "parsed_invoices" not in st.session_state:
    st.session_state.parsed_invoices = None

if process_clicked:
    parsed = []
    progress = st.progress(0, text="Processing invoices...")

    for idx, file in enumerate(uploaded_files):
        progress.progress(
            (idx) / len(uploaded_files),
            text=f"Processing {file.name}  ({idx + 1}/{len(uploaded_files)})...",
        )
        try:
            pdf_bytes = file.read()
            if is_readable_pdf(pdf_bytes):
                data = parse_lbr_invoice_readable(pdf_bytes)
                data["_parse_mode"] = "Readable (Direct)"
            else:
                data = parse_lbr_invoice(pdf_bytes)
                data["_parse_mode"] = "OCR (Tesseract)"
            data["_filename"] = file.name
            parsed.append(data)
        except Exception as e:
            st.error(f"Failed to parse **{file.name}**: {e}")

    progress.progress(1.0, text="Done!")
    st.session_state.parsed_invoices = parsed

parsed_invoices = st.session_state.parsed_invoices

if not parsed_invoices:
    st.info("Upload PDFs and click **Process Files** in the sidebar to begin.")
    st.stop()

# ── Summary cards ─────────────────────────────────────────────────────────────
total_disputable = sum(len(inv.get("disputable_lines", [])) for inv in parsed_invoices)
total_remaining = sum(len(inv.get("remaining_lines", [])) for inv in parsed_invoices)

cols = st.columns(4)
cols[0].metric("Invoices Parsed", len(parsed_invoices))
cols[1].metric("Disputable Lines", total_disputable)
cols[2].metric("Remaining Lines", total_remaining)
cols[3].metric(
    "Total Reduction",
    f"${sum(inv.get('summary', {}).get('lbr_adjusted_total', 0) for inv in parsed_invoices):,.2f}",
)

st.divider()

# ── Per-invoice detail tabs ───────────────────────────────────────────────────
tab_names = [inv.get("header", {}).get("invoice_number", f"Invoice {i+1}")
             for i, inv in enumerate(parsed_invoices)]
tabs = st.tabs(tab_names)

for tab, inv in zip(tabs, parsed_invoices):
    with tab:
        header = inv.get("header", {})
        summary = inv.get("summary", {})

        parse_mode = inv.get("_parse_mode", "Unknown")
        st.caption(f"Parse mode: **{parse_mode}**")

        # Header info
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"**Invoice #:** {header.get('invoice_number', 'N/A')}")
        c1.markdown(f"**Invoice Date:** {header.get('invoice_date', 'N/A')}")
        c1.markdown(f"**Service Dates:** {header.get('service_dates', 'N/A')}")

        c2.markdown(f"**LBR ID:** {header.get('lbr_id', 'N/A')}")
        c2.markdown(f"**Audit Date:** {header.get('audit_date', 'N/A')}")
        c2.markdown(f"**Claim #:** {header.get('claim_number', 'N/A')}")

        c3.markdown(f"**Client:** {header.get('client', 'N/A')}")
        c3.markdown(f"**Adjuster:** {header.get('adjuster', 'N/A')}")
        c3.markdown(f"**Pay to Law Firm:** ${header.get('pay_to_law_firm', 0):,.2f}")

        # Invoice Summary
        st.markdown("##### Invoice Summary")
        sum_data = {
            "": ["Billed", "LBR Adjusted", "Law Firm Adjusted"],
            "Totals": [
                f"${summary.get('billed_total', 0):,.2f}",
                f"${summary.get('lbr_adjusted_total', 0):,.2f}",
                f"${summary.get('law_firm_adjusted', 0):,.2f}",
            ],
            "Fees": [
                f"${summary.get('billed_fees', 0):,.2f}",
                f"${summary.get('lbr_adjusted_fees', 0):,.2f}",
                "—",
            ],
            "Expenses": [
                f"${summary.get('billed_expenses', 0):,.2f}",
                f"${summary.get('lbr_adjusted_expenses', 0):,.2f}",
                "—",
            ],
        }
        st.dataframe(pd.DataFrame(sum_data), hide_index=True, use_container_width=True)

        # Disputable Lines
        disp = inv.get("disputable_lines", [])
        if disp:
            st.markdown("##### Disputable Lines")
            df_d = pd.DataFrame(disp)
            col_order = ["date", "timekeeper", "description", "hours", "rate", "amount", "reduced", "code"]
            df_d = df_d.reindex(columns=[c for c in col_order if c in df_d.columns])
            st.dataframe(df_d, hide_index=True, use_container_width=True)
        else:
            st.info("No disputable lines found in this invoice.")

        # Remaining Lines
        rem = inv.get("remaining_lines", [])
        if rem:
            st.markdown("##### Remaining Lines")
            df_r = pd.DataFrame(rem)
            col_order_r = ["date", "timekeeper", "description", "hours", "rate", "amount"]
            df_r = df_r.reindex(columns=[c for c in col_order_r if c in df_r.columns])
            st.dataframe(df_r, hide_index=True, use_container_width=True)

        # Audit codes
        codes = inv.get("audit_codes", {})
        if codes:
            st.markdown("##### Audit Codes")
            st.dataframe(
                pd.DataFrame(
                    [{"Code": k, "Description": v} for k, v in codes.items()]
                ),
                hide_index=True,
                use_container_width=True,
            )

        # Raw OCR (collapsed)
        with st.expander("Raw OCR Text"):
            st.text(inv.get("raw_text", ""))

# ── BillSync download ─────────────────────────────────────────────────────────
st.divider()
st.subheader("Download BillSync Excel")

if total_disputable == 0:
    st.warning("No disputable line items found — BillSync Excel would be empty.")
else:
    excel_bytes = generate_billsync_excel(parsed_invoices)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"LBR_BillSync_{timestamp}.xlsx"

    st.download_button(
        label=f"Download BillSync Excel  ({total_disputable} line items)",
        data=excel_bytes,
        file_name=filename,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )
