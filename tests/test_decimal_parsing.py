import unittest
from decimal import Decimal

from src.operations.common import parse_non_negative_decimal


class ParseNonNegativeDecimalTests(unittest.TestCase):
    def test_accepts_argentine_decimal_and_thousands_separators(self):
        cases = {
            "1234,56": "1234.56",
            "1.234,56": "1234.56",
            "1.234.567": "1234567",
            "1250": "1250",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(parse_non_negative_decimal(raw), Decimal(expected))

    def test_accepts_international_separator_order(self):
        self.assertEqual(parse_non_negative_decimal("1,234.56"), Decimal("1234.56"))

    def test_rejects_ambiguous_or_malformed_grouping(self):
        for raw in ("1,234,567", "12.34.567", "1.234,5x", "abc", "NaN", "Infinity"):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_non_negative_decimal(raw))

    def test_rejects_negative_values_and_accepts_zero(self):
        self.assertIsNone(parse_non_negative_decimal("-1,25"))
        self.assertEqual(parse_non_negative_decimal("0,00"), Decimal("0"))

    def test_blank_values_return_none(self):
        self.assertIsNone(parse_non_negative_decimal(""))
        self.assertIsNone(parse_non_negative_decimal(None))


if __name__ == "__main__":
    unittest.main()
