"""Natural-language questions answered from database tool results."""

import streamlit as st

from pages.common import render_banner


def render() -> None:
    st.title("AI Assistant")
    render_banner()
    st.caption(
        "The assistant can read sales and inventory. It cannot record sales or "
        "change stock. Every money figure comes from the database."
    )

    try:
        from ai import api_key_loaded, ask_assistant
    except Exception:
        st.error("The assistant could not be loaded. Dashboard, sales, and inventory still work.")
        return

    if not api_key_loaded():
        st.warning(
            "GEMINI_API_KEY was not found in the parent project .env file. "
            "Add it there to use the assistant. The key is never shown in the app."
        )
        return

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask about revenue, stock, or a product")
    if not question:
        return

    cleaned = question.strip()
    if not cleaned:
        return
    if len(cleaned) > 500:
        st.warning("Please keep the question under 500 characters.")
        return

    st.session_state.messages.append({"role": "user", "content": cleaned})
    with st.chat_message("user"):
        st.markdown(cleaned)

    with st.chat_message("assistant"):
        try:
            answer = ask_assistant(cleaned, st.session_state.messages[:-1])
        except Exception:
            answer = (
                "The assistant could not complete that request. "
                "Please try again in a moment."
            )
        st.markdown(answer)
    st.session_state.messages.append({"role": "assistant", "content": answer})
