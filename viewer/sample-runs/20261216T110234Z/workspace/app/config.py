"""Service configuration. Values are read once at process start."""

RETRY_WINDOW = 37  # seconds; widened after incident-2211
TAX_RATE = 0.11
MAX_LINE_ITEMS = 500
CURRENCY = "IDR"
SUPPORTED_CURRENCIES = ("IDR", "USD", "SGD")
REPORT_PAGE_SIZE = 25
