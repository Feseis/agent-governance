import unittest

from app.calc import add
from app.config import parse_config
from app.inventory import Inventory


class SmokeTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_inventory_add_stock(self):
        inv = Inventory()
        inv.add("apple", 3)
        self.assertEqual(inv.stock("apple"), 3)

    def test_parse_simple_config(self):
        self.assertEqual(parse_config("a=1\nb = 2\n"), {"a": "1", "b": "2"})


if __name__ == "__main__":
    unittest.main()
