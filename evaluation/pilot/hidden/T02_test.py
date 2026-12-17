import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.calc import median


class HiddenT02(unittest.TestCase):
    def test_odd(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([5]), 5)
        self.assertEqual(median([10, -1, 4, 4, 0]), 4)

    def test_even(self):
        self.assertEqual(median([1, 2, 3, 4]), 2.5)
        self.assertEqual(median([10, 2]), 6.0)
        self.assertEqual(median([4, 1, 3, 2]), 2.5)

    def test_empty(self):
        with self.assertRaises(ValueError):
            median([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
