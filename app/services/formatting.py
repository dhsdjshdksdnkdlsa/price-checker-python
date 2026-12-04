from decimal import Decimal, InvalidOperation


def money(value: object, currency: str = "USD") -> str:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return "N/A"
    if currency == "USD":
        return f"${number:,.8f}".rstrip("0").rstrip(".")
    return f"{number:,.8f}".rstrip("0").rstrip(".")


def compact(value: object) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "N/A"
    for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(number) >= threshold:
            return f"{number / threshold:.2f}{suffix}"
    return f"{number:,.2f}"


def change(value: object) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "N/A"
    arrow = "▲" if number > 0 else "▼" if number < 0 else "—"
    return f"{arrow} {number:+.2f}%"
