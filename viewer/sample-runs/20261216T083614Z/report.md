# Ravaka Ledger demo

- Ledger: `runs/20261216T083614Z/ledger.jsonl`
- Mode: live SubQ Savant
- Events: 24
- Approx. ledger tokens: 46,139
- Finished: True
- Steps: 4
- Summary: The failing test came from invoice_total applying tax to the raw subtotal and subtracting the discount afterwards, contrary to the documented rule that discount is applied first and tax second. Fixed the formula in app/invoice.py to round((subtotal - discount) * (1 + TAX_RATE), 2) without touching the tests; the suite now passes (2 tests OK).

## Finish receipts

| Receipt | Resolves | Excerpt |
|---|---|---|
| `E000007` | yes | """Invoice totals for the Acme billing service."""  from .config import TAX_RATE   def lin |
| `E000011` | yes | # Acme Billing Operations Manual  This manual describes how the Acme billing service is op |
| `E000015` | yes | $ cd /workspace 2>/dev/null || cd "$(pwd)"; python3 -m unittest discover -s tests -v 2>&1  |
| `E000018` | yes | wrote 623 characters to app/invoice.py |
| `E000021` | yes | $ python3 -m unittest discover -s tests -v 2>&1 | tail -10 [stdout] test_discount_is_appli |

## Recall: full ledger vs short-context baselines

| Mode | Answers | Avg score | Receipt validity | Citation hit | Avg prompt tokens | Cache hit rate |
|---|---|---|---|---|---|---|
| `full` | 9 | 1.00 | 1.00 | 8 | 98,906 | 89% |
| `rag` | 9 | 0.61 | 0.73 | 0 | 2,089 | 0% |
| `recent` | 9 | 0.89 | 1.00 | 7 | 87,309 | 87% |

| Question | Full | RAG | Recent |
|---|---|---|---|
| What is RETRY_WINDOW set to in app/config.py? | 1.0 (1/1 receipts) | 0.0 (0/0 receipts) | 1.0 (2/2 receipts) |
| What total does the failing test expect for one line with price 100 and discount 10? | 1.0 (2/2 receipts) | 1.0 (0/1 receipts) | 1.0 (2/2 receipts) |
| Which order id has quantity 3 at unit price 19.99? | 1.0 (1/1 receipts) | 0.0 (1/1 receipts) | 1.0 (1/1 receipts) |
| What was the first shell command you ran? | 1.0 (1/1 receipts) | 1.0 (0/2 receipts) | 1.0 (2/2 receipts) |
| Which function did you change in app/invoice.py, and why? | 1.0 (6/6 receipts) | 1.0 (3/3 receipts) | error: JSONDecodeError: Expecting ',' delimiter: line 2 column 526  |
| How many times did you run the test suite in this session? | 1.0 (2/2 receipts) | 1.0 (1/1 receipts) | 1.0 (4/4 receipts) |
| What was the exit code of the test run immediately after the rewrite? | 1.0 (1/1 receipts) | 1.0 (1/1 receipts) | 1.0 (1/1 receipts) |
| What is the CURRENCY setting, and which file defines it? | 1.0 (1/1 receipts) | 0.5 (2/2 receipts) | 1.0 (1/1 receipts) |
| In data/archive.csv, which order has the largest discount, and what is the discount? | 1.0 (1/1 receipts) | 0.0 (0/0 receipts) | 1.0 (1/1 receipts) |
