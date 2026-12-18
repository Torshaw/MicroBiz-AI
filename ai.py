"""MicroBiz agent.

Gemini plans the steps and calls tools. Python does every calculation and every write:
- Read tools return figures already calculated in SQL.
- propose_* tools only validate and PREPARE an action card. The model cannot save anything.
  The owner taps Confirm in the app, and only then does actions.execute_action write.
"""

import json
import logging
import os
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from db import now_lagos
from formatting import naira, record_label
from messages import debt_reminder_message, supplier_order_message
from queries import (
    SaleError,
    clean_customer,
    find_debtor,
    find_products,
    get_business_summary,
    get_product,
    get_product_performance,
    get_restock_plan,
    list_debtors,
    list_low_stock,
    list_products,
    list_recent_sales,
    parse_amount,
    parse_quantity,
)

logger = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parent
load_dotenv(APP_DIR / ".env")
load_dotenv(APP_DIR.parent / ".env")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_STEPS = 6

SYSTEM_INSTRUCTION = """
You are MicroBiz AI, an agent that helps a small shop owner in Nigeria run their shop.

Language:
- The owner may write or speak English, Nigerian Pidgin, Yoruba, or a mix. Understand all of them.
- Reply in the style the owner used, in short simple sentences. Pidgin in, Pidgin out.
- Keep product names, numbers and naira text exactly as the tools return them.

Facts and figures:
- Call a tool before stating any figure, quantity, or product fact.
- Use the numbers and naira text in the tool result exactly. Do not add, estimate, round, or recalculate.
- Gross profit is revenue minus the cost of goods sold. Use that phrase.
- Net profit is not available. Operating expenses are not recorded. Say so when asked. Do not estimate it.
- Records marked Demonstration are sample data. Records marked Your entry were recorded in the app.
- If a tool returns no match or says the information is unavailable, say that. Do not fill the gap.
- For a business total, use get_business_summary. Do not add up recent sales or the product list yourself.
- For product comparisons, rankings and performance questions, use get_product_performance.
- Product performance figures combine demonstration and user-recorded sales unless a tool separates them.
- Do not invent sales trends, customer preferences, demand forecasts, or business problems the records do not show.
- Distinguish observed facts from suggested actions, and connect every recommendation to tool evidence.
- Prioritise practical, affordable actions suitable for a small shop.

Taking action (you prepare, the owner confirms):
- You cannot save anything yourself. To record a sale call propose_sale. To record money a customer paid
  back call propose_payment. These only prepare a card. The owner must tap Confirm in the app.
- Never say a sale or payment "has been recorded". Say it is ready and the owner should check the card and tap Confirm.
- When the owner mentions selling something, call propose_sale straight away with every item. Do not ask
  permission first. Ask a question only if a product name is ambiguous or a customer name is missing for a credit sale.
- payment_type is "paid" (default), "credit" (pays later, for example "e go pay later") or "part"
  (paid some now; also give amount_paid in naira).
- If a propose tool returns an error, explain it simply and say what you need from the owner.
- If propose_sale says a product will be low or out of stock after the sale, tell the owner and offer a restock order.
- If the owner replies "yes" or "confirm" in chat, tell them to tap the Confirm button on the card.
- For restocking call draft_restock_plan. Quantities and costs come from that tool. Never invent others.
- To chase debts call list_debtors, then draft_debt_reminder for each customer the owner wants to remind.
- The message text for restock orders and reminders is shown on a card. Summarise it, do not rewrite it.
"""

STEP_LABELS = {
    "get_business_summary": "Checking sales totals",
    "list_products": "Looking through inventory",
    "list_low_stock": "Checking which products are low",
    "get_product": "Looking up a product",
    "list_recent_sales": "Reading recent sales",
    "get_product_performance": "Comparing product performance",
    "list_debtors": "Checking who owes money",
    "draft_restock_plan": "Working out what to restock",
    "draft_debt_reminder": "Writing a payment reminder",
    "propose_sale": "Preparing the sale for your confirmation",
    "propose_payment": "Preparing the payment for your confirmation",
}

_NO_ARGS = {"type": "OBJECT", "properties": {}}

