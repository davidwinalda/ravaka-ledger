"""Invoice totals for the Acme billing service."""

from .config import TAX_RATE


def line_total(quantity, unit_price):
    """Total for one line, rounded to cents."""
    return round(quantity * unit_price, 2)


def invoice_total(lines):
    """Subtotal, minus discounts, plus tax.

    Tax is applied to the discounted subtotal (see docs/manual.md sec. 3):
    the discount comes first, the tax rate second.
    """
    subtotal = sum(line_total(line["qty"], line["unit_price"]) for line in lines)
    discount = sum(line.get("discount", 0) for line in lines)
    return round((subtotal - discount) * (1 + TAX_RATE), 2)
