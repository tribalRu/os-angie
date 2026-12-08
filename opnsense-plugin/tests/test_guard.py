"""Guard tests: shared vectors (also run by PHP) plus breakout and context checks."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import guard  # noqa: E402


class GuardTest(unittest.TestCase):
    def test_vectors(self):
        with open(os.path.join(HERE, "vectors", "guard.json"), encoding="utf-8") as f:
            vectors = json.load(f)
        for vec in vectors:
            errors = guard.check_extra(vec["text"], vec["context"])
            self.assertEqual(not errors, vec["ok"], f'{vec["context"]}: {vec["text"]!r} -> {errors}')

    def test_breakout_rejected(self):
        errors = guard.check_extra("} server { listen 1;", "site")
        self.assertTrue(errors)
        self.assertTrue(any("brace" in e for e in errors), errors)

    def test_too_long_rejected(self):
        self.assertTrue(guard.check_extra("a 1;" * 5000, "site"))

    def test_unknown_context_rejected(self):
        self.assertTrue(guard.check_extra("a 1;", "nope"))

    def test_empty_text_ok(self):
        self.assertEqual(guard.check_extra("", "site"), [])
        self.assertEqual(guard.check_extra("  \n ", "site"), [])


if __name__ == "__main__":
    unittest.main()
