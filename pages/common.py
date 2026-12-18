"""Shared page text."""

import streamlit as st


def render_banner() -> None:
    st.info(
        "Preloaded products and sales are **demonstration data** for a sample "
        "provision shop. Sales you record are marked as your entries. "
        "**Gross profit** is revenue minus the cost of goods sold. "
        "**Net profit** is not calculated, because rent, wages, transport, and "
        "other operating expenses are not recorded."
    )
