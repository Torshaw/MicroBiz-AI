"""Who owes the shop money. Record repayments and send WhatsApp reminders."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from messages import debt_reminder_message, whatsapp_link
from queries import SaleError, list_debtors, record_payment
from views.common import render_banner


def render() -> None:
    st.title("Debts")
    render_banner()
    st.caption(
        "Credit sales you record are tracked here until the customer pays. "
        "Totals are calculated in SQL from sales and repayments."
    )

    debtors = list_debtors()
    if not debtors:
        st.success("Nobody owes the shop money right now.")
        return

    owed_col, count_col = st.columns(2)
    owed_col.metric("Total owed to you", naira(sum(d["owed"] for d in debtors)))
    count_col.metric("Customers owing", len(debtors))

    frame = pd.DataFrame(debtors)
    frame["Credit given"] = frame["credit_given"].map(naira)
    frame["Repaid"] = frame["repaid"].map(naira)
    frame["Still owes"] = frame["owed"].map(naira)
    frame["Record"] = frame["is_demo"].map(record_label)
    frame = frame.rename(columns={"customer": "Customer", "last_sale": "Last credit sale"})
    st.dataframe(
        frame[["Customer", "Credit given", "Repaid", "Still owes", "Last credit sale", "Record"]],
        hide_index=True,
        width="stretch",
    )

    names = [d["customer"] for d in debtors]
    owed_by_name = {d["customer"]: d["owed"] for d in debtors}

    st.subheader("Record a repayment")
    with st.form("record-payment", clear_on_submit=True):
        customer = st.selectbox(
            "Customer", names, format_func=lambda n: f"{n} — owes {naira(owed_by_name[n])}"
        )
        amount = st.number_input("Amount received (₦)", min_value=1, step=500, value=1000)
        submitted = st.form_submit_button("Record payment", type="primary")

    if submitted:
        try:
            result = record_payment(customer, int(amount))
        except SaleError as error:
            st.error(str(error))
        except Exception:
            st.error("The payment could not be saved.")
        else:
            left = result["remaining_owed"]
            st.success(
                f"Recorded {naira(result['amount'])} from {result['customer']}. "
                + (f"Still owes {naira(left)}." if left else "Fully paid.")
            )

    st.subheader("Send a reminder")
    chosen = st.selectbox("Customer to remind", names, key="reminder_customer")
    text = debt_reminder_message(chosen, owed_by_name[chosen])
    st.code(text, language=None)
    st.link_button("📲 Send on WhatsApp", whatsapp_link(text))
