import os
import re
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(__file__)
APP = os.path.join(HERE, "..", "src", "opnsense", "mvc", "app")
MENU = os.path.join(APP, "models", "OPNsense", "Angie", "Menu", "Menu.xml")
CTRL = os.path.join(APP, "controllers", "OPNsense", "Angie")


def items():
    angie = ET.parse(MENU).getroot().find("Services/Angie")
    return angie, [(el.tag, el.get("url"), el.get("visibility")) for el in angie.iter() if el.get("url")]


class MenuTest(unittest.TestCase):
    def test_visible_entries_are_the_independent_areas(self):
        angie, entries = items()
        visible = [tag for tag, _, vis in entries if vis != "hidden"]
        self.assertEqual(visible, ["Overview", "Sites", "Modules", "Settings"])

    def test_edit_page_is_hidden_under_sites(self):
        angie, _ = items()
        edit = angie.find("Sites/Edit")
        self.assertIsNotNone(edit)
        self.assertEqual(edit.get("visibility"), "hidden")
        self.assertEqual(edit.get("url"), "/ui/angie/sites/edit/*")

    def test_every_url_has_a_controller_action(self):
        _, entries = items()
        for _, url, _ in entries:
            parts = [p for p in url.replace("/ui/angie", "").split("/") if p and p != "*"]
            controller = (parts[0] if parts else "index").capitalize() + "Controller.php"
            action = parts[1] if len(parts) > 1 else "index"
            path = os.path.join(CTRL, controller)
            self.assertTrue(os.path.exists(path), url)
            self.assertRegex(open(path, encoding="utf-8").read(), rf"function {action}Action\b", url)


if __name__ == "__main__":
    unittest.main()
