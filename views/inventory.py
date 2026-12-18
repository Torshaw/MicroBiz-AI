"""Products on hand, selling prices, and low-stock alerts."""

import pandas as pd
import streamlit as st

from formatting import naira, record_label
from messages import supplier_order_message, whatsapp_link
from queries import get_restock_plan, list_products
from views.common import render_banner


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
    frame["Stock alert"] = frame["low_stock"].map(lambda low: "Low stock" if low else "In stock")
    frame["Record"] = frame["is_demo"].map(record_label)
    frame = frame.rename(
        columns={
            "name": "Product",
            "category": "Category",
            "quantity": "Available",
            "reorder_level": "Reorder level",
        }
    )
    st.dataframe(
        frame[["Product", "Category", "Available", "Reorder level", "Selling price", "Stock alert", "Record"]],
        hide_index=True,
        width="stretch",
    )

    plan = get_restock_plan()
    if plan["items"]:
        with st.expander(f"📦 Restock plan for {len(plan['items'])} low product(s)"):
            plan_frame = pd.DataFrame(
                [
                    {
                        "Product": item["name"],
                        "In stock": item["in_stock"],
                        "Sold (7 days)": item["units_sold_last_7_days"],
                        "Order": item["suggested_quantity"],
                        "Est. cost": naira(item["estimated_cost"]),
                    }
                    for item in plan["items"]
                ]
            )
            st.dataframe(plan_frame, hide_index=True, width="stretch")
            st.metric("Estimated total", naira(plan["total_cost"]))
            st.caption(plan["rule"])
            text = supplier_order_message(plan["items"])
            st.code(text, language=None)
            st.link_button("📲 Send on WhatsApp", whatsapp_link(text))
