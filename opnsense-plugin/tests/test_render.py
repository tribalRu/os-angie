import difflib
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import modules, render  # noqa: E402
from angie_lib.serialize import UnsafeValue  # noqa: E402

PATHS = render.Paths(pid="/run/test.pid", error_log="/log/err.log", access_log="/log/access.log",
                     mime_types="/etc/mime.types", modules_dir="/nonexistent")
GOLDEN = os.path.join(HERE, "golden")


def render_golden(body):
    available = [modules.ModuleInfo(n, True, "", modules.KNOWN.get(n, ("", ()))[1])
                 for n in body.get("available_modules", [])]
    return render.render(body["cfg"], PATHS, available)


class GoldenTest(unittest.TestCase):
    def test_golden(self):
        names = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(GOLDEN, "*.json")))
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            with self.subTest(name=name):
                body = json.load(open(os.path.join(GOLDEN, f"{name}.json"), encoding="utf-8"))
                if "error" in body:
                    with self.assertRaises(UnsafeValue) as ctx:
                        render_golden(body)
                    self.assertIn(body["error"], str(ctx.exception))
                    continue
                expected = open(os.path.join(GOLDEN, f"{name}.conf"), encoding="utf-8").read()
                actual = render_golden(body)
                diff = "".join(difflib.unified_diff(expected.splitlines(1), actual.splitlines(1), "expected", "actual"))
                self.assertEqual(actual, expected, diff)


class RenderBehaviour(unittest.TestCase):
    def load(self, name):
        return json.load(open(os.path.join(GOLDEN, f"{name}.json"), encoding="utf-8"))

    def test_no_user_text_in_identifiers(self):
        out = render_golden(self.load("special_chars"))
        self.assertNotIn("a;b", out)
        self.assertNotIn("{x}", out)
        self.assertIn("upstream s_aaaaaaaa_0000_4000_8000_000000000001 {", out)

    def test_enabled_without_sites_is_minimal_valid_config(self):
        out = render_golden(self.load("empty"))
        self.assertNotIn("server {", out)
        self.assertNotIn("upstream", out)

    def test_extra_breakout_raises(self):
        with self.assertRaises(UnsafeValue):
            render_golden(self.load("breakout_extra"))

    def test_user_header_replaces_builtin_instead_of_duplicating(self):
        out = render_golden(self.load("routes"))
        for block in out.split("location ")[1:]:
            if "proxy_pass" in block:
                self.assertEqual(block.split("\n        }")[0].count("proxy_set_header X-Real-IP"), 1, block[:60])
        self.assertIn('proxy_set_header X-Real-IP "$remote_addr";', out)

    def test_disabled_site_not_rendered(self):
        out = render_golden(self.load("disabled_site"))
        self.assertIn("on.example.com", out)
        self.assertNotIn("off.example.com", out)


if __name__ == "__main__":
    unittest.main()
