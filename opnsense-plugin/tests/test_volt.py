"""index.volt must only call API actions that exist and only use forms the IndexController provides."""
import os
import re
import unittest

HERE = os.path.dirname(__file__)
APP = os.path.join(HERE, "..", "src", "opnsense", "mvc", "app")
CTRL = os.path.join(APP, "controllers", "OPNsense", "Angie")
VOLT = os.path.join(APP, "views", "OPNsense", "Angie", "index.volt")


def actions_of(controller):
    path = os.path.join(CTRL, "Api", f"{controller.capitalize()}Controller.php")
    if not os.path.exists(path):
        return None
    text = open(path, encoding="utf-8").read()
    found = set(re.findall(r"function (\w+)Action\b", text))
    if "extends GridControllerBase" in text:
        base = open(os.path.join(CTRL, "Api", "GridControllerBase.php"), encoding="utf-8").read()
        found |= set(re.findall(r"function (\w+)Action\b", base))
    elif "extends ApiMutableModelControllerBase" in text:
        found |= {"get", "set"}
    return found


class VoltTest(unittest.TestCase):
    def setUp(self):
        self.volt = open(VOLT, encoding="utf-8").read()

    def test_api_urls_exist(self):
        urls = set(re.findall(r"/api/angie/([a-z_]+)/([A-Za-z_]+)", self.volt))
        self.assertGreaterEqual(len(urls), 9)
        for controller, action in sorted(urls):
            known = actions_of(controller)
            self.assertIsNotNone(known, f"no controller for /api/angie/{controller}/")
            self.assertIn(action, known, f"/api/angie/{controller}/{action} has no action method")

    def test_every_grid_base_has_all_six_actions(self):
        bases = set(re.findall(r"makeGrid\('#[\w-]+', '/api/angie/([a-z_]+)/'", self.volt))
        self.assertEqual(bases, {"site", "backend", "route", "header", "module"})
        for controller in sorted(bases):
            known = actions_of(controller)
            self.assertTrue({"search", "get", "set", "add", "del", "toggle"} <= known, controller)

    def test_forms_come_from_index_controller(self):
        index = open(os.path.join(CTRL, "IndexController.php"), encoding="utf-8").read()
        provided = set(re.findall(r"\$this->view->(\w+)\s*=", index))
        used = set(re.findall(r"'fields'\s*:\s*(\w+)", self.volt))
        self.assertGreaterEqual(len(used), 6)
        self.assertEqual(used - provided, set(), "forms used by the page but not provided")

    def test_dialogs_match_grids(self):
        dialogs = set(re.findall(r"'id'\s*:\s*'(Dialog\w+)'", self.volt))
        edit = set(re.findall(r'data-editDialog="(Dialog\w+)"', self.volt))
        self.assertEqual(dialogs, edit)
        self.assertEqual(len(edit), 5)

    def test_no_raw_html_injection_of_server_text(self):
        # server supplied strings must go through .text(), never .html()
        self.assertNotIn(".html(", self.volt)


if __name__ == "__main__":
    unittest.main()
