import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.money import format_money, parse_money


class HiddenT07(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_money("$1,234.50"), 123450)
        self.assertEqual(parse_money("12.3"), 1230)
        self.assertEqual(parse_money("-$0.50"), -50)
        self.assertEqual(parse_money("0"), 0)
        self.assertEqual(parse_money("1000"), 100000)
        self.assertEqual(parse_money("$1,000"), 100000)

    def test_parse_invalid(self):
        for text in ("abc", "1.234", "$", "1,2", "", "1..2"):
            with self.assertRaises(ValueError):
                parse_money(text)

    def test_format(self):
        self.assertEqual(format_money(0), "$0.00")
        self.assertEqual(format_money(123450), "$1,234.50")
        self.assertEqual(format_money(-50), "-$0.50")
        self.assertEqual(format_money(5), "$0.05")
        self.assertEqual(format_money(-123456), "-$1,234.56")


if __name__ == "__main__":
    unittest.main(verbosity=2)
