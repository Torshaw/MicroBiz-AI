"""Dashboard: revenue, transactions, units sold, and gross profit."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from pages.common import render_banner
from queries import get_business_summary, list_low_stock


def render() -> None:
    st.title("Dashboard")
    render_banner()

    summary = get_business_summary()
    revenue, transactions, units, profit = st.columns(4)
    revenue.metric("Total revenue", naira(summary["total_revenue"]))
    transactions.metric("Transactions", f"{summary['transactions']:,}")
    units.metric("Units sold", f"{summary['units_sold']:,}")
    profit.metric("Gross profit", naira(summary["gross_profit"]))

    st.caption(
        f"Gross profit = total revenue {naira(summary['total_revenue'])} − "
        f"cost of goods sold {naira(summary['cost_of_goods_sold'])}. "
        f"Demonstration sales: {summary['demonstration_sales']:,}. "
        f"Your recorded sales: {summary['recorded_sales']:,}."
    )

    st.subheader("Low stock")
    low_stock = list_low_stock()
    if not low_stock:
        st.success("Every product is above its reorder level.")
        return

    frame = pd.DataFrame(low_stock)
    frame = frame.rename(
        columns={
            "name": "Product",
            "quantity": "Available",
            "reorder_level": "Reorder level",
        }
    )
    frame["Record"] = frame["is_demo"].map(record_label)
    st.dataframe(
        frame[["Product", "Available", "Reorder level", "Record"]],
        hide_index=True,
        width="stretch",
    )
