"""The CI PHP (FreeBSD php83 base package) has no ctype or mbstring; keep standalone classes free of them."""
import glob
import os
import re
import unittest

HERE = os.path.dirname(__file__)
SRC = os.path.join(HERE, "..", "src", "opnsense", "mvc", "app")
FORBIDDEN = re.compile(r"\b(ctype_[a-z]+|mb_[a-z_]+|iconv[a-z_]*)\s*\(")


class PhpPortability(unittest.TestCase):
    def test_no_optional_extension_calls(self):
        files = glob.glob(os.path.join(SRC, "**", "*.php"), recursive=True) + glob.glob(os.path.join(HERE, "php", "*.php"))
        self.assertGreater(len(files), 10)
        for path in files:
            hit = FORBIDDEN.search(open(path, encoding="utf-8").read())
            self.assertIsNone(hit, f"{os.path.relpath(path, HERE)}: {hit.group(0) if hit else ''}")


if __name__ == "__main__":
    unittest.main()
