import re
from datetime import date
from urllib.parse import quote
import io
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont
import streamlit as st

st.set_page_config(page_title="Quote & Invoice Chaser", page_icon="🧾", layout="wide")
st.title("Quote & Invoice Chaser")
st.caption("Turn messy WhatsApp chats & voice notes into quotes, receipts, and polite reminders")

if "invoices" not in st.session_state:
    st.session_state.invoices = []

CHATTER_RE = re.compile(
    r"^(hi|hello|hey|good\s+(morning|afternoon|evening)|pls|please|ok|okay|noted|thanks|thank you|how much|avail|available)\b",
    re.I,
)


def parse_amount(raw: str) -> int | None:
    cleaned = raw.strip().lower().replace(",", "").replace("₦", "").replace("ngn", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k)?", cleaned)
    if not m:
        return None
    val = float(m.group(1))
    if m.group(2) == "k":
        val *= 1000
    return int(round(val))


def parse_messy_transcript(transcript: str):
    items = []
    skipped = []

    for raw_line in transcript.splitlines():
        line = re.sub(r"^\s*[-*•\d.)]+\s*", "", raw_line.strip())
        line = re.sub(r"\b(pcs?|pieces?|units?|qty|each|per\s+one|naira)\b", "", line, flags=re.I)
        line = re.sub(r"\s+", " ", line).strip(" ,;:-")

        if not line:
            continue
        if CHATTER_RE.match(line) and "@" not in line and "₦" not in line and "k" not in line.lower():
            skipped.append(raw_line.strip())
            continue

        # Pattern 1: "2x Ankara bundle @ 18500" or "2 Ankara bundle @ 18.5k"
        m = re.search(
            r"^(?:(\d+)\s*x?\s+)?(.+?)\s*(?:@|at|=|-|:)\s*[₦$]?\s*(\d+(?:,\d{3})*(?:\.\d+)?\s*k?)$",
            line,
            re.I,
        )
        if m:
            qty = int(m.group(1)) if m.group(1) else 1
            name = m.group(2).strip(" -–—:,")
            unit = parse_amount(m.group(3))
            if name and unit is not None:
                items.append({"Item": name, "Qty": qty, "Unit": unit, "Amount": qty * unit})
                continue

        # Pattern 2: "Ankara bundle - 2 - 18500" or "2 bundles 18500"
        m = re.search(
            r"^(.+?)\s+(?:x\s*)?(\d+)\s+(?:[₦$]?\s*)?(\d+(?:,\d{3})*(?:\.\d+)?\s*k?)$",
            line,
            re.I,
        )
        if m:
            name = m.group(1).strip(" -–—:,")
            qty = int(m.group(2))
            unit = parse_amount(m.group(3))
            if name and unit is not None and qty <= 500:
                items.append({"Item": name, "Qty": qty, "Unit": unit, "Amount": qty * unit})
                continue

        # Pattern 3: Standalone priced line like "Waybill dispatch fee 4500" or "₦4,500 waybill"
        m = re.search(r"(?:[₦$]|ngn)\s*(\d+(?:,\d{3})*(?:\.\d+)?\s*k?)", line, re.I)
        if m:
            unit = parse_amount(m.group(1))
            name = re.sub(r"(?:[₦$]|ngn)\s*\d+(?:,\d{3})*(?:\.\d+)?\s*k?", "", line, flags=re.I).strip(" -–—:,")
            if unit is not None:
                items.append({"Item": name or "Order item", "Qty": 1, "Unit": unit, "Amount": unit})
                continue

        skipped.append(raw_line.strip())

    return items, skipped



