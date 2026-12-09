import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
import status  # noqa: E402
import reconfigure as r  # noqa: E402


def cfg(enabled=True, sites=1):
    return {"enabled": enabled, "http": {}, "modules": [],
            "sites": [{"enabled": True, "listen": ["127.0.0.1:8080"]} for _ in range(sites)]}


class StatusTest(unittest.TestCase):
    def test_running_applied(self):
        applied = {"enabled": True, "config_sha256": "x", "sites": 2, "listens": ["0.0.0.0:80"]}
        out = status.build_status(True, 4242, cfg(True, 2), applied, unapplied=False)
        self.assertEqual(out["status"], "ok")
        self.assertEqual((out["running"], out["pid"], out["unapplied_changes"]), (True, 4242, False))
        self.assertEqual(out["saved"], {"enabled": True, "sites": 2})
        self.assertEqual(out["active_listens"], ["0.0.0.0:80"])

    def test_not_running_has_no_active_listens(self):
        out = status.build_status(False, None, cfg(False, 0), None, unapplied=False)
        self.assertEqual(out["active_listens"], [])
        self.assertIsNone(out["applied"])

    def test_disabled_applied_has_no_active_listens(self):
        applied = {"enabled": False, "config_sha256": None, "sites": 1, "listens": ["0.0.0.0:80"]}
        out = status.build_status(True, 1, cfg(False), applied, unapplied=True)
        self.assertEqual(out["active_listens"], [])
        self.assertTrue(out["unapplied_changes"])


if __name__ == "__main__":
    unittest.main()
