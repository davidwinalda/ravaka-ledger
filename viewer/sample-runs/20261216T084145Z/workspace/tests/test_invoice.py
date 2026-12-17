import unittest

from app.invoice import invoice_total


class InvoiceTotalTest(unittest.TestCase):
    def test_discount_is_applied_before_tax(self):
        lines = [{"qty": 1, "unit_price": 100.0, "discount": 10.0}]
        self.assertEqual(invoice_total(lines), 99.9)

    def test_empty_invoice(self):
        self.assertEqual(invoice_total([]), 0.0)
