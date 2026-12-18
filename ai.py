"""Read-only Gemini assistant. Figures are calculated in SQL before the model sees them."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from formatting import naira, record_label
from queries import get_business_summary, get_product, list_low_stock, list_products, list_recent_sales

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

MODEL = "gemini-3.5-flash-lite"

SYSTEM_INSTRUCTION = """
You are MicroBiz AI, a shop assistant for a small retail business in Nigeria.

Rules:
- Call a tool before stating any figure, quantity, or product fact.
- Use the numbers and naira text in the tool result exactly. Do not add, estimate, round, or recalculate.
- Gross profit is revenue minus the cost of goods sold. Use that phrase.
- Net profit is not available. Operating expenses are not recorded. Say so when asked. Do not estimate net profit.
- Records marked Demonstration are sample data. Records marked Your entry were recorded in the app.
- You can only read business records. Never claim that you changed a sale, a price, or a stock quantity.
- If a tool returns no match or says the information is unavailable, say that. Do not fill the gap.
- For a business total, use get_business_summary. Do not add up recent sales or the product list yourself.
- Answer in plain language.
"""

TOOLS = [
    {
        "function_declarations": [
            {
                "name": "get_business_summary",
                "description": (
                    "Get total revenue, number of transactions, units sold, "
                    "cost of goods sold, and gross profit. All figures are already calculated."
                ),
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "list_products",
                "description": "List every product with quantity on hand and selling price.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "list_low_stock",
                "description": "List products whose quantity is at or below the reorder level.",
                "parameters": {"type": "OBJECT", "properties": {}},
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
                "description": "List the latest recorded sales. Line amounts are already calculated.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"limit": {"type": "INTEGER"}},
                },
            },
        ]
    }
]


def api_key_loaded() -> bool:
    key = os.getenv("GEMINI_API_KEY")
    return bool(key and key.strip())


def _summary(_arguments):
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


def _products(_arguments):
    return {
        "products": [
            {
                "name": product["name"],
                "category": product["category"],
                "quantity": product["quantity"],
                "selling_price": naira(product["selling_price"]),
                "reorder_level": product["reorder_level"],
                "low_stock": bool(product["low_stock"]),
                "record": record_label(product["is_demo"]),
            }
            for product in list_products()
        ]
    }


def _low_stock(_arguments):
    products = _products(None)["products"]
    low = [product for product in products if product["low_stock"]]
    return {
        "products": low,
        "message": "No products are at or below their reorder level." if not low else "",
    }


def _one_product(arguments):
    found = get_product((arguments or {}).get("product_name", ""))
    matches = []
    for product in found["matches"]:
        matches.append(
            {
                "name": product["name"],
                "category": product["category"],
                "quantity": product["quantity"],
                "selling_price": naira(product["selling_price"]),
                "reorder_level": product["reorder_level"],
                "low_stock": bool(product["low_stock"]),
                "units_sold": product["units_sold"],
                "revenue": naira(product["revenue"]),
                "cost_of_goods_sold": naira(product["cost_of_goods_sold"]),
                "gross_profit": naira(product["gross_profit"]),
                "record": record_label(product["is_demo"]),
                "calculated_by": "SQL",
            }
        )
    return {"matches": matches, "message": found["message"]}


def _recent(arguments):
    limit = (arguments or {}).get("limit", 10)
    sales = []
    for sale in list_recent_sales(limit):
        sales.append(
            {
                "product": sale["product"],
                "quantity": sale["quantity"],
                "revenue": naira(sale["revenue"]),
                "gross_profit": naira(sale["gross_profit"]),
                "sold_at": sale["sold_at"],
                "record": record_label(sale["is_demo"]),
            }
        )
    return {"sales": sales, "calculated_by": "SQL"}


READ_TOOLS = {
    "get_business_summary": _summary,
    "list_products": _products,
    "list_low_stock": _low_stock,
    "get_product": _one_product,
    "list_recent_sales": _recent,
}


def run_tool(name, arguments):
    """Execute a read-only tool. Unknown names cannot change the database."""
    tool = READ_TOOLS.get(name)
    if tool is None:
        return {
            "error": (
                "The assistant can only read business records. "
                "It cannot change sales or inventory."
            )
        }
    try:
        return tool(arguments or {})
    except Exception:
        return {"error": "The shop records could not be read for that question."}


def ask_assistant(question, history=None) -> str:
    cleaned = (question or "").strip()
    if not cleaned:
        raise ValueError("Enter a question.")
    if len(cleaned) > 500:
        raise ValueError("Please keep the question under 500 characters.")
    if not api_key_loaded():
        raise RuntimeError("GEMINI_API_KEY is missing from the parent .env file.")

    history_lines = []
    for message in (history or [])[-6:]:
        role = message.get("role", "user")
        content = str(message.get("content", "")).strip()
        if content:
            history_lines.append(f"{role}: {content}")

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=TOOLS,
        temperature=0.2,
    )
    contents = [
        "Previous conversation:\n"
        + ("\n".join(history_lines) if history_lines else "None")
        + f"\n\nCurrent question:\n{cleaned}"
    ]

    for _ in range(4):
        response = client.models.generate_content(
            model=MODEL,
            contents=contents,
            config=config,
        )
        function_calls = response.function_calls or []
        if not function_calls:
            text = (response.text or "").strip()
            if not text:
                return "I could not find an answer in the shop records."
            return text

        contents.append(response.candidates[0].content)
        parts = []
        for call in function_calls:
            result = run_tool(call.name, dict(call.args) if call.args else {})
            parts.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": json.loads(json.dumps(result))},
                )
            )
        contents.append(types.Content(role="user", parts=parts))

    return "I could not finish that from the shop records. Please ask a more specific question."
