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


class FakeSystem:
    """Replaces run_cmd/is_running so handle_reconfigure can be tested without FreeBSD."""

    def __init__(self, running=False, test_ok=True, start_ok=True, stop_ok=True):
        self.running, self.test_ok, self.start_ok, self.stop_ok = running, test_ok, start_ok, stop_ok
        self.calls = []

    def run_cmd(self, cmd):
        import subprocess
        self.calls.append(cmd)
        ok = True
        if cmd[0] == r.ANGIE_BIN and "-t" in cmd:
            ok = self.test_ok
        elif cmd[-1] == "onestatus":
            ok = self.running
        elif cmd[-1] == "onestop":
            ok = self.stop_ok
            if ok:
                self.running = False
        elif cmd[-1] in ("start", "reload"):
            ok = self.start_ok
            if ok:
                self.running = True
        err = "" if ok else "angie: the configuration file x syntax is ok\nangie: [emerg] boom in x:19\nangie: test failed"
        return subprocess.CompletedProcess(cmd, 0 if ok else 1, "", err)

    def is_running(self):
        return self.running


class ApplyTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()
        t = lambda n: os.path.join(self.tmp, n)  # noqa: E731
        self.saved = {k: getattr(r, k) for k in (
            "CONFIG_XML", "RC_CONF_D", "ACTIVE_CONF", "CANDIDATE_CONF", "BACKUP_CONF",
            "APPLIED_META", "APPLY_LOG", "run_cmd", "is_running")}
        r.CONFIG_XML, r.RC_CONF_D = t("config.xml"), t("rc.conf.d/os_angie")
        r.ACTIVE_CONF, r.CANDIDATE_CONF = t("angie/os-angie.conf"), t("angie/os-angie.conf.candidate")
        r.BACKUP_CONF, r.APPLIED_META = t("angie/os-angie.conf.bak"), t("angie/os-angie.applied.json")
        r.APPLY_LOG = t("apply.log")
        os.makedirs(t("angie"))
        os.makedirs(t("rc.conf.d"))

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(r, k, v)

    def write_cfg(self, enabled, backend="127.0.0.1"):
        open(r.CONFIG_XML, "w").write(
            "<opnsense><OPNsense><Angie><general>"
            f"<enabled>{1 if enabled else 0}</enabled><listen_address>127.0.0.1</listen_address>"
            f"<listen_port>8080</listen_port><server_name>app.test</server_name>"
            f"<backend_host>{backend}</backend_host><backend_port>3000</backend_port>"
            "</general></Angie></OPNsense></opnsense>")

    def apply(self, fake):
        import io
        import json
        from contextlib import redirect_stdout
        r.run_cmd, r.is_running = fake.run_cmd, fake.is_running
        buf = io.StringIO()
        with redirect_stdout(buf):
            r.handle_reconfigure()
        return json.loads(buf.getvalue())

    def rc(self):
        return open(r.RC_CONF_D).read() if os.path.exists(r.RC_CONF_D) else ""

    def test_disable_stops_even_if_backend_is_broken(self):
        # regression: disabling used to fail when the candidate check failed
        open(r.RC_CONF_D, "w").write('os_angie_enable="YES"\n')
        self.write_cfg(False, backend="nonexistent.invalid")
        fake = FakeSystem(running=True, test_ok=False)
        res = self.apply(fake)
        self.assertEqual(res["status"], "ok", res)
        self.assertFalse(fake.running)
        self.assertIn('"NO"', self.rc())
        self.assertFalse(any(r.ANGIE_BIN in c[0] and "-t" in c for c in fake.calls))
        self.assertTrue(os.path.exists(r.APPLIED_META))

    def test_disable_reports_failed_stop_and_keeps_rc(self):
        open(r.RC_CONF_D, "w").write('os_angie_enable="YES"\n')
        self.write_cfg(False)
        fake = FakeSystem(running=True, stop_ok=False)
        res = self.apply(fake)
        self.assertEqual(res["status"], "error")
        self.assertIn('"YES"', self.rc())

    def test_candidate_failure_keeps_everything(self):
        self.write_cfg(True, backend="nonexistent.invalid")
        open(r.ACTIVE_CONF, "w").write("OLD")
        fake = FakeSystem(running=True, test_ok=False)
        res = self.apply(fake)
        self.assertEqual(res["status"], "error")
        self.assertIn("[emerg] boom", res["message"])
        self.assertNotIn("syntax is ok", res["message"])
        self.assertEqual(open(r.ACTIVE_CONF).read(), "OLD")
        self.assertTrue(fake.running)
        self.assertFalse(os.path.exists(r.CANDIDATE_CONF))

    def test_start_failure_rolls_back_and_never_stops_foreign(self):
        self.write_cfg(True)
        fake = FakeSystem(running=False, start_ok=False)
        res = self.apply(fake)
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(r.ACTIVE_CONF))
        self.assertEqual(self.rc(), "")
        self.assertFalse(any(c[-1] == "onestop" for c in fake.calls))

    def test_enable_starts(self):
        self.write_cfg(True)
        fake = FakeSystem(running=False)
        res = self.apply(fake)
        self.assertEqual(res["status"], "ok", res)
        self.assertTrue(fake.running)
        self.assertIn('"YES"', self.rc())


class SummarizeTest(unittest.TestCase):
    def test_keeps_only_emerg_lines(self):
        raw = "angie: the file x syntax is ok\nangie: [emerg] host not found in upstream \"a\" in x:19\nangie: test failed"
        self.assertEqual(r.summarize_angie_error(raw), 'host not found in upstream "a" in x:19'.replace("host", "[emerg] host"))

    def test_repeated_bind_errors_collapse(self):
        line = "angie: [emerg] bind() to 127.0.0.1:3000 failed (48: Address already in use)\n"
        raw = line * 5 + "angie: [emerg] still could not bind()\nrc.d: WARNING: failed to start"
        self.assertEqual(
            r.summarize_angie_error(raw),
            "[emerg] bind() to 127.0.0.1:3000 failed (48: Address already in use); [emerg] still could not bind()")

    def test_fallback_to_raw(self):
        self.assertEqual(r.summarize_angie_error("something odd"), "something odd")
