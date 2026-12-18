"""Runs a proposal the owner has confirmed. Only the Confirm button calls this.

The AI agent never imports this module, so it has no way to save a sale or a payment.
"""

from formatting import naira
from queries import record_cart, record_payment


def execute_action(action: dict) -> str:
    """Save a confirmed proposal and return a plain-language result."""
    kind = action.get("type")

    if kind == "sale":
        result = record_cart(
            [(line["product_id"], line["quantity"]) for line in action["lines"]],
            customer=action.get("customer", ""),
            amount_paid=action.get("amount_paid"),
        )
        names = ", ".join(f"{line['quantity']} × {line['product']}" for line in result["lines"])
        text = f"Recorded {names} for {naira(result['total'])}."
        if result["owed"]:
            text += f" {result['customer']} owes {naira(result['owed'])}."
        low = [l["product"] for l in result["lines"] if l["remaining_quantity"] <= 0]
        if low:
            text += f" Out of stock now: {', '.join(low)}."
        return text

    if kind == "payment":
        result = record_payment(action["customer"], action["amount"])
        text = f"Recorded {naira(result['amount'])} from {result['customer']}."
        if result["remaining_owed"]:
            text += f" Still owes {naira(result['remaining_owed'])}."
        else:
            text += " Fully paid."
        return text

    raise ValueError("Unknown action type.")
