import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.sortutil import dedupe


class HiddenT08(unittest.TestCase):
    def test_order(self):
        self.assertEqual(dedupe([3, 1, 3, 2, 1]), [3, 1, 2])
        self.assertEqual(dedupe(["b", "a", "b", "c", "a"]), ["b", "a", "c"])
        self.assertEqual(dedupe([]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
