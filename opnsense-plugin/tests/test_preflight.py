import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import preflight  # noqa: E402

SOCKSTAT = open(os.path.join(HERE, "fixtures", "sockstat_webgui_nginx.txt")).read()


def conflicts(listens, own=()):
    return preflight.find_conflicts(listens, SOCKSTAT, set(own))


class ParseTest(unittest.TestCase):
    def test_parse_keeps_tcp_only_and_splits_port(self):
        rows = preflight.parse_sockstat(SOCKSTAT)
        self.assertTrue(all(r["proto"].startswith("tcp") for r in rows))
        v6 = [r for r in rows if r["local_address"] == "::1"]
        self.assertEqual((v6[0]["local_port"], v6[0]["command"], v6[0]["pid"]), (9000, "python3.13", 4401))
        self.assertNotIn("unbound", [r["command"] for r in rows if r["local_port"] == 53 and r["proto"] == "udp4"])

    def test_parse_ignores_garbage(self):
        self.assertEqual(preflight.parse_sockstat("garbage\n\nUSER COMMAND\nx y z"), [])


class ConflictTest(unittest.TestCase):
    def test_webgui_on_443_reported(self):
        found = conflicts(["0.0.0.0:443"])
        self.assertEqual([(c.listen, c.process, c.pid) for c in found], [("0.0.0.0:443", "lighttpd", 2201)])

    def test_own_process_ignored(self):
        self.assertEqual(conflicts(["0.0.0.0:8443"], own={777, 778}), [])
        self.assertEqual(len(conflicts(["0.0.0.0:8443"], own={777})), 1)

    def test_foreign_process_on_same_port_reported_when_not_own(self):
        found = conflicts(["127.0.0.1:8080"])
        self.assertEqual(sorted(c.pid for c in found), [3100, 3101])

    def test_different_port_no_conflict(self):
        self.assertEqual(conflicts(["0.0.0.0:8081", "9999"]), [])

    def test_specific_vs_wildcard_conflict(self):
        self.assertEqual([c.process for c in conflicts(["127.0.0.1:443"])], ["lighttpd"])
        self.assertEqual(conflicts(["192.168.1.1:7000"]), [])  # different specific address

    def test_ipv6(self):
        self.assertEqual([c.process for c in conflicts(["[::]:443"])], ["lighttpd"])
        self.assertEqual([c.process for c in conflicts(["[::1]:9000"])], ["python3.13"])
        self.assertEqual(conflicts(["[::1]:7000"]), [])  # the 7000 socket is IPv4

    def test_bare_port_means_ipv4_any(self):
        self.assertEqual([c.process for c in conflicts(["22"])], ["sshd"])

    def test_invalid_listen_entry_ignored(self):
        self.assertEqual(conflicts(["not a listen"]), [])


if __name__ == "__main__":
    unittest.main()
