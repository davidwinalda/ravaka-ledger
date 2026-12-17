# Acme Billing Operations Manual

This manual describes how the Acme billing service is operated. It is written
for the on-call engineer who has to make a decision without waking anyone up.

## 1. Scope

The service computes invoice totals for orders placed through the Acme
storefront. Each order has one or more lines. A line has a quantity, a unit
price, and an optional discount. The invoice total applies the discount first
and the tax rate second. This ordering is a legal requirement in the markets we
serve, not an implementation detail.

## 2. Retries

Carrier calls are retried inside a window. The window was widened after
incident-2211, when a regional carrier was slow to recover and a narrow window
turned a short outage into a pile of failed orders. On-call engineers should
not tune the window during an incident; it is a configuration value and the
change has to go through review.

If a retry storm is suspected, look at the carrier latency first. Do not lower
the retry count to compensate for a slow downstream; that just moves the
failures to the customer.

## 3. Tax and discounts

Tax is computed on the discounted subtotal. A common mistake is to compute tax
on the raw subtotal and subtract the discount afterwards. The two orders differ
by exactly `discount * tax_rate`, which is small per invoice and large per
month. Finance reconciles this number every Monday and will file a ticket if it
is off.

The tax rate is a single service-wide value. Do not hard-code it in a report or
a notebook; import it from the configuration module so that a rate change is
one edit.

## 4. Currency

The default currency is the one configured for the deployment. Supported
currencies are listed next to it. Adding a currency requires:

1. a line in the supported list,
2. a rounding test for that currency,
3. a note in the changelog.

The storefront shows the currency before the amount. Do not add a currency
symbol to the stored value; formatting is a presentation concern.

## 5. Reports

The order report pages through orders in fixed-size pages. The page size is a
configuration value because the storefront and the back office want different
sizes. If a report looks truncated, check the page number before checking the
data.

Revenue in the report is the sum of line totals minus discounts, without tax.
That is intentional: the finance team adds tax separately from the ledger, and
double counting tax is worse than omitting it.

## 6. Testing

Run the unit tests before every deploy:

```bash
python3 -m unittest discover -s tests -v
```

A failing test is a stop sign. If the test is wrong, fix the test in the same
change and explain why in the changelog. Do not delete a test to make the suite
green.

## 7. Incident checklist

1. Confirm the incident channel and the current severity.
2. Check the latest deploy and whether the failure started with it.
3. Prefer a rollback over a forward fix during customer impact.
4. Write down timestamps as you go; the postmortem is easier to write while
   the events are fresh.
5. After recovery, reconcile the day's totals against finance's numbers.

## 8. Data handling

Orders contain customer names. Do not paste raw order files into chat tools,
tickets, or external services. Use the anonymized sample file for debugging.
The sample file keeps the shape of the data and none of the real customers.

## 9. Ownership

The billing library is owned by the payments team. The report is owned by the
back-office team. When in doubt, ask in the billing channel rather than
guessing in production.

## 10. Release notes

Every release gets a changelog entry with a date, a short description, and a
link to the incident if there was one. The changelog is the first place an
on-call engineer looks, so keep it honest and keep it current.
