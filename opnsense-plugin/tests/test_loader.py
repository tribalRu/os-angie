import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import loader  # noqa: E402

WEB = "aaaaaaaa-0000-4000-8000-000000000001"
API = "aaaaaaaa-0000-4000-8000-000000000002"


def write(xml):
    handle = tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False)
    handle.write(xml)
    handle.close()
    return handle.name


class LoaderTest(unittest.TestCase):
    def test_two_sites_loaded(self):
        cfg = loader.load_config(os.path.join(HERE, "fixtures", "config_two_sites.xml"))
        self.assertIs(cfg["enabled"], True)
        self.assertEqual(cfg["http"]["worker_connections"], 2048)
        self.assertEqual(cfg["http"]["client_max_body_size"], "10m")
        self.assertIs(cfg["http"]["gzip"], True)
        self.assertIs(cfg["http"]["server_tokens"], False)
        self.assertIn("map $http_upgrade", cfg["http"]["extra"])
        self.assertEqual([s["name"] for s in cfg["sites"]], ["api", "web"])
        web = cfg["sites"][1]
        self.assertEqual(web["uuid"], WEB)
        self.assertEqual(web["hostnames"], ["app.example.com", "www.example.com"])
        self.assertEqual(web["listen"], ["0.0.0.0:80", "[::]:80"])
        self.assertIs(web["default_server"], True)
        self.assertEqual(web["algorithm"], "least_conn")
        self.assertEqual(web["keepalive"], 16)
        self.assertEqual(len(web["backends"]), 2)
        self.assertEqual(web["backends"][0], {
            "host": "10.0.0.5", "port": 3000, "weight": 3, "max_fails": 2,
            "fail_timeout": "15s", "backup": False, "down": False})
        self.assertIs(web["backends"][1]["backup"], True)
        self.assertEqual(web["backends"][1]["weight"], 1)  # default
        route = web["routes"][0]
        self.assertEqual(route["target_site"], API)
        self.assertEqual((route["match"], route["path"], route["action"]), ("prefix", "/api/", "proxy"))
        self.assertIs(route["websocket"], True)
        self.assertIs(route["buffering"], False)
        self.assertEqual(route["host_header"], "backend")
        self.assertEqual(route["read_timeout"], "120s")
        self.assertEqual([h["route"] for h in web["headers"]], ["", "cccccccc-0000-4000-8000-000000000001"])
        self.assertEqual(web["headers"][0]["value"], "$remote_addr")
        api = cfg["sites"][0]
        self.assertIs(api["enabled"], False)
        self.assertEqual(api["backends"][0]["host"], "fd00::7")
        self.assertEqual([m["file"] for m in cfg["modules"]], ["ndk_http_module.so", "ngx_http_lua_module.so"])

    def test_missing_nodes_use_defaults(self):
        path = write("<opnsense><OPNsense><Angie/></OPNsense></opnsense>")
        cfg = loader.load_config(path)
        self.assertIs(cfg["enabled"], False)
        self.assertEqual(cfg["sites"], [])
        self.assertEqual(cfg["modules"], [])
        self.assertEqual(cfg["http"], {
            "worker_processes": "auto", "worker_connections": 1024, "keepalive_timeout": "65",
            "client_max_body_size": "1m", "server_tokens": False, "gzip": False, "extra": ""})

    def test_no_angie_node_at_all(self):
        cfg = loader.load_config(write("<opnsense/>"))
        self.assertIs(cfg["enabled"], False)
        self.assertEqual(cfg["sites"], [])

    def test_orphans_ignored_and_csv_cleaned(self):
        path = write(
            "<opnsense><OPNsense><Angie><sites><site uuid='s1'><name>x</name><hostnames> a , ,b </hostnames>"
            "</site></sites><backends><backend uuid='b1'><site>nope</site><host>h</host><port>1</port></backend>"
            "</backends></Angie></OPNsense></opnsense>")
        cfg = loader.load_config(path)
        self.assertEqual(cfg["sites"][0]["hostnames"], ["a", "b"])
        self.assertEqual(cfg["sites"][0]["backends"], [])
        self.assertEqual(cfg["sites"][0]["listen"], [])
        self.assertEqual(cfg["sites"][0]["algorithm"], "round_robin")


if __name__ == "__main__":
    unittest.main()
