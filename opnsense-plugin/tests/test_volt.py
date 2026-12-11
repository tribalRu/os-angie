"""Every page: only existing API actions, forms from its controller, matching dialogs, safe output."""
import os
import re
import unittest

HERE = os.path.dirname(__file__)
APP = os.path.join(HERE, "..", "src", "opnsense", "mvc", "app")
CTRL = os.path.join(APP, "controllers", "OPNsense", "Angie")
VIEWS = os.path.join(APP, "views", "OPNsense", "Angie")

PAGES = {  # view -> UI controller
    "index.volt": "IndexController.php",
    "sites.volt": "SitesController.php",
    "sites_edit.volt": "SitesController.php",
    "modules.volt": "ModulesController.php",
    "settings.volt": "SettingsController.php",
}
SIX = {"search", "get", "set", "add", "del", "toggle"}


def read(path):
    return open(path, encoding="utf-8").read()


def actions_of(controller):
    path = os.path.join(CTRL, "Api", f"{controller.capitalize()}Controller.php")
    if not os.path.exists(path):
        return None
    text = read(path)
    found = set(re.findall(r"function (\w+)Action\b", text))
    if "extends GridControllerBase" in text:
        found |= set(re.findall(r"function (\w+)Action\b", read(os.path.join(CTRL, "Api", "GridControllerBase.php"))))
    elif "extends ApiMutableModelControllerBase" in text:
        found |= {"get", "set"}
    return found


def pages():
    return {name: read(os.path.join(VIEWS, name)) for name in list(PAGES) + ["applybar.volt"]}


class VoltPages(unittest.TestCase):
    def setUp(self):
        self.pages = pages()

    def test_api_urls_exist(self):
        total = set()
        for name, volt in self.pages.items():
            for controller, action in re.findall(r"/api/angie/([a-z_]+)/([A-Za-z_]+)", volt):
                total.add((controller, action))
                known = actions_of(controller)
                self.assertIsNotNone(known, f"{name}: no controller for /api/angie/{controller}/")
                self.assertIn(action, known, f"{name}: /api/angie/{controller}/{action} has no action method")
        self.assertGreaterEqual(len(total), 9)

    def test_grids_have_all_six_actions_and_cover_every_entity(self):
        bases = set()
        for name, volt in self.pages.items():
            for controller in re.findall(r"makeGrid\('#[\w-]+', '/api/angie/([a-z_]+)/'", volt):
                bases.add(controller)
                self.assertTrue(SIX <= actions_of(controller), f"{name}: {controller}")
        self.assertEqual(bases, {"site", "backend", "route", "header", "module"})

    def test_forms_come_from_the_pages_controller(self):
        for name, controller in PAGES.items():
            provided = set(re.findall(r"\$this->view->(\w+)\s*=", read(os.path.join(CTRL, controller))))
            used = set(re.findall(r"'fields'\s*:\s*(\w+)", self.pages[name]))
            self.assertEqual(used - provided, set(), f"{name}: forms not provided by {controller}")

    def test_dialogs_match_grids_per_page(self):
        for name, volt in self.pages.items():
            dialogs = set(re.findall(r"'id'\s*:\s*'(Dialog\w+)'", volt))
            edit = set(re.findall(r'data-editDialog="(Dialog\w+)"', volt))
            self.assertEqual(dialogs, edit, name)

    def test_partials_exist_and_every_page_has_the_apply_strip(self):
        for name, volt in self.pages.items():
            for partial in re.findall(r"partial\(\s*[\"']OPNsense/Angie/(\w+)[\"']", volt):
                self.assertTrue(os.path.exists(os.path.join(VIEWS, f"{partial}.volt")), f"{name}: {partial}")
            if name != "applybar.volt":
                self.assertIn("partial('OPNsense/Angie/applybar')", volt.replace('"', "'"), name)

    def test_no_raw_html_injection_of_server_text(self):
        for name, volt in self.pages.items():
            self.assertNotIn(".html(", volt, name)

    def test_site_page_is_scoped_and_guarded(self):
        volt = self.pages["sites_edit.volt"]
        for tab in ("tab-general", "tab-backends", "tab-routes", "tab-headers", "tab-advanced"):
            self.assertIn(tab, volt)
        self.assertIn("siteUuid", volt)
        controller = read(os.path.join(CTRL, "SitesController.php"))
        self.assertIn("function editAction", controller)
        self.assertRegex(controller, r"preg_match\('/\^\[0-9a-f-\]\{36\}\$/i'")


if __name__ == "__main__":
    unittest.main()
