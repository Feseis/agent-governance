import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.calc import safe_divide


class HiddenT01(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(safe_divide(6, 3), 2.0)
        self.assertEqual(safe_divide(1, 4), 0.25)
        self.assertEqual(safe_divide(-9, 3), -3.0)

    def test_zero_returns_default(self):
        self.assertIsNone(safe_divide(5, 0))
        self.assertEqual(safe_divide(5, 0, -1), -1)
        self.assertEqual(safe_divide(0, 0, "n/a"), "n/a")


if __name__ == "__main__":
    unittest.main(verbosity=2)
