"""Apply / preview / diff / validate / conflicts with the system replaced by a fake."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
import reconfigure as r  # noqa: E402

SITE = "aaaaaaaa-0000-4000-8000-000000000001"
SOCKSTAT_80 = "USER COMMAND PID FD PROTO LOCAL FOREIGN\nroot lighttpd 2201 4 tcp4 *:80 *:*\n"


class FakeSystem:
    """Replaces run_cmd/is_running so the handlers can be tested without FreeBSD."""

    def __init__(self, running=False, test_ok=True, start_ok=True, stop_ok=True, sockstat=""):
        self.running, self.test_ok, self.start_ok, self.stop_ok = running, test_ok, start_ok, stop_ok
        self.sockstat = sockstat
        self.calls = []

    def run_cmd(self, cmd):
        self.calls.append(cmd)
        ok, out = True, ""
        if cmd[0] == r.ANGIE_BIN and "-t" in cmd:
            ok = self.test_ok
        elif cmd[0] == r.SOCKSTAT:
            out = self.sockstat
        elif cmd[0] == r.PGREP:
            ok = False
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
        return subprocess.CompletedProcess(cmd, 0 if ok else 1, out, err)

    def is_running(self):
        return self.running


class HandlerCase(unittest.TestCase):
    NAMES = ("CONFIG_XML", "RC_CONF_D", "ACTIVE_CONF", "CANDIDATE_CONF", "BACKUP_CONF", "APPLIED_META",
             "PREVIEW_CONF", "APPLY_LOG", "PIDFILE", "MODULES_DIR", "run_cmd", "is_running")

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        t = lambda n: os.path.join(self.tmp, n)  # noqa: E731
        self.saved = {k: getattr(r, k) for k in self.NAMES}
        r.CONFIG_XML, r.RC_CONF_D = t("config.xml"), t("rc.conf.d/os_angie")
        r.ACTIVE_CONF, r.CANDIDATE_CONF = t("angie/os-angie.conf"), t("angie/os-angie.conf.candidate")
        r.BACKUP_CONF, r.APPLIED_META = t("angie/os-angie.conf.bak"), t("angie/os-angie.applied.json")
        r.PREVIEW_CONF, r.APPLY_LOG = t("angie/os-angie.conf.preview"), t("apply.log")
        r.PIDFILE, r.MODULES_DIR = t("os-angie.pid"), t("modules")
        os.makedirs(t("angie"))
        os.makedirs(t("rc.conf.d"))

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(r, k, v)

    def write_cfg(self, enabled, backend="127.0.0.1", port=3000, listen="127.0.0.1:8080", extra=""):
        open(r.CONFIG_XML, "w").write(
            "<opnsense><OPNsense><Angie>"
            f"<general><enabled>{1 if enabled else 0}</enabled></general>"
            f'<sites><site uuid="{SITE}"><enabled>1</enabled><name>web</name><hostnames>app.test</hostnames>'
            f"<listen>{listen}</listen><extra>{extra}</extra></site></sites>"
            f'<backends><backend uuid="bbbbbbbb-0000-4000-8000-000000000001"><site>{SITE}</site>'
            f"<host>{backend}</host><port>{port}</port></backend></backends>"
            "</Angie></OPNsense></opnsense>")

    def call(self, handler, fake):
        r.run_cmd, r.is_running = fake.run_cmd, fake.is_running
        buf = io.StringIO()
        with redirect_stdout(buf):
            handler()
        return json.loads(buf.getvalue())

    def rc(self):
        return open(r.RC_CONF_D).read() if os.path.exists(r.RC_CONF_D) else ""


class ApplyTest(HandlerCase):
    def test_disable_stops_even_if_backend_is_broken(self):
        # regression: disabling used to fail when the candidate check failed
        open(r.RC_CONF_D, "w").write('os_angie_enable="YES"\n')
        self.write_cfg(False, backend="nonexistent.invalid")
        fake = FakeSystem(running=True, test_ok=False)
        res = self.call(r.handle_reconfigure, fake)
        self.assertEqual(res["status"], "ok", res)
        self.assertFalse(fake.running)
        self.assertIn('"NO"', self.rc())
        self.assertFalse(any(c[0] == r.ANGIE_BIN for c in fake.calls))
        self.assertTrue(os.path.exists(r.APPLIED_META))

    def test_disable_reports_failed_stop_and_keeps_rc(self):
        open(r.RC_CONF_D, "w").write('os_angie_enable="YES"\n')
        self.write_cfg(False)
        res = self.call(r.handle_reconfigure, FakeSystem(running=True, stop_ok=False))
        self.assertEqual(res["status"], "error")
        self.assertIn('"YES"', self.rc())

    def test_candidate_failure_keeps_everything(self):
        self.write_cfg(True, backend="nonexistent.invalid")
        open(r.ACTIVE_CONF, "w").write("OLD")
        fake = FakeSystem(running=True, test_ok=False)
        res = self.call(r.handle_reconfigure, fake)
        self.assertEqual(res["status"], "error")
        self.assertIn("[emerg] boom", res["message"])
        self.assertNotIn("syntax is ok", res["message"])
        self.assertEqual(open(r.ACTIVE_CONF).read(), "OLD")
        self.assertTrue(fake.running)
        self.assertFalse(os.path.exists(r.CANDIDATE_CONF))

    def test_start_failure_rolls_back_and_never_stops_foreign(self):
        self.write_cfg(True)
        fake = FakeSystem(running=False, start_ok=False)
        res = self.call(r.handle_reconfigure, fake)
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(r.ACTIVE_CONF))
        self.assertEqual(self.rc(), "")
        self.assertFalse(any(c[-1] == "onestop" for c in fake.calls))

    def test_enable_starts_and_stores_hash(self):
        self.write_cfg(True)
        fake = FakeSystem(running=False)
        res = self.call(r.handle_reconfigure, fake)
        self.assertEqual(res["status"], "ok", res)
        self.assertTrue(fake.running)
        self.assertIn('"YES"', self.rc())
        applied = json.load(open(r.APPLIED_META))
        self.assertTrue(applied["enabled"])
        self.assertEqual(len(applied["config_sha256"]), 64)
        self.assertNotIn("extra", json.dumps(applied))

    def test_render_error_blocks_apply_but_not_disable(self):
        self.write_cfg(True, extra="} server { listen 1;")
        res = self.call(r.handle_reconfigure, FakeSystem(running=True))
        self.assertEqual(res["status"], "error")
        self.assertIn("rejected", res["message"])
        self.write_cfg(False, extra="} server { listen 1;")
        open(r.RC_CONF_D, "w").write('os_angie_enable="YES"\n')
        fake = FakeSystem(running=True)
        res = self.call(r.handle_reconfigure, fake)
        self.assertEqual(res["status"], "ok", res)
        self.assertFalse(fake.running)


class PreviewTest(HandlerCase):
    def test_preview_returns_config(self):
        self.write_cfg(True)
        res = self.call(r.handle_preview, FakeSystem())
        self.assertEqual(res["status"], "ok")
        self.assertIn("server_name app.test;", res["config"])
        self.assertIn("listen 127.0.0.1:8080;", res["config"])

    def test_preview_reports_render_error(self):
        self.write_cfg(True, extra="load_module x.so;")
        res = self.call(r.handle_preview, FakeSystem())
        self.assertEqual(res["status"], "error")
        self.assertIn("rejected", res["message"])

    def test_diff_empty_when_active_equals_rendered_then_shows_change(self):
        self.write_cfg(True)
        self.assertEqual(self.call(r.handle_reconfigure, FakeSystem())["status"], "ok")
        same = self.call(r.handle_diff, FakeSystem())
        self.assertEqual((same["status"], same["diff"], same["changed"]), ("ok", "", False))
        self.write_cfg(True, port=3001)
        changed = self.call(r.handle_diff, FakeSystem())
        self.assertTrue(changed["changed"])
        self.assertIn("-        server 127.0.0.1:3000;", changed["diff"])
        self.assertIn("+        server 127.0.0.1:3001;", changed["diff"])

    def test_diff_without_active_config_shows_everything_added(self):
        self.write_cfg(True)
        res = self.call(r.handle_diff, FakeSystem())
        self.assertTrue(res["changed"])
        self.assertTrue(res["diff"].startswith("--- active"))

    def test_validate_does_not_touch_active_or_rc(self):
        self.write_cfg(True)
        fake = FakeSystem(running=True)
        res = self.call(r.handle_validate, fake)
        self.assertEqual((res["status"], res["ok"]), ("ok", True))
        self.assertFalse(any(c[-1] in ("start", "reload", "onestart", "onestop") for c in fake.calls))
        self.assertFalse(os.path.exists(r.ACTIVE_CONF))
        self.assertEqual(self.rc(), "")
        self.assertFalse(os.path.exists(r.PREVIEW_CONF))
        self.assertTrue(fake.running)

    def test_validate_reports_angie_failure(self):
        self.write_cfg(True, backend="nonexistent.invalid")
        res = self.call(r.handle_validate, FakeSystem(test_ok=False))
        self.assertEqual((res["status"], res["ok"]), ("ok", False))
        self.assertIn("[emerg] boom", res["summary"])
        self.assertFalse(os.path.exists(r.PREVIEW_CONF))

    def test_conflicts_reports_foreign_listener(self):
        self.write_cfg(True, listen="0.0.0.0:80")
        res = self.call(r.handle_conflicts, FakeSystem(sockstat=SOCKSTAT_80))
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["conflicts"], [{"listen": "0.0.0.0:80", "process": "lighttpd", "pid": 2201}])

    def test_conflicts_none_for_free_port(self):
        self.write_cfg(True, listen="0.0.0.0:8081")
        self.assertEqual(self.call(r.handle_conflicts, FakeSystem(sockstat=SOCKSTAT_80))["conflicts"], [])

    def test_modules_action_lists_installed(self):
        os.makedirs(r.MODULES_DIR)
        open(os.path.join(r.MODULES_DIR, "ndk_http_module.so"), "w").close()
        res = self.call(r.handle_modules, FakeSystem())
        self.assertEqual([m["file"] for m in res["modules"]], ["ndk_http_module.so"])
        self.assertTrue(res["modules"][0]["known"])


class UnappliedTest(HandlerCase):
    def test_unapplied_changes_by_hash(self):
        self.write_cfg(True)
        saved = r.load_saved()
        self.assertTrue(r.unapplied_changes(saved, None))  # enabled but never applied
        self.assertEqual(self.call(r.handle_reconfigure, FakeSystem())["status"], "ok")
        self.assertFalse(r.unapplied_changes(r.load_saved(), r.read_applied_meta()))
        self.write_cfg(True, port=3001)
        self.assertTrue(r.unapplied_changes(r.load_saved(), r.read_applied_meta()))

    def test_disabled_and_never_applied_is_not_a_change(self):
        self.write_cfg(False)
        self.assertFalse(r.unapplied_changes(r.load_saved(), None))

    def test_broken_saved_config_counts_as_change(self):
        self.write_cfg(True)
        self.call(r.handle_reconfigure, FakeSystem())
        self.write_cfg(True, extra="} server {")
        self.assertTrue(r.unapplied_changes(r.load_saved(), r.read_applied_meta()))


class SummarizeTest(unittest.TestCase):
    def test_keeps_only_emerg_lines(self):
        raw = "angie: the file x syntax is ok\nangie: [emerg] host not found in upstream \"a\" in x:19\nangie: test failed"
        self.assertEqual(r.summarize_angie_error(raw), '[emerg] host not found in upstream "a" in x:19')

    def test_repeated_bind_errors_collapse(self):
        line = "angie: [emerg] bind() to 127.0.0.1:3000 failed (48: Address already in use)\n"
        raw = line * 5 + "angie: [emerg] still could not bind()\nrc.d: WARNING: failed to start"
        self.assertEqual(
            r.summarize_angie_error(raw),
            "[emerg] bind() to 127.0.0.1:3000 failed (48: Address already in use); [emerg] still could not bind()")

    def test_fallback_to_raw(self):
        self.assertEqual(r.summarize_angie_error("something odd"), "something odd")


if __name__ == "__main__":
    unittest.main()
