"""MicroBiz AI Dashboard."""

import altair as alt
import pandas as pd
import streamlit as st

from formatting import naira, record_label
from queries import (
    get_business_summary,
    get_sales_trend,
    get_top_selling_products,
    list_debtors,
    list_low_stock,
)
from views.agent_ui import render_assistant_message, run_with_live_steps
from views.common import render_banner

INSIGHTS_PROMPT = (
    "Analyse my current business records and provide three useful business insights. "
    "Organise your response under: What's happening, What needs attention, and "
    "Recommended actions. Use actual database figures as evidence. Distinguish "
    "demonstration records from user-recorded sales where possible. Do not invent "
    "trends or forecasts."
)
RESTOCK_PROMPT = "Check what I need to restock, work out quantities and cost, and draft the order for my supplier."
DEBTS_PROMPT = "Check who owes me money and write a payment reminder for each customer."


def _agent_ready() -> bool:
    try:
        from ai import api_key_loaded

        return api_key_loaded()
    except Exception:
        return False


def render() -> None:
    summary = get_business_summary()
    debtors = list_debtors()

    # Business Data Mode
    demo_sales = summary["demonstration_sales"]
    recorded_sales = summary["recorded_sales"]

    if demo_sales > 0 and recorded_sales > 0:
        st.warning(
            "🟡 **MIXED DATA MODE** — Your dashboard contains both "
            "demonstration records and your recorded sales."
        )
    elif demo_sales > 0:
        st.warning(
            "🟡 **DEMO MODE** — Your dashboard currently contains "
            "demonstration sales records."
        )
    elif recorded_sales > 0:
        st.success(
            "🟢 **LIVE BUSINESS DATA** — Your dashboard contains "
            "your recorded business sales."
        )
    else:
        st.info(
            "⚪ **NO SALES DATA** — Record your first sale to begin "
            "tracking business performance."
        )

    st.title("Welcome to MicroBiz AI 👋")
    st.caption("Here's what's happening with your business today.")

    render_banner()
    st.divider()

    # Business overview
    st.subheader("Business Overview")
    st.caption("A snapshot of your shop's performance.")

    revenue, transactions, units, profit, owed = st.columns(5)

    with revenue:
        st.metric(
            label="💰 TOTAL REVENUE",
            value=naira(summary["total_revenue"]),
            help="Total revenue generated from recorded sales.",
        )
        st.caption("Sales generated")

    with transactions:
        st.metric(
            label="📊 TRANSACTIONS",
            value=f'{summary["transactions"]:,}',
            help="Total number of sales transactions.",
        )
        st.caption("Sales recorded")

    with units:
        st.metric(
            label="📦 UNITS SOLD",
            value=f'{summary["units_sold"]:,}',
            help="Total quantity of products sold.",
        )
        st.caption("Products sold")

    with profit:
        st.metric(
            label="📈 GROSS PROFIT",
            value=naira(summary["gross_profit"]),
            help="Revenue minus cost of goods sold.",
        )
        st.caption("Before operating expenses")

    with owed:
        st.metric(
            label="💸 OWED TO YOU",
            value=naira(sum(d["owed"] for d in debtors)),
            help="Credit given to customers minus the repayments received.",
        )
        st.caption(f"{len(debtors)} customer(s) owe you")

    with st.container(border=True):
        st.markdown("**Financial Summary**")
        st.write(f'Gross profit: **{naira(summary["gross_profit"])}**')
        st.caption(
            f'Revenue: {naira(summary["total_revenue"])} | '
            f'Cost of goods sold: {naira(summary["cost_of_goods_sold"])}'
        )
        st.caption(
            f'Demonstration sales: {summary["demonstration_sales"]:,} | '
            f'Your recorded sales: {summary["recorded_sales"]:,}'
        )

    # Agent quick actions
    st.divider()
    st.subheader("🤖 Your Business Agent")
    st.caption(
        "One tap and the agent checks your records, works out the figures with SQL and "
        "gives you something you can act on. You can watch every step."
    )

    if not _agent_ready():
        st.warning(
            "Add your GEMINI_API_KEY (in .env locally, or in the app secrets on Streamlit "
            "Cloud) to switch on the business agent."
        )
    else:
        insights_col, restock_col, debts_col = st.columns(3)
        prompt = None
        if insights_col.button("✨ Business insights", use_container_width=True):
            prompt = INSIGHTS_PROMPT
        if restock_col.button("📦 Draft restock order", use_container_width=True):
            prompt = RESTOCK_PROMPT
        if debts_col.button("💸 Chase my debts", use_container_width=True):
            prompt = DEBTS_PROMPT

        if prompt:
            st.session_state["dash_result"] = run_with_live_steps(prompt, None)
            st.rerun()

        if st.session_state.get("dash_result"):
            with st.container(border=True):
                render_assistant_message(st.session_state["dash_result"], prefix="dash")

    # Sales Performance Analytics
    st.divider()
    st.subheader("Sales Performance")
    st.caption("Explore revenue generated from actual recorded transactions.")

    period = st.radio("View sales by", ["Daily", "Monthly"], horizontal=True)
    sales_data = get_sales_trend(period.lower())

    if not sales_data:
        st.info("Sales analytics will appear when transactions are recorded.")
    else:
        sales_frame = pd.DataFrame(sales_data)
        chart_col, summary_col = st.columns([2, 1])

        with chart_col:
            st.markdown("**Revenue Trend**")
            st.line_chart(
                sales_frame.set_index("period")[["revenue"]],
                y="revenue",
                x_label="Period",
                y_label="Revenue (₦)",
                height=320,
            )

        with summary_col:
            st.markdown("**Performance Summary**")
            st.metric("Total Revenue", naira(sales_frame["revenue"].sum()))
            st.metric("Transactions", f'{sales_frame["transactions"].sum():,}')
            st.metric("Units Sold", f'{sales_frame["units_sold"].sum():,}')

    # Top-Selling Products
    st.divider()
    st.subheader("🏆 Top-Selling Products")
    st.caption("Products ranked by the number of units sold.")

    top_products = get_top_selling_products()

    if not top_products:
        st.info("Product performance will appear when sales are recorded.")
    else:
        product_frame = pd.DataFrame(top_products)
        st.markdown("**Products ranked by units sold**")

        chart = (
            alt.Chart(product_frame)
            .mark_bar(color="#16734b", cornerRadiusEnd=4)
            .encode(
                x=alt.X("units_sold:Q", title="Units sold"),
                y=alt.Y(
                    "product:N",
                    sort="-x",
                    title=None,
                    axis=alt.Axis(labelLimit=320),
                ),
                tooltip=[
                    alt.Tooltip("product:N", title="Product"),
                    alt.Tooltip("units_sold:Q", title="Units sold"),
                ],
            )
            .properties(height=260)
        )
        st.altair_chart(chart)

        st.markdown("**Sales Breakdown**")
        product_frame = product_frame.rename(
            columns={
                "product": "Product",
                "units_sold": "Units Sold",
                "revenue": "Revenue",
                "gross_profit": "Gross Profit",
            }
        )
        product_frame["Revenue"] = product_frame["Revenue"].apply(naira)
        product_frame["Gross Profit"] = product_frame["Gross Profit"].apply(naira)
        st.dataframe(product_frame, hide_index=True, width="stretch")

    # Inventory Alerts
    st.divider()
    low_stock = list_low_stock()

    st.subheader("Inventory Alerts")
    st.caption("Products that have reached or fallen below their reorder levels.")

    if not low_stock:
        st.success("All products are currently above their reorder levels.")
    else:
        st.warning(f"{len(low_stock)} product(s) require stock attention.")
        frame = pd.DataFrame(low_stock).rename(
            columns={
                "name": "Product",
                "quantity": "Available Stock",
                "reorder_level": "Reorder Level",
            }
        )
        frame["Record"] = frame["is_demo"].map(record_label)
        st.dataframe(
            frame[["Product", "Available Stock", "Reorder Level", "Record"]],
            hide_index=True,
            width="stretch",
        )
