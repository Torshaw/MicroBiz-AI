"""MicroBiz AI: dashboard, sales, inventory, and a read-only assistant."""

import streamlit as st

from db import initialize_database
from pages import assistant, dashboard, inventory, sales

st.set_page_config(
    page_title="MicroBiz AI",
    page_icon="₦",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #d7e4de;
        border-radius: 12px;
        padding: 0.8rem 1rem;
    }
    [data-testid="stSidebar"] {
        border-right: 1px solid #d7e4de;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

initialize_database()

st.sidebar.title("MicroBiz AI")
st.sidebar.caption("Shop assistant for small retail")
page = st.sidebar.radio(
    "Module",
    ["Dashboard", "Sales", "Inventory", "AI Assistant"],
    label_visibility="collapsed",
)
st.sidebar.caption("Amounts are in Nigerian Naira (₦).")

pages = {
    "Dashboard": dashboard.render,
    "Sales": sales.render,
    "Inventory": inventory.render,
    "AI Assistant": assistant.render,
}
pages[page]()
