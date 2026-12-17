import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.config import parse_config


class HiddenT05(unittest.TestCase):
    def test_parse(self):
        text = "a=1\nb = x=y\n# c=3\n\n  k = v  \n"
        self.assertEqual(
            parse_config(text),
            {"a": "1", "b": "x=y", "k": "v"},
        )
        self.assertEqual(parse_config("empty="), {"empty": ""})

    def test_invalid(self):
        for text in ("novalue", "=1", " = 2"):
            with self.assertRaises(ValueError):
                parse_config(text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
