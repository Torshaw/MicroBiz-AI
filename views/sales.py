"""Record a sale (paid, on credit, or part-paid) and reduce the quantity on hand."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from queries import SaleError, list_products, list_recent_sales, parse_quantity, record_sale
from views.common import render_banner

PAYMENT_OPTIONS = ["Paid in full", "On credit (pays later)", "Part payment"]


def render() -> None:
    st.title("Sales")
    render_banner()
    st.caption("Tip: you can also just tell the AI Assistant what you sold, in English or Pidgin.")

    products = list_products()
    if not products:
        st.warning("Add products to inventory before recording a sale.")
        return

    labels = {
        product["id"]: (
            f"{product['name']} — {product['quantity']} available — "
            f"{naira(product['selling_price'])}"
        )
        for product in products
    }
    by_id = {product["id"]: product for product in products}

    with st.form("record-sale", clear_on_submit=True):
        product_id = st.selectbox("Product", options=list(labels), format_func=labels.get)
        quantity = st.number_input("Quantity", min_value=1, step=1, value=1)
        customer = st.text_input("Customer name (needed for credit or part payment)")
        payment = st.radio("Payment", PAYMENT_OPTIONS, horizontal=True)
        paid_now = st.number_input(
            "Amount paid now (₦) — only used for part payment", min_value=0, step=100, value=0
        )
        selected = by_id[product_id]

        try:
            units = parse_quantity(quantity)
        except SaleError as error:
            st.caption(str(error))
        else:
            st.caption(
                f"Preview: {units} × {naira(selected['selling_price'])} "
                f"= {naira(units * selected['selling_price'])}. The saved sale uses the price "
                "in inventory at the moment you confirm."
            )

        submitted = st.form_submit_button("Record sale", type="primary")

    if submitted:
        if payment == PAYMENT_OPTIONS[0]:
            amount_paid = None
        elif payment == PAYMENT_OPTIONS[1]:
            amount_paid = 0
        else:
            amount_paid = int(paid_now)
        try:
            sale = record_sale(product_id, quantity, customer=customer, amount_paid=amount_paid)
        except SaleError as error:
            st.error(str(error))
        except Exception:
            st.error("The sale could not be saved. Stock was not changed.")
        else:
            message = (
                f"Recorded {sale['quantity']} × {sale['product']} for "
                f"{naira(sale['revenue'])}. {sale['remaining_quantity']} remaining. "
                f"Gross profit on this sale: {naira(sale['gross_profit'])}."
            )
            if sale["owed"]:
                message += f" {sale['customer']} owes {naira(sale['owed'])}."
            st.success(message)

    st.subheader("Recent sales")
    recent = list_recent_sales(limit=20)
    if not recent:
        st.write("No sales recorded yet.")
        return

    frame = pd.DataFrame(recent)
    frame["Price"] = frame["unit_price"].map(naira)
    frame["Revenue"] = frame["revenue"].map(naira)
    frame["Gross profit"] = frame["gross_profit"].map(naira)
    frame["Unpaid"] = frame["unpaid"].map(lambda value: naira(value) if value else "")
    frame["Record"] = frame["is_demo"].map(record_label)
    frame = frame.rename(
        columns={
            "product": "Product",
            "quantity": "Quantity",
            "sold_at": "Sold at",
            "customer": "Customer",
        }
    )
    st.dataframe(
        frame[
            [
                "Sold at", "Product", "Quantity", "Price", "Revenue",
                "Gross profit", "Customer", "Unpaid", "Record",
            ]
        ],
        hide_index=True,
        width="stretch",
    )
