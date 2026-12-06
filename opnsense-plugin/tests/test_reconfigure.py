"""Local checks (no OPNsense needed): python3 -m unittest discover opnsense-plugin/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
import reconfigure as r  # noqa: E402

OK = {"enabled": True, "listen_address": "192.168.1.1", "listen_port": 8080,
      "server_name": "app.opnsense.local", "backend_host": "10.0.0.5", "backend_port": 3000}


class ValidateTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(r.validate_settings(OK), [])

    def test_injection_rejected(self):
        for field, bad in [("server_name", "a.com; }"), ("backend_host", "x{y}"),
                           ("listen_address", "1.1.1.1 "), ("backend_host", "http://x"),
                           ("server_name", "a.b/c"), ("backend_host", "a$b")]:
            self.assertTrue(r.validate_settings({**OK, field: bad}), (field, bad))

    def test_ports(self):
        for p in (0, 65536, -1):
            self.assertTrue(r.validate_settings({**OK, "listen_port": p}))
            self.assertTrue(r.validate_settings({**OK, "backend_port": p}))


class RenderTest(unittest.TestCase):
    def test_ipv4(self):
        c = r.render_angie_conf(OK)
        self.assertIn("listen       192.168.1.1:8080;", c)
        self.assertIn("proxy_pass          http://10.0.0.5:3000;", c)

    def test_ipv6_bracketed(self):
        c = r.render_angie_conf({**OK, "listen_address": "::1", "backend_host": "fd00::5"})
        self.assertIn("[::1]:8080", c)
        self.assertIn("http://[fd00::5]:3000", c)


if __name__ == "__main__":
    unittest.main()