def _pdf_safe(text: object) -> str:
    s = str(text)
    replacements = {
        "?": "NGN ",
        "?": "-",
        "?": "-",
        "?": "|",
        "?": "'",
        "?": "'",
        "?": '"',
        "?": '"',
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def build_receipt_pdf(cur: dict) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    raw_curr = str(cur.get("currency", "NGN")).strip()
    c = "NGN " if ("?" in raw_curr or raw_curr.upper() == "NGN") else f"{raw_curr} "
    doc_type = "RECEIPT" if cur.get("status") == "Paid" else "QUOTE / INVOICE"

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _pdf_safe(f"{cur['biz']} - {doc_type}"), ln=True)

    pdf.set_font("Helvetica", "", 11)
    pdf.cell(
        0,
        7,
        _pdf_safe(f"Invoice ID: {cur['id']}   |   Date: {date.today().isoformat()}   |   Status: {cur['status']}"),
        ln=True,
    )
    pdf.cell(0, 7, _pdf_safe(f"Bill to: {cur['buyer']}"), ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 8, "Item", border=1)
    pdf.cell(20, 8, "Qty", border=1, align="C")
    pdf.cell(35, 8, "Unit", border=1, align="R")
    pdf.cell(40, 8, "Amount", border=1, align="R", ln=True)

    pdf.set_font("Helvetica", "", 10)
    for it in cur["items"]:
        pdf.cell(95, 8, _pdf_safe(str(it["Item"])[:48]), border=1)
        pdf.cell(20, 8, _pdf_safe(it["Qty"]), border=1, align="C")
        pdf.cell(35, 8, _pdf_safe(f"{c}{it['Unit']:,}"), border=1, align="R")
        pdf.cell(40, 8, _pdf_safe(f"{c}{it['Amount']:,}"), border=1, align="R", ln=True)

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 10, _pdf_safe(f"Total: {c}{cur['total']:,}"), align="R", ln=True)

    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        8,
        _pdf_safe(f"Pay via Bank Transfer: {cur['bank_name']}  |  {cur['acct_num']}  |  {cur['acct_name']}"),
        ln=True,
    )

    return bytes(pdf.output())