TOOLS = [
    {
        "function_declarations": [
            {
                "name": "get_business_summary",
                "description": (
                    "Get total revenue, number of transactions, units sold, cost of goods sold, "
                    "and gross profit. All figures are already calculated."
                ),
                "parameters": _NO_ARGS,
            },
            {
                "name": "list_products",
                "description": "List every product with quantity on hand and selling price.",
                "parameters": _NO_ARGS,
            },
            {
                "name": "list_low_stock",
                "description": "List products whose quantity is at or below the reorder level.",
                "parameters": _NO_ARGS,
            },
            {
                "name": "get_product",
                "description": (
                    "Look up one product by name. Includes stock and the sales totals "
                    "already calculated for that product."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"product_name": {"type": "STRING"}},
                    "required": ["product_name"],
                },
            },
            {
                "name": "list_recent_sales",
                "description": "List the latest recorded sales, with customer and any unpaid balance.",
                "parameters": {"type": "OBJECT", "properties": {"limit": {"type": "INTEGER"}}},
            },
            {
                "name": "get_product_performance",
                "description": (
                    "Sales performance for every product: category, units sold, revenue, cost of "
                    "goods sold and gross profit. Use it to compare products and find top performers."
                ),
                "parameters": _NO_ARGS,
            },
            {
                "name": "list_debtors",
                "description": "List customers who still owe the shop money, and how much each owes.",
                "parameters": _NO_ARGS,
            },
            {
                "name": "draft_restock_plan",
                "description": (
                    "Build a restock plan for products at or below their reorder level, with "
                    "suggested quantities, estimated cost and a ready-to-send supplier message."
                ),
                "parameters": _NO_ARGS,
            },
            {
                "name": "draft_debt_reminder",
                "description": "Write a polite WhatsApp payment reminder for one customer who owes money.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"customer_name": {"type": "STRING"}},
                    "required": ["customer_name"],
                },
            },
            {
                "name": "propose_sale",
                "description": (
                    "Prepare a sale for the owner to confirm. Nothing is saved until they tap Confirm. "
                    "Use for every sale the owner mentions, including several products at once."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "items": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "product_name": {"type": "STRING"},
                                    "quantity": {"type": "INTEGER"},
                                },
                                "required": ["product_name", "quantity"],
                            },
                        },
                        "customer_name": {"type": "STRING"},
                        "payment_type": {"type": "STRING", "enum": ["paid", "credit", "part"]},
                        "amount_paid": {"type": "INTEGER"},
                    },
                    "required": ["items"],
                },
            },
            {
                "name": "propose_payment",
                "description": (
                    "Prepare a repayment from a customer who owes money, for the owner to confirm. "
                    "Leave amount empty if they are paying everything they owe."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "customer_name": {"type": "STRING"},
                        "amount": {"type": "INTEGER"},
                    },
                    "required": ["customer_name"],
                },
            },
        ]
    }
]


def _get_api_key():
    key = os.getenv("GEMINI_API_KEY")
    if key and key.strip():
        return key.strip()
    try:  # Streamlit Community Cloud keeps secrets here
        import streamlit as st

        secret = st.secrets.get("GEMINI_API_KEY")
        if secret and str(secret).strip():
            return str(secret).strip()
    except Exception:
        pass
    return None


def api_key_loaded() -> bool:
    return _get_api_key() is not None


# --------------------------------------------------------------------------- read tools

def _summary(_args, _ctx):
    summary = get_business_summary()
    return {
        "transactions": summary["transactions"],
        "units_sold": summary["units_sold"],
        "total_revenue": naira(summary["total_revenue"]),
        "cost_of_goods_sold": naira(summary["cost_of_goods_sold"]),
        "gross_profit": naira(summary["gross_profit"]),
        "definition": summary["gross_profit_definition"],
        "demonstration_sales": summary["demonstration_sales"],
        "your_recorded_sales": summary["recorded_sales"],
        "calculated_by": "SQL",
    }


def _product_row(product):
    return {
        "name": product["name"],
        "category": product["category"],
        "quantity": product["quantity"],
        "selling_price": naira(product["selling_price"]),
        "reorder_level": product["reorder_level"],
        "low_stock": bool(product["low_stock"]),
        "record": record_label(product["is_demo"]),
    }


def _products(_args, _ctx):
    return {"products": [_product_row(p) for p in list_products()]}


def _low_stock(_args, _ctx):
    low = [_product_row(p) for p in list_low_stock()]
    return {
        "products": low,
        "message": "No products are at or below their reorder level." if not low else "",
    }


def _one_product(args, _ctx):
    found = get_product((args or {}).get("product_name", ""))
    matches = []
    for product in found["matches"]:
        row = _product_row(product)
        row.update(
            units_sold=product["units_sold"],
            revenue=naira(product["revenue"]),
            cost_of_goods_sold=naira(product["cost_of_goods_sold"]),
            gross_profit=naira(product["gross_profit"]),
            calculated_by="SQL",
        )
        matches.append(row)
    return {"matches": matches, "message": found["message"]}


