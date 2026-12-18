"""Record a sale and reduce the quantity on hand."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from pages.common import render_banner
from queries import SaleError, list_products, list_recent_sales, parse_quantity, record_sale


def render() -> None:
    st.title("Sales")
    render_banner()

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
        product_id = st.selectbox(
            "Product",
            options=list(labels),
            format_func=labels.get,
        )
        quantity = st.number_input("Quantity", min_value=1, step=1, value=1)
        selected = by_id[product_id]

        try:
            units = parse_quantity(quantity)
        except SaleError as error:
            st.caption(str(error))
        else:
            line_revenue = units * selected["selling_price"]
            st.caption(
                f"Preview: {units} × {naira(selected['selling_price'])} "
                f"= {naira(line_revenue)}. The saved sale uses the price in inventory "
                "at the moment you confirm."
            )

        submitted = st.form_submit_button("Record sale", type="primary")

    if submitted:
        try:
            sale = record_sale(product_id, quantity)
        except SaleError as error:
            st.error(str(error))
        except Exception:
            st.error("The sale could not be saved. Stock was not changed.")
        else:
            st.success(
                f"Recorded {sale['quantity']} × {sale['product']} for "
                f"{naira(sale['revenue'])}. "
                f"{sale['remaining_quantity']} remaining. "
                f"Gross profit on this sale: {naira(sale['gross_profit'])}."
            )

    st.subheader("Recent sales")
    recent = list_recent_sales(limit=20)
    if not recent:
        st.write("No sales recorded yet.")
        return

    frame = pd.DataFrame(recent)
    frame["Price"] = frame["unit_price"].map(naira)
    frame["Revenue"] = frame["revenue"].map(naira)
    frame["Gross profit"] = frame["gross_profit"].map(naira)
    frame["Record"] = frame["is_demo"].map(record_label)
    frame = frame.rename(
        columns={"product": "Product", "quantity": "Quantity", "sold_at": "Sold at"}
    )
    st.dataframe(
        frame[["Sold at", "Product", "Quantity", "Price", "Revenue", "Gross profit", "Record"]],
        hide_index=True,
        width="stretch",
    )