def build_receipt_png(cur: dict) -> bytes:
    c = "NGN " if cur["currency"] == "?" else cur["currency"]
    doc_type = "RECEIPT" if cur["status"] == "Paid" else "QUOTE / INVOICE"

    width = 900
    row_h = 44
    height = 380 + max(1, len(cur["items"])) * row_h

    img = Image.new("RGB", (width, height), "#FAF8F5")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    y = 32
    draw.text((40, y), f"{cur['biz']} ? {doc_type} ({cur['id']})", fill="#111827", font=font)
    y += 28
    draw.text((40, y), f"Buyer: {cur['buyer']}   |   Date: {date.today().isoformat()}   |   Status: {cur['status']}", fill="#374151", font=font)
    y += 36

    draw.line([(40, y), (width - 40, y)], fill="#D1D5DB", width=2)
    y += 14
    draw.text((40, y), "ITEM", fill="#111827", font=font)
    draw.text((500, y), "QTY", fill="#111827", font=font)
    draw.text((610, y), "UNIT", fill="#111827", font=font)
    draw.text((740, y), "AMOUNT", fill="#111827", font=font)
    y += 28

    for it in cur["items"]:
        draw.text((40, y), str(it["Item"])[:42], fill="#1F2937", font=font)
        draw.text((500, y), str(it["Qty"]), fill="#1F2937", font=font)
        draw.text((610, y), f"{c}{it['Unit']:,}", fill="#1F2937", font=font)
        draw.text((740, y), f"{c}{it['Amount']:,}", fill="#1F2937", font=font)
        y += row_h

    y += 10
    draw.line([(40, y), (width - 40, y)], fill="#111827", width=2)
    y += 20
    draw.text((640, y), f"TOTAL: {c}{cur['total']:,}", fill="#111827", font=font)
    y += 44
    draw.text(
        (40, y),
        f"Bank Transfer: {cur['bank_name']} ? {cur['acct_num']} ? {cur['acct_name']}",
        fill="#374151",
        font=font,
    )
    y += 32
    draw.text((40, y), "Generated via Quote & Invoice Chaser", fill="#6B7280", font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

col1, col2 = st.columns(2)

sample_chat = (
    "Hey sis, pls confirm this order:\n"
    "2x Ankara bundle @ 18500\n"
    "Waybill dispatch fee - 4.5k\n"
    "3 Lace yard, 6000 each\n"
    "Will transfer by evening"
)

with col1:
    biz = st.text_input("Business Name", "Ada's Fabrics & Logistics")
    currency = st.selectbox("Currency", ["₦", "$"])
    buyer = st.text_input("Buyer Name", "Chinedu")
    phone = st.text_input("Buyer WhatsApp (digits)", "2348030000000")

    st.markdown("**Bank Transfer Details (for invoice/receipt)**")
    b_col1, b_col2, b_col3 = st.columns(3)
    with b_col1:
        bank_name = st.text_input("Bank", "GTBank")
    with b_col2:
        acct_num = st.text_input("Account No.", "0123456789")
    with b_col3:
        acct_name = st.text_input("Account Name", "Ada Fabrics Nig")

    transcript = st.text_area(
        "Messy Chat / Transcript",
        sample_chat,
        height=150,
    )
    tone = st.selectbox("Reminder Tone", ["Friendly Nudge", "Due Today", "Polite Final Check-in"])
    status = st.selectbox("Status", ["Draft", "Sent", "Paid"], index=1)

    if st.button("Generate Quote / Receipt", type="primary"):
        items, skipped = parse_messy_transcript(transcript)
        total = sum(x["Amount"] for x in items)
        inv_id = f"#INV-{100 + len(st.session_state.invoices) + 1}"
        st.session_state.current = {
            "id": inv_id,
            "biz": biz,
            "buyer": buyer,
            "phone": re.sub(r"\D", "", phone),
            "currency": currency,
            "bank_name": bank_name.strip(),
            "acct_num": acct_num.strip(),
            "acct_name": acct_name.strip(),
            "items": items,
            "skipped": skipped,
            "total": total,
            "status": status,
            "tone": tone,
        }
        st.session_state.invoices.insert(0, st.session_state.current)

with col2:
    cur = st.session_state.get("current")
    if cur:
        c = cur["currency"]
        doc_type = "RECEIPT" if cur["status"] == "Paid" else "QUOTE / INVOICE"
        st.subheader(f"{cur['id']} — {cur['biz']} ({doc_type})")
        st.write(f"**Bill to:** {cur['buyer']} | **Date:** {date.today().isoformat()} | **Status:** {cur['status']}")

        if cur["items"]:
            st.dataframe(cur["items"], width="stretch", hide_index=True)
        else:
            st.warning("No priced line items matched yet. Try formats like `2x Ankara @ 18500` or `Waybill - 4.5k`.")

        if cur.get("skipped"):
            st.caption("Ignored / non-item chat lines: " + " | ".join(cur["skipped"]))

        total_str = f"{c}{cur['total']:,}"
        st.markdown(f"### Total: {total_str}")

        st.info(
            f"**Pay via Bank Transfer:** {cur['bank_name']} · **{cur['acct_num']}** · {cur['acct_name']}"
        )

        lines = [
            f"{cur['biz']} — {doc_type} {cur['id']}",
            f"Buyer: {cur['buyer']} | Status: {cur['status']}",
            "Items:",
        ]
        for it in cur["items"]:
            lines.append(f"- {it['Qty']}x {it['Item']} @ {c}{it['Unit']:,} = {c}{it['Amount']:,}")
        lines.append(f"Total: {total_str}")
        lines.append(f"Bank: {cur['bank_name']} | {cur['acct_num']} | {cur['acct_name']}")
        receipt_text = "\n".join(lines)

        with st.expander("Copyable Quote / Receipt Text", expanded=False):
            st.code(receipt_text, language="text")
            receipt_stem = cur['id'].strip('#').lower()
            d1, d2, d3 = st.columns(3)
            with d1:
                st.download_button('Download (.txt)', data=receipt_text, file_name=receipt_stem + '-receipt.txt', mime='text/plain')
            with d2:
                st.download_button('Download (.pdf)', data=build_receipt_pdf(cur), file_name=receipt_stem + '-receipt.pdf', mime='application/pdf')
            with d3:
                st.download_button('Download (.png)', data=build_receipt_png(cur), file_name=receipt_stem + '-receipt.png', mime='image/png')

        if cur["status"] == "Paid":
            msg = f"Hi {cur['buyer']}, thank you for your payment of {total_str} for {cur['id']} at {cur['biz']}! Your receipt is ready."
        elif tone == "Due Today":
            msg = f"Hi {cur['buyer']}, quick heads-up that {cur['id']} ({total_str}) from {cur['biz']} is due today. Pay to {cur['bank_name']} {cur['acct_num']} ({cur['acct_name']})."
        elif tone == "Polite Final Check-in":
            msg = f"Hi {cur['buyer']}, following up on {cur['id']} ({total_str}) from {cur['biz']}. Bank details: {cur['bank_name']} {cur['acct_num']} ({cur['acct_name']})."
        else:
            msg = f"Hi {cur['buyer']}, hope your day is going well! Friendly reminder on {cur['id']} ({total_str}) from {cur['biz']}."

        st.text_area("Reminder Message (use copy icon in box or select all)", msg, height=110)
        st.link_button("Open in WhatsApp", f"https://wa.me/{cur['phone']}?text={quote(msg)}")
    else:
        st.info("Click **Generate Quote / Receipt** to preview an invoice and chaser.")

if st.session_state.invoices:
    st.divider()
    st.subheader("Recent Invoices (Session)")
    st.table([
        {"Invoice": x["id"], "Buyer": x["buyer"], "Total": f"{x['currency']}{x['total']:,}", "Status": x["status"]}
        for x in st.session_state.invoices[:6]
    ])
