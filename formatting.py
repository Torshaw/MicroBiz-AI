"""Display helpers. Money values are already calculated before they reach here."""


def naira(amount) -> str:
    """Format a naira amount that was calculated in Python or SQL."""
    try:
        value = int(amount)
    except (TypeError, ValueError):
        return "₦0"
    sign = "-" if value < 0 else ""
    return f"{sign}₦{abs(value):,}"


def record_label(is_demo) -> str:
    return "Demonstration" if int(is_demo) else "Your entry"
