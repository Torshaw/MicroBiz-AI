"""Ready-to-send WhatsApp texts. Written by Python so every figure is exact."""

from urllib.parse import quote

from formatting import naira


def whatsapp_link(text: str) -> str:
    """Opens WhatsApp with the text filled in; the owner picks the contact."""
    return "https://wa.me/?text=" + quote(text)


def supplier_order_message(items) -> str:
    lines = ["Good day, I would like to place an order:", ""]
    for item in items:
        lines.append(f"- {item['suggested_quantity']} x {item['name']}")
    lines += ["", "Please confirm what is available and the total price. Thank you."]
    return "\n".join(lines)


def debt_reminder_message(customer: str, owed) -> str:
    return (
        f"Good day {customer}, this is a friendly reminder that you have an "
        f"outstanding balance of {naira(owed)} at my shop. "
        "Please let me know when you can make payment. Thank you."
    )