def _recent(args, _ctx):
    sales = []
    for sale in list_recent_sales((args or {}).get("limit", 10)):
        sales.append(
            {
                "product": sale["product"],
                "quantity": sale["quantity"],
                "revenue": naira(sale["revenue"]),
                "gross_profit": naira(sale["gross_profit"]),
                "customer": sale["customer"] or "walk-in",
                "unpaid_balance": naira(sale["unpaid"]),
                "sold_at": sale["sold_at"],
                "record": record_label(sale["is_demo"]),
            }
        )
    return {"sales": sales, "calculated_by": "SQL"}


def _product_performance(_args, _ctx):
    return {
        "products": [
            {
                "product": p["product"],
                "category": p["category"],
                "units_sold": p["units_sold"],
                "revenue": naira(p["revenue"]),
                "cost_of_goods_sold": naira(p["cost_of_goods_sold"]),
                "gross_profit": naira(p["gross_profit"]),
                "calculated_by": "SQL",
            }
            for p in get_product_performance()
        ],
        "note": (
            "Figures combine demonstration and user-recorded sales. "
            "They represent gross profit, not net profit."
        ),
    }


def _debtors(_args, _ctx):
    debtors = list_debtors()
    return {
        "customers": [
            {
                "customer": d["customer"],
                "owes": naira(d["owed"]),
                "last_sale": d["last_sale"],
                "record": record_label(d["is_demo"]),
            }
            for d in debtors
        ],
        "total_owed": naira(sum(d["owed"] for d in debtors)),
        "message": "Nobody owes the shop money." if not debtors else "",
        "calculated_by": "SQL",
    }


# --------------------------------------------------------------------------- planning tools

def _restock(_args, ctx):
    plan = get_restock_plan()
    if not plan["items"]:
        return {"message": "Nothing needs restocking. Every product is above its reorder level."}
    text = supplier_order_message(plan["items"])
    ctx["actions"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "type": "restock",
            "status": "ready",
            "items": plan["items"],
            "total_cost": plan["total_cost"],
            "rule": plan["rule"],
            "text": text,
        }
    )
    return {
        "items": [
            {
                "product": i["name"],
                "in_stock": i["in_stock"],
                "reorder_level": i["reorder_level"],
                "sold_last_7_days": i["units_sold_last_7_days"],
                "suggested_quantity": i["suggested_quantity"],
                "estimated_cost": naira(i["estimated_cost"]),
                "out_of_stock": i["out_of_stock"],
            }
            for i in plan["items"]
        ],
        "total_estimated_cost": naira(plan["total_cost"]),
        "rule": plan["rule"],
        "calculated_by": "Python",
        "next_step": "A supplier message and WhatsApp button are now on a card for the owner.",
    }


def _debt_reminder(args, ctx):
    debtor, candidates = find_debtor((args or {}).get("customer_name", ""))
    if debtor is None:
        if candidates:
            names = ", ".join(c["customer"] for c in candidates)
            return {"error": f"Which customer do you mean? Customers who owe money: {names}."}
        return {"error": "No customer with that name owes the shop money."}
    text = debt_reminder_message(debtor["customer"], debtor["owed"])
    ctx["actions"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "type": "message",
            "status": "ready",
            "title": f"Payment reminder for {debtor['customer']}",
            "text": text,
        }
    )
    return {
        "customer": debtor["customer"],
        "owes": naira(debtor["owed"]),
        "next_step": "The reminder and a WhatsApp button are now on a card for the owner.",
    }


# --------------------------------------------------------------------------- proposal tools

