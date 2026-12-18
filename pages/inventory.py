"""Products on hand, selling prices, and low-stock alerts."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from pages.common import render_banner
from queries import list_products


def render() -> None:
    st.title("Inventory")
    render_banner()

    products = list_products()
    if not products:
        st.warning("No products are in inventory.")
        return

    low_count = sum(product["low_stock"] for product in products)
    if low_count:
        st.warning(f"{low_count} product(s) are at or below the reorder level.")
    else:
        st.success("Every product is above its reorder level.")

    frame = pd.DataFrame(products)
    frame["Selling price"] = frame["selling_price"].map(naira)
    frame["Stock alert"] = frame["low_stock"].map(
        lambda low: "Low stock" if low else "In stock"
    )
    frame["Record"] = frame["is_demo"].map(record_label)
    frame = frame.rename(
        columns={
            "name": "Product",
            "category": "Category",
            "quantity": "Available",
        }
    )
    st.dataframe(
        frame[["Product", "Category", "Available", "Selling price", "Stock alert", "Record"]],
        hide_index=True,
        width="stretch",
    )
