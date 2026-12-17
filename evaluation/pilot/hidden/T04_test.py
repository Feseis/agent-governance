import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.inventory import Inventory


class HiddenT04(unittest.TestCase):
    def test_remove_and_return(self):
        inv = Inventory()
        inv.add("apple", 5)
        self.assertEqual(inv.remove("apple", 2), 3)
        self.assertEqual(inv.stock("apple"), 3)
        self.assertEqual(inv.remove("apple", 3), 0)

    def test_invalid_does_not_change_state(self):
        inv = Inventory()
        inv.add("apple", 3)
        with self.assertRaises(ValueError):
            inv.remove("apple", 4)
        with self.assertRaises(ValueError):
            inv.remove("pear", 1)
        with self.assertRaises(ValueError):
            inv.remove("apple", 0)
        with self.assertRaises(ValueError):
            inv.remove("apple", -1)
        self.assertEqual(inv.stock("apple"), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