def _propose_sale(args, ctx):
    args = args or {}
    items = args.get("items") or []
    if not items:
        return {"error": "No items were given. Ask the owner what was sold and how many."}

    customer = clean_customer(args.get("customer_name"))
    payment_type = str(args.get("payment_type") or "paid").lower()
    if payment_type not in ("paid", "credit", "part"):
        payment_type = "paid"

    problems = []
    wanted = {}  # product id -> [product, quantity]
    for item in items:
        item = dict(item or {})
        name = str(item.get("product_name") or "").strip()
        try:
            quantity = parse_quantity(item.get("quantity"))
        except SaleError as error:
            problems.append(f"{name or 'An item'}: {error}")
            continue
        matches = find_products(name)
        if not matches:
            problems.append(f"No product in inventory matches '{name}'.")
        elif len(matches) > 1:
            options = ", ".join(m["name"] for m in matches)
            problems.append(f"'{name}' matches more than one product ({options}). Ask which one.")
        else:
            product = matches[0]
            entry = wanted.setdefault(product["id"], [product, 0])
            entry[1] += quantity

    lines = []
    for product, quantity in wanted.values():
        if quantity > product["quantity"]:
            problems.append(
                f"Only {product['quantity']} unit(s) of {product['name']} are in stock, "
                f"but {quantity} were requested."
            )
        lines.append(
            {
                "product_id": product["id"],
                "product": product["name"],
                "quantity": quantity,
                "unit_price": product["selling_price"],
                "line_total": quantity * product["selling_price"],
                "stock_after": product["quantity"] - quantity,
                "reorder_level": product["reorder_level"],
            }
        )

    total = sum(line["line_total"] for line in lines)
    amount_paid = total
    if payment_type == "credit":
        amount_paid = 0
    elif payment_type == "part":
        try:
            amount_paid = parse_amount(args.get("amount_paid"), allow_zero=True)
        except SaleError:
            problems.append("For a part payment, ask how much the customer paid now.")
        else:
            if amount_paid >= total:
                problems.append("The amount paid is not less than the total, so this is a full payment.")
    if payment_type in ("credit", "part") and not customer:
        problems.append("A customer name is needed for a credit or part-payment sale. Ask for it.")

    if problems or not lines:
        return {"error": " ".join(problems) or "Nothing to record.", "nothing_prepared": True}

    action = {
        "id": uuid.uuid4().hex[:8],
        "type": "sale",
        "status": "pending",
        "lines": lines,
        "customer": customer,
        "total": total,
        "amount_paid": None if amount_paid == total else amount_paid,
        "paid_now": amount_paid,
        "owed": total - amount_paid,
    }
    ctx["actions"].append(action)

    running_low = [
        f"{line['product']} (would have {line['stock_after']} left, reorder level {line['reorder_level']})"
        for line in lines
        if line["stock_after"] <= line["reorder_level"]
    ]
    return {
        "prepared": True,
        "saved": False,
        "lines": [
            {
                "product": line["product"],
                "quantity": line["quantity"],
                "unit_price": naira(line["unit_price"]),
                "line_total": naira(line["line_total"]),
            }
            for line in lines
        ],
        "customer": customer or "walk-in",
        "total": naira(total),
        "paid_now": naira(amount_paid),
        "customer_will_owe": naira(total - amount_paid),
        "low_or_out_of_stock_after_sale": running_low,
        "next_step": (
            "NOT SAVED YET. Tell the owner to check the card below and tap Confirm."
        ),
    }


def _propose_payment(args, ctx):
    args = args or {}
    debtor, candidates = find_debtor(args.get("customer_name", ""))
    if debtor is None:
        if candidates:
            names = ", ".join(c["customer"] for c in candidates)
            return {"error": f"Which customer do you mean? Customers who owe money: {names}."}
        return {"error": "No customer with that name owes the shop money."}

    raw_amount = args.get("amount")
    try:
        amount = debtor["owed"] if raw_amount in (None, "", 0) else parse_amount(raw_amount)
    except SaleError as error:
        return {"error": str(error)}
    if amount > debtor["owed"]:
        return {"error": f"{debtor['customer']} only owes {naira(debtor['owed'])}."}

    ctx["actions"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "type": "payment",
            "status": "pending",
            "customer": debtor["customer"],
            "amount": amount,
            "owed_before": debtor["owed"],
            "owed_after": debtor["owed"] - amount,
        }
    )
    return {
        "prepared": True,
        "saved": False,
        "customer": debtor["customer"],
        "amount_received": naira(amount),
        "still_owes_after": naira(debtor["owed"] - amount),
        "next_step": "NOT SAVED YET. Tell the owner to check the card below and tap Confirm.",
    }


TOOL_FUNCTIONS = {
    "get_business_summary": _summary,
    "list_products": _products,
    "list_low_stock": _low_stock,
    "get_product": _one_product,
    "list_recent_sales": _recent,
    "get_product_performance": _product_performance,
    "list_debtors": _debtors,
    "draft_restock_plan": _restock,
    "draft_debt_reminder": _debt_reminder,
    "propose_sale": _propose_sale,
    "propose_payment": _propose_payment,
}


def run_tool(name, arguments, ctx=None):
    """Execute one tool. No tool here writes to the database; propose_* only add a card to ctx."""
    ctx = ctx if ctx is not None else {"actions": [], "trace": []}
    tool = TOOL_FUNCTIONS.get(name)
    if tool is None:
        return {"error": "That tool does not exist. You can read records and prepare actions only."}
    try:
        return tool(arguments or {}, ctx)
    except Exception:
        logger.exception("Tool %s failed", name)
        return {"error": "The shop records could not be read for that request."}


