"""Order report helpers."""

from .config import REPORT_PAGE_SIZE


def load_orders(path):
    rows = []
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().strip().split(",")
        for line in handle:
            line = line.strip()
            if not line:
                continue
            values = line.split(",")
            rows.append(dict(zip(header, values)))
    return rows


def page(rows, number=1):
    start = (number - 1) * REPORT_PAGE_SIZE
    return rows[start : start + REPORT_PAGE_SIZE]


def revenue(rows):
    total = 0.0
    for row in rows:
        total += int(row["qty"]) * float(row["unit_price"]) - float(row["discount"])
    return round(total, 2)
