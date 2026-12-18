import re
from datetime import date
import streamlit as st

st.set_page_config(page_title="Quote & Invoice Chaser", page_icon="🧾", layout="wide")
st.title("Quote & Invoice Chaser")
st.caption("Turn messy WhatsApp chats & voice notes into quotes, receipts, and polite reminders")

if "invoices" not in st.session_state:
    st.session_state.invoices = []

col1, col2 = st.columns(2)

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
        "Messy Chat / Transcript (format: 2x Item @ 15000)",
        "2x Ankara bundle @ 18500\n1x Waybill dispatch fee @ 4500\n3x Lace yard @ 6000",
        height=140,
    )
    tone = st.selectbox("Reminder Tone", ["Friendly Nudge", "Due Today", "Polite Final Check-in"])
    status = st.selectbox("Status", ["Draft", "Sent", "Paid"], index=1)

    if st.button("Generate Quote / Receipt", type="primary"):
        items = []
        for line in transcript.splitlines():
            m = re.search(r"(\d+)\s*x?\s+(.+?)\s+@\s*([\d,]+)", line.strip(), re.I)
            if m:
                qty = int(m.group(1))
                name = m.group(2).strip()
                price = int(m.group(3).replace(",", ""))
                items.append({"Item": name, "Qty": qty, "Unit": price, "Amount": qty * price})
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
            st.download_button(
                "Download Receipt (.txt)",
                data=receipt_text,
                file_name=f"{cur['id'].strip('#').lower()}-receipt.txt",
                mime="text/plain",
            )

        if cur["status"] == "Paid":
            msg = f"Hi {cur['buyer']}, thank you for your payment of {total_str} for {cur['id']} at {cur['biz']}! Your receipt is ready."
        elif tone == "Due Today":
            msg = f"Hi {cur['buyer']}, quick heads-up that {cur['id']} ({total_str}) from {cur['biz']} is due today. Pay to {cur['bank_name']} {cur['acct_num']} ({cur['acct_name']})."
        elif tone == "Polite Final Check-in":
            msg = f"Hi {cur['buyer']}, following up on {cur['id']} ({total_str}) from {cur['biz']}. Bank details: {cur['bank_name']} {cur['acct_num']} ({cur['acct_name']})."
        else:
            msg = f"Hi {cur['buyer']}, hope your day is going well! Friendly reminder on {cur['id']} ({total_str}) from {cur['biz']}."

        st.text_area("Reminder Message (use copy icon in box or select all)", msg, height=110)
        st.link_button("Open in WhatsApp", f"https://wa.me/{cur['phone']}?text={msg.replace(' ', '%20')}")
    else:
        st.info("Click **Generate Quote / Receipt** to preview an invoice and chaser.")

if st.session_state.invoices:
    st.divider()
    st.subheader("Recent Invoices (Session)")
    st.table([
        {"Invoice": x["id"], "Buyer": x["buyer"], "Total": f"{x['currency']}{x['total']:,}", "Status": x["status"]}
        for x in st.session_state.invoices[:6]
    ])

