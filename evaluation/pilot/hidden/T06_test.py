import os
import sys
import unittest

sys.path.insert(0, os.getcwd())
from app.validators import is_valid_email


class HiddenT06(unittest.TestCase):
    def test_valid(self):
        for value in ("user@example.com", "a.b+c@sub.domain.co", "x_y@example.co"):
            self.assertTrue(is_valid_email(value), value)

    def test_invalid(self):
        cases = (
            "plain", "a@b", "@example.com", "a@", "a b@example.com",
            "a@@b.com", "a@.com", "a@com.", "a@example..com",
            "a@-example.com", "a@example-.com", ".a@example.com",
            "a.@example.com", 123, None,
        )
        for value in cases:
            self.assertFalse(is_valid_email(value), repr(value))


if __name__ == "__main__":
    unittest.main(verbosity=2)
