"""MicroBiz AI: a shop agent that prepares sales, chases debts and plans restocking."""

import streamlit as st

from db import initialize_database, reset_database
from views import assistant, dashboard, debts, inventory, sales

st.set_page_config(
    page_title="MicroBiz AI",
    page_icon="₦",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
/* Main application background */
.stApp {
    background-color: #f5f8f6;
    color: #172b22;
}

/* Sidebar */
[data-testid="stSidebar"] {
    background-color: #123c2d;
    border-right: none;
}

[data-testid="stSidebar"] * {
    color: #ffffff;
}

/* Sidebar radio navigation */
[data-testid="stSidebar"] [role="radiogroup"] {
    gap: 10px;
}

[data-testid="stSidebar"] [role="radio"] {
    background-color: transparent;
    border-radius: 8px;
    padding: 8px 12px;
}

[data-testid="stSidebar"] [role="radio"]:hover {
    background-color: #245a43;
}

/* Main headings */
h1, h2, h3 {
    color: #173d2d;
    font-weight: 700;
}

/* Metric cards */
[data-testid="stMetric"] {
    background-color: #ffffff;
    border: 1px solid #e0eae4;
    border-radius: 14px;
    padding: 18px 20px;
    box-shadow: 0 3px 12px rgba(18, 60, 45, 0.05);
}

/* Professional KPI cards */
[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #dce9e1;
    border-radius: 14px;
    padding: 20px;
    min-height: 125px;
    box-shadow: 0 4px 12px rgba(18, 60, 45, 0.06);
}

[data-testid="stMetricLabel"] {
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.7px;
    color: #64766b;
}

[data-testid="stMetricValue"] {
    font-size: 1.8rem;
    font-weight: 750;
    color: #123c2d;
}

/* Metric labels */
[data-testid="stMetricLabel"] {
    color: #64766b;
}

/* Buttons */
.stButton > button {
    background-color: #16734b;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 8px 18px;
    font-weight: 600;
}

.stButton > button:hover {
    background-color: #105b3a;
    color: white;
    border: none;
}

/* Input fields */
.stTextInput input,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"] {
    border-radius: 8px;
}

/* Tables */
[data-testid="stDataFrame"] {
    border: 1px solid #e0eae4;
    border-radius: 10px;
}

/* Remove unnecessary header space */
[data-testid="stHeader"] {
    background-color: transparent;
}
</style>
    """,
    unsafe_allow_html=True,
)

initialize_database()


def _reset_demo() -> None:
    reset_database()
    for key in ("messages", "dash_result", "voice_n"):
        st.session_state.pop(key, None)


st.sidebar.title("MicroBiz AI")
st.sidebar.caption("Shop agent for small retail")
page = st.sidebar.radio(
    "Module",
    ["Dashboard", "AI Assistant", "Sales", "Inventory", "Debts"],
    label_visibility="collapsed",
)
st.sidebar.caption("Amounts are in Nigerian Naira (₦).")

with st.sidebar.expander("Demo tools"):
    st.caption("Wipes everything you entered and reloads the sample shop.")
    st.button("Reset demo data", on_click=_reset_demo)

pages = {
    "Dashboard": dashboard.render,
    "AI Assistant": assistant.render,
    "Sales": sales.render,
    "Inventory": inventory.render,
    "Debts": debts.render,
}
pages[page]()
