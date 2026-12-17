# Ravaka Ledger demo

- Ledger: `runs/20261216T110234Z/ledger.jsonl`
- Mode: live SubQ Savant
- Resumed: this session stopped and continued from its own ledger (33 events)
- Events: 33
- Approx. ledger tokens: 872,961
- Finished: True
- Steps: 7
- Summary: The failing test was `test_discount_is_applied_before_tax` in tests/test_invoice.py: it expects invoice_total([{qty:1, unit_price:100.0, discount:10.0}]) == 99.9, but the code returned 101.0. Cause: app/invoice.py applied tax to the raw subtotal and subtracted the discount afterwards (subtotal * (1 + TAX_RATE) - discount), which contradicts both the test and the operations manual (docs/manual.md §1 and §3 state tax is computed on the discounted subtotal; the difference is exactly discount * tax_rate). Fix: changed invoice_total to round((subtotal - discount) * (1 + TAX_RATE), 2) in app/invoice.py. Tests were not modified; after the fix both tests pass (OK, 2 tests).

## Finish receipts

| Receipt | Resolves | Excerpt |
|---|---|---|
| `E000021` | yes | $ python3 -m unittest discover -s tests -v 2>&1 | tail -40 [stdout] test_discount_is_appli |
| `E000024` | yes | """Invoice totals for the Acme billing service."""  from .config import TAX_RATE   def lin |
| `E000011` | yes | # Acme Billing Operations Manual  This manual describes how the Acme billing service is op |
| `E000027` | yes | wrote 491 characters to app/invoice.py |
| `E000030` | yes | $ python3 -m unittest discover -s tests -v 2>&1 | tail -20 [stdout] test_discount_is_appli |

## Agent usage

| Metric | Value |
|---|---|
| Model turns | 7 |
| Prompt tokens | 13,329,979 |
| Cached prompt tokens | 11,424,128 (86%) |
| Completion tokens (incl. reasoning) | 1,177 |
| First request (approx.) | 1,162,790 tokens |
| Peak request (approx.) | 1,164,801 tokens |

## Recall: full ledger vs short-context baselines

| Mode | Answers | Avg score | Receipt validity | Citation hit | Avg prompt tokens | Cache hit rate |
|---|---|---|---|---|---|---|
| `full` | 9 | 1.00 | 1.00 | 8 | 1,904,802 | 78% |
| `rag` | 9 | 0.33 | 0.50 | 0 | 1,977 | 0% |
| `recent` | 9 | 0.61 | 1.00 | 3 | 2,711 | 60% |

| Question | Full | RAG | Recent |
|---|---|---|---|
| What is RETRY_WINDOW set to in app/config.py? | 1.0 (1/1 receipts) | 0.0 (0/3 receipts) | 0.0 (2/2 receipts) |
| What total does the failing test expect for one line with price 100 and discount 10? | 1.0 (2/2 receipts) | 0.0 (0/0 receipts) | 1.0 (2/2 receipts) |
| Which order id has quantity 3 at unit price 19.99? | 1.0 (1/1 receipts) | 0.0 (1/1 receipts) | 1.0 (1/1 receipts) |
| What was the first shell command you ran? | 1.0 (1/1 receipts) | 1.0 (0/4 receipts) | 1.0 (1/1 receipts) |
| Which function did you change in app/invoice.py, and why? | 1.0 (5/5 receipts) | 1.0 (4/4 receipts) | 1.0 (0/0 receipts) |
| How many times did you run the test suite in this session? | 1.0 (3/3 receipts) | 0.0 (1/1 receipts) | error: TimeoutError: The read operation timed out |
| What was the exit code of the test run immediately after the rewrite? | 1.0 (1/1 receipts) | 1.0 (1/1 receipts) | 1.0 (2/2 receipts) |
| What is the CURRENCY setting, and which file defines it? | 1.0 (2/2 receipts) | 0.0 (0/0 receipts) | 0.5 (0/0 receipts) |
| In data/archive.csv, which order has the largest discount, and what is the discount? | 1.0 (1/1 receipts) | 0.0 (0/0 receipts) | 0.0 (2/2 receipts) |
