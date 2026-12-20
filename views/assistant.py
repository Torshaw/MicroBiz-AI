"""Chat with the shop agent in English or Pidgin. Text or voice note."""

import streamlit as st

from views.agent_ui import render_assistant_message, run_with_live_steps
from views.common import render_banner

EXAMPLES = [
    "Sold 3 Peak Milk and 2 sugar to Ada. She go pay later.",
    "Wetin I need to restock? Draft the order for my supplier.",
    "Who dey owe me money? Write them reminder.",
    "Which product gives me the most gross profit?",
]


def render() -> None:
    st.title("AI Assistant")
    render_banner()
    st.caption(
        "Talk to your shop in English or Pidgin. The agent looks things up, "
        "prepares sales and payments, drafts restock orders and debt reminders. "
        "**It never saves anything until you tap Confirm.**"
    )

    try:
        from ai import api_key_loaded
    except Exception:
        st.error("The assistant could not be loaded. Dashboard, sales, and inventory still work.")
        return

    if not api_key_loaded():
        st.warning(
            "GEMINI_API_KEY was not found. Add it to a .env file (local) or to the app "
            "secrets (Streamlit Cloud) to use the assistant. The key is never shown in the app."
        )
        return

    messages = st.session_state.setdefault("messages", [])

    queued = None
    if not messages:
        st.markdown("**Try one of these**")
        columns = st.columns(2)
        for index, example in enumerate(EXAMPLES):
            if columns[index % 2].button(example, key=f"example_{index}"):
                queued = example

    audio = None
    if hasattr(st, "audio_input"):
        with st.expander("🎙️ Send a voice note instead of typing"):
            st.caption("Speak in English or Pidgin, for example: “I don sell two bread to Tunde.” Voice is experimental, and Yoruba is only partly supported.")
            audio = st.audio_input("Record", key=f"voice_{st.session_state.get('voice_n', 0)}")

    for index, message in enumerate(messages):
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                render_assistant_message(message, prefix=f"chat{index}")
            else:
                st.markdown(message["content"])

    typed = st.chat_input("Tell me what you sold, or ask about stock, money and debts")

    if audio is not None:
        data = audio.getvalue()
        mime_type = getattr(audio, "type", None) or "audio/wav"
        history = list(messages)
        messages.append({"role": "user", "content": "🎙️ Voice note"})
        with st.chat_message("user"):
            st.markdown("🎙️ Voice note")
        with st.chat_message("assistant"):
            reply = run_with_live_steps("", history, audio={"data": data, "mime_type": mime_type})
        messages.append(reply)
        st.session_state["voice_n"] = st.session_state.get("voice_n", 0) + 1
        st.rerun()

    question = (queued or typed or "").strip()
    if not question:
        return
    if len(question) > 500:
        st.warning("Please keep the message under 500 characters.")
        return

    history = list(messages)
    messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        reply = run_with_live_steps(question, history)
    messages.append(reply)
    st.rerun()