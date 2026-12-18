"""Shared agent interface: live steps, 'how I worked this out', and confirm cards."""

import json
import logging

import pandas as pd
import streamlit as st

from actions import execute_action
from formatting import naira
from messages import whatsapp_link
from queries import SaleError

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- running

def _plain_reply(text: str) -> dict:
    return {"role": "assistant", "content": text, "trace": [], "actions": []}


def run_with_live_steps(question, history, audio=None) -> dict:
    """Run the agent and stream each step to the screen. Returns a chat message dict."""
    try:
        from ai import run_agent
    except Exception:
        logger.exception("Could not load the agent")
        return _plain_reply("The assistant could not be loaded. The other pages still work.")

    with st.status("MicroBiz agent is working…", expanded=True) as status:

        def on_step(label):
            st.write(f"🔧 {label}…")

        try:
            result = run_agent(question, history, on_step=on_step, audio=audio)
        except ValueError as error:
            status.update(label="Check your message", state="error", expanded=False)
            return _plain_reply(str(error))
        except Exception:
            logger.exception("The agent failed")
            status.update(label="The agent hit a problem", state="error", expanded=False)
            return _plain_reply(
                "The assistant could not complete that request. Please try again in a moment."
            )

        steps = len(result["trace"])
        status.update(
            label=f"Done · {steps} step{'s' if steps != 1 else ''}",
            state="complete",
            expanded=False,
        )

    return {
        "role": "assistant",
        "content": result["answer"],
        "trace": result["trace"],
        "actions": result["actions"],
    }


# --------------------------------------------------------------------------- rendering

def render_assistant_message(message: dict, prefix: str) -> None:
    st.markdown(message["content"])
    _render_trace(message.get("trace") or [])
    _render_actions(message.get("actions") or [], prefix)


def _render_trace(trace) -> None:
    if not trace:
        return
    with st.expander(f"🔍 How I worked this out ({len(trace)} step{'s' if len(trace) != 1 else ''})"):
        for number, step in enumerate(trace, 1):
            st.markdown(f"**{number}. {step['label']}** — {step['summary']}")
            arguments = json.dumps(step["args"], ensure_ascii=False)[:220] if step["args"] else ""
            st.caption(f"`{step['tool']}({arguments})`")
        st.caption("Every figure above was calculated by SQL or Python, not by the AI model.")


def _render_actions(actions, prefix: str) -> None:
    for action in actions:
        kind = action["type"]
        if kind == "sale":
            _sale_card(action, prefix)
        elif kind == "payment":
            _payment_card(action, prefix)
        elif kind == "restock":
            _restock_card(action, prefix)
        elif kind == "message":
            _message_card(action)


def _confirm(action: dict) -> None:
    try:
        action["result"] = execute_action(action)
        action["status"] = "confirmed"
        action["error"] = ""
    except SaleError as error:
        action["error"] = str(error)
    except Exception:
        logger.exception("Confirmed action failed")
        action["error"] = "Could not save this. Nothing was changed."


def _discard(action: dict) -> None:
    action["status"] = "discarded"


def _confirm_footer(action: dict, prefix: str, label: str) -> None:
    status = action["status"]
    if status == "confirmed":
        st.success(f"✅ {action['result']}")
        return
    if status == "discarded":
        st.caption("Discarded. Nothing was saved.")
        return
    if action.get("error"):
        st.error(action["error"])
    ok, cancel, _ = st.columns([2, 1, 2])
    ok.button(
        label,
        key=f"{prefix}_{action['id']}_ok",
        type="primary",
        on_click=_confirm,
        args=(action,),
    )
    cancel.button(
        "Discard",
        key=f"{prefix}_{action['id']}_no",
        on_click=_discard,
        args=(action,),
    )


def _sale_card(action: dict, prefix: str) -> None:
    with st.container(border=True):
        who = f" for **{action['customer']}**" if action["customer"] else ""
        st.markdown(f"🧾 **Proposed sale**{who}")
        st.caption("Prepared by the agent. Nothing is saved until you confirm.")
        frame = pd.DataFrame(
            [
                {
                    "Product": line["product"],
                    "Qty": line["quantity"],
                    "Price": naira(line["unit_price"]),
                    "Amount": naira(line["line_total"]),
                }
                for line in action["lines"]
            ]
        )
        st.dataframe(frame, hide_index=True, width="stretch")
        total, paid, owed = st.columns(3)
        total.metric("Total", naira(action["total"]))
        paid.metric("Paid now", naira(action["paid_now"]))
        owed.metric("Customer owes", naira(action["owed"]))
        _confirm_footer(action, prefix, "✅ Confirm & record sale")


def _payment_card(action: dict, prefix: str) -> None:
    with st.container(border=True):
        st.markdown(f"💵 **Payment from {action['customer']}**")
        st.caption("Prepared by the agent. Nothing is saved until you confirm.")
        received, before, after = st.columns(3)
        received.metric("Received now", naira(action["amount"]))
        before.metric("Owed before", naira(action["owed_before"]))
        after.metric("Owed after", naira(action["owed_after"]))
        _confirm_footer(action, prefix, "✅ Confirm payment")


def _restock_card(action: dict, prefix: str) -> None:
    with st.container(border=True):
        st.markdown("📦 **Restock plan**")
        frame = pd.DataFrame(
            [
                {
                    "Product": item["name"],
                    "In stock": item["in_stock"],
                    "Sold (7 days)": item["units_sold_last_7_days"],
                    "Order": item["suggested_quantity"],
                    "Est. cost": naira(item["estimated_cost"]),
                }
                for item in action["items"]
            ]
        )
        st.dataframe(frame, hide_index=True, width="stretch")
        st.metric("Estimated total", naira(action["total_cost"]))
        st.caption(action["rule"])
        st.markdown("**Message for your supplier**")
        st.code(action["text"], language=None)
        st.link_button("📲 Send on WhatsApp", whatsapp_link(action["text"]))


def _message_card(action: dict) -> None:
    with st.container(border=True):
        st.markdown(f"💬 **{action['title']}**")
        st.code(action["text"], language=None)
        st.link_button("📲 Send on WhatsApp", whatsapp_link(action["text"]))
