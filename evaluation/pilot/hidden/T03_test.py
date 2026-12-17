import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.textstats import word_count, words


class HiddenT03(unittest.TestCase):
    def test_punctuation(self):
        self.assertEqual(words("Hello, world!"), ["hello", "world"])
        self.assertEqual(words("  A  A! "), ["a", "a"])
        self.assertEqual(words("foo_bar baz42"), ["foo", "bar", "baz42"])

    def test_empty_and_count(self):
        self.assertEqual(words("   "), [])
        self.assertEqual(word_count("One, two; three."), 3)
        self.assertEqual(word_count(""), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
