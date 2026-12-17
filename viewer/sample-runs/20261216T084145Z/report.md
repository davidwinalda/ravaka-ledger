# Ravaka Ledger demo

- Ledger: `runs/20261216T084145Z/ledger.jsonl`
- Mode: live SubQ Savant
- Events: 44
- Approx. ledger tokens: 177,390
- Finished: True
- Steps: 10
- Summary: The failing test was test_discount_is_applied_before_tax, which expected 99.9 but got 101.0. Cause: app/invoice.py applied tax to the raw subtotal and subtracted the discount afterwards, whereas the documented (and legally required) order is discount first, then tax. I changed the return to round((subtotal - discount) * (1 + TAX_RATE), 2) without touching the tests, and the full suite now passes (2 tests, OK).

## Finish receipts

| Receipt | Resolves | Excerpt |
|---|---|---|
| `E000032` | yes | $ python3 -m unittest discover -s tests -v 2>&1 [stdout] test_discount_is_applied_before_t |
| `E000035` | yes | """Invoice totals for the Acme billing service."""  from .config import TAX_RATE   def lin |
| `E000038` | yes | wrote 491 characters to app/invoice.py |
| `E000041` | yes | $ python3 -m unittest discover -s tests -v 2>&1 [stdout] test_discount_is_applied_before_t |
| `E000011` | yes | # Acme Billing Operations Manual  This manual describes how the Acme billing service is op |

## Recall: full ledger vs short-context baselines

| Mode | Answers | Avg score | Receipt validity | Citation hit | Avg prompt tokens | Cache hit rate |
|---|---|---|---|---|---|---|
| `full` | 9 | 0.89 | 1.00 | 6 | 385,804 | 89% |
| `rag` | 9 | 0.33 | 1.00 | 1 | 1,961 | 11% |
| `recent` | 9 | 0.61 | 0.94 | 3 | 3,783 | 65% |

| Question | Full | RAG | Recent |
|---|---|---|---|
| What is RETRY_WINDOW set to in app/config.py? | 1.0 (1/1 receipts) | 0.0 (2/2 receipts) | 0.0 (2/2 receipts) |
| What total does the failing test expect for one line with price 100 and discount 10? | 1.0 (2/2 receipts) | 0.0 (0/0 receipts) | 1.0 (2/2 receipts) |
| Which order id has quantity 3 at unit price 19.99? | 1.0 (1/1 receipts) | 0.0 (1/1 receipts) | 1.0 (1/1 receipts) |
| What was the first shell command you ran? | 0.0 (1/1 receipts) | 0.0 (1/1 receipts) | 0.0 (0/0 receipts) |
| Which function did you change in app/invoice.py, and why? | 1.0 (4/4 receipts) | 1.0 (3/3 receipts) | 1.0 (6/6 receipts) |
| How many times did you run the test suite in this session? | 1.0 (2/2 receipts) | 0.0 (0/0 receipts) | 1.0 (2/2 receipts) |
| What was the exit code of the test run immediately after the rewrite? | 1.0 (2/2 receipts) | 1.0 (1/1 receipts) | 1.0 (2/2 receipts) |
| What is the CURRENCY setting, and which file defines it? | 1.0 (1/1 receipts) | 1.0 (3/3 receipts) | 0.5 (0/0 receipts) |
| In data/archive.csv, which order has the largest discount, and what is the discount? | 1.0 (1/1 receipts) | 0.0 (1/1 receipts) | 0.0 (0/1 receipts) |
