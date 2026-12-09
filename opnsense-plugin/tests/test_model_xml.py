"""Angie.xml must match what angie_lib.loader reads and angie_lib.render accepts."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import loader  # noqa: E402

MODEL = os.path.join(HERE, "..", "src", "opnsense", "mvc", "app", "models", "OPNsense", "Angie", "Angie.xml")
ROOT = ET.parse(MODEL).getroot()
ITEMS = ROOT.find("items")

FIELDS = {
    "general": {"enabled"},
    "http": {"worker_processes", "worker_connections", "keepalive_timeout", "client_max_body_size",
             "server_tokens", "gzip", "extra"},
    "sites/site": {"enabled", "name", "description", "hostnames", "listen", "default_server", "algorithm",
                   "keepalive", "extra"},
    "backends/backend": {"site", "host", "port", "weight", "max_fails", "fail_timeout", "backup", "down"},
    "routes/route": {"site", "enabled", "match", "path", "action", "target", "target_site", "websocket",
                     "host_header", "custom_host", "read_timeout", "send_timeout", "buffering",
                     "client_max_body_size", "extra"},
    "headers/header": {"site", "route", "direction", "name", "value"},
    "modules/module": {"file", "enabled", "order"},
}
RELATIONS = {"backends/backend": {"site": "sites.site"}, "routes/route": {"site": "sites.site", "target_site": "sites.site"},
             "headers/header": {"site": "sites.site", "route": "routes.route"}}
OPTIONS = {
    "sites/site": {"algorithm": {"round_robin", "least_conn", "ip_hash"}},
    "routes/route": {"match": {"prefix", "exact", "regex", "regex_nocase"},
                     "action": {"proxy", "redirect", "return", "static"},
                     "host_header": {"client", "backend", "custom"}},
    "headers/header": {"direction": {"request", "response"}},
}


def node(path):
    n = ITEMS
    for part in path.split("/"):
        n = n.find(part)
        assert n is not None, path
    return n


def default(path, field):
    d = node(path).find(field).find("Default")
    return None if d is None else (d.text or "")


class ModelStructure(unittest.TestCase):
    def test_version_and_mount(self):
        self.assertEqual(ROOT.find("version").text, "1.1.0")
        self.assertEqual(ROOT.find("mount").text, "//OPNsense/Angie")

    def test_fields_present(self):
        for path, names in FIELDS.items():
            have = {c.tag for c in node(path)}
            self.assertTrue(names <= have, f"{path}: missing {sorted(names - have)}")

    def test_array_fields_and_relations(self):
        for path in FIELDS:
            if "/" in path:
                self.assertEqual(node(path).get("type"), "ArrayField", path)
        for path, rels in RELATIONS.items():
            for field, target in rels.items():
                el = node(path).find(field)
                self.assertEqual(el.get("type"), "ModelRelationField", f"{path}.{field}")
                items = [i.text for i in el.iter("items")]
                self.assertEqual(items, [target], f"{path}.{field}")

    def test_option_values_match_renderer(self):
        for path, fields in OPTIONS.items():
            for field, expected in fields.items():
                values = {o.tag for o in node(path).find(field).find("OptionValues")}
                self.assertEqual(values, expected, f"{path}.{field}")

    def test_site_name_is_unique(self):
        checks = [t.text for t in node("sites/site").find("name").iter("type")]
        self.assertIn("UniqueConstraint", checks)


class DefaultsMatchLoader(unittest.TestCase):
    """Fields missing from config.xml must load to the same values the model defaults to."""

    def setUp(self):
        xml = ("<opnsense><OPNsense><Angie><sites><site uuid='s1'/></sites>"
               "<backends><backend><site>s1</site></backend></backends>"
               "<routes><route uuid='r1'><site>s1</site></route></routes></Angie></OPNsense></opnsense>")
        handle = tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False)
        handle.write(xml)
        handle.close()
        self.cfg = loader.load_config(handle.name)
        self.site = self.cfg["sites"][0]

    def assert_default(self, path, field, actual):
        model = default(path, field)
        if isinstance(actual, bool):
            model = model == "1"
        elif isinstance(actual, int):
            model = int(model)
        self.assertEqual(actual, model, f"{path}.{field}")

    def test_http(self):
        for field in ("worker_processes", "worker_connections", "keepalive_timeout", "client_max_body_size",
                      "server_tokens", "gzip"):
            self.assert_default("http", field, self.cfg["http"][field])

    def test_site(self):
        for field in ("enabled", "default_server", "algorithm", "keepalive"):
            self.assert_default("sites/site", field, self.site[field])

    def test_backend(self):
        backend = self.site["backends"][0]
        for field in ("weight", "max_fails", "fail_timeout", "backup", "down"):
            self.assert_default("backends/backend", field, backend[field])

    def test_route(self):
        route = self.site["routes"][0]
        for field in ("enabled", "match", "path", "action", "websocket", "host_header", "read_timeout",
                      "send_timeout", "buffering"):
            self.assert_default("routes/route", field, route[field])


if __name__ == "__main__":
    unittest.main()