def _summarise(name, result) -> str:
    """One short line shown in the 'How I worked this out' panel."""
    try:
        if "error" in result:
            return "⚠️ " + str(result["error"])[:110]
        if name == "get_business_summary":
            return f"{result['transactions']} sales, revenue {result['total_revenue']}"
        if name == "list_products":
            return f"{len(result['products'])} products"
        if name == "list_low_stock":
            return f"{len(result['products'])} product(s) low"
        if name == "get_product":
            return f"{len(result['matches'])} match(es)"
        if name == "list_recent_sales":
            return f"{len(result['sales'])} sales read"
        if name == "get_product_performance":
            return f"{len(result['products'])} products compared"
        if name == "list_debtors":
            return f"{len(result['customers'])} customer(s) owe {result['total_owed']}"
        if name == "draft_restock_plan":
            if "items" not in result:
                return result.get("message", "Nothing to restock")
            return f"{len(result['items'])} items, about {result['total_estimated_cost']}"
        if name == "draft_debt_reminder":
            return f"Reminder for {result['customer']} ({result['owes']})"
        if name == "propose_sale":
            return f"Waiting for your confirmation · total {result['total']}"
        if name == "propose_payment":
            return f"Waiting for your confirmation · {result['amount_received']}"
    except Exception:
        pass
    return "done"


# --------------------------------------------------------------------------- agent loop

def _history_text(history) -> str:
    lines = []
    for message in (history or [])[-6:]:
        role = message.get("role", "user")
        content = str(message.get("content", "")).strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines) if lines else "None"


def _generate(client, contents, config):
    last_error = None
    for attempt in range(2):
        try:
            return client.models.generate_content(model=MODEL, contents=contents, config=config)
        except Exception as error:  # transient 429/503 are common on free tiers
            last_error = error
            logger.warning("Gemini call failed (attempt %s): %s", attempt + 1, error)
            time.sleep(1.5)
    raise last_error


def run_agent(question, history=None, on_step=None, audio=None) -> dict:
    """Run the agent for one owner message.

    audio: optional {"data": bytes, "mime_type": "audio/wav"} voice note.
    Returns {"answer": str, "trace": [...], "actions": [...]}.
    """
    cleaned = (question or "").strip()
    if not cleaned and not audio:
        raise ValueError("Enter a message.")
    if len(cleaned) > 500:
        raise ValueError("Please keep the message under 500 characters.")
    key = _get_api_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    prompt = (
        f"Current time in Lagos: {now_lagos():%A %d %B %Y, %H:%M}.\n\n"
        f"Previous conversation:\n{_history_text(history)}\n\n"
    )
    if audio:
        prompt += (
            "Current message: the owner sent the attached voice note. Listen to it and respond to it. "
            'Start your reply with one line: 🎙️ I heard: "<what they said>".'
        )
    else:
        prompt += f"Current message:\n{cleaned}"

    parts = [types.Part.from_text(text=prompt)]
    if audio:
        parts.append(types.Part.from_bytes(data=audio["data"], mime_type=audio["mime_type"]))
    contents = [types.Content(role="user", parts=parts)]

    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=TOOLS,
        temperature=0.2,
    )

    ctx = {"actions": [], "trace": []}
    for _ in range(MAX_STEPS):
        response = _generate(client, contents, config)
        calls = response.function_calls or []
        if not calls:
            text = (response.text or "").strip() or "I could not find an answer in the shop records."
            return {"answer": text, "trace": ctx["trace"], "actions": ctx["actions"]}

        contents.append(response.candidates[0].content)
        results = []
        for call in calls:
            arguments = dict(call.args) if call.args else {}
            label = STEP_LABELS.get(call.name, call.name)
            if on_step:
                on_step(label)
            result = run_tool(call.name, arguments, ctx)
            ctx["trace"].append(
                {
                    "tool": call.name,
                    "label": label,
                    "args": arguments,
                    "summary": _summarise(call.name, result),
                }
            )
            results.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": json.loads(json.dumps(result, default=str))},
                )
            )
        contents.append(types.Content(role="user", parts=results))

    return {
        "answer": "I could not finish that from the shop records. Please ask a more specific question.",
        "trace": ctx["trace"],
        "actions": ctx["actions"],
    }


def ask_assistant(question, history=None) -> str:
    """Text-only wrapper kept for simple callers."""
    return run_agent(question, history)["answer"]
