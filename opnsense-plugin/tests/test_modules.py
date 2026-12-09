import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import modules  # noqa: E402
from angie_lib.serialize import UnsafeValue  # noqa: E402

NDK = "ndk_http_module.so"
LUA = "ngx_http_lua_module.so"


def make_dir(*names):
    path = tempfile.mkdtemp()
    for name in names:
        if name.endswith("/"):
            os.mkdir(os.path.join(path, name))
        else:
            open(os.path.join(path, name), "w").close()
    return path


def info(*names):
    return [modules.ModuleInfo(n, True, "", ()) for n in names]


def entry(file, order, enabled=True):
    return {"file": file, "enabled": enabled, "order": order}


class ModulesTest(unittest.TestCase):
    def test_discover_lists_so_files_only(self):
        path = make_dir("b.so", NDK, "readme.txt", "dir.so/")
        self.assertEqual([m.file for m in modules.discover(path)], ["b.so", NDK])

    def test_discover_missing_dir_is_empty(self):
        self.assertEqual(modules.discover("/nonexistent/dir"), [])

    def test_unknown_module_marked_unverified(self):
        found = {m.file: m for m in modules.discover(make_dir("custom.so", LUA))}
        self.assertFalse(found["custom.so"].known)
        self.assertTrue(found[LUA].known)
        self.assertTrue(found[LUA].description)
        self.assertEqual(found[LUA].requires, (NDK,))

    def test_lua_before_ndk_rejected(self):
        avail = modules.discover(make_dir(NDK, LUA))
        with self.assertRaises(UnsafeValue):
            modules.load_directives([entry(LUA, 1), entry(NDK, 2)], avail)

    def test_lua_without_ndk_rejected(self):
        avail = modules.discover(make_dir(NDK, LUA))
        with self.assertRaises(UnsafeValue):
            modules.load_directives([entry(LUA, 1)], avail)

    def test_path_traversal_and_junk_rejected(self):
        for bad in ("../x.so", "a/b.so", "x.so;", "x", "x so.so", ""):
            with self.assertRaises(UnsafeValue, msg=bad):
                modules.load_directives([entry(bad, 1)], info(bad))

    def test_not_installed_rejected(self):
        with self.assertRaises(UnsafeValue):
            modules.load_directives([entry("ghost.so", 1)], info("other.so"))

    def test_directive_text_ordered_and_disabled_skipped(self):
        avail = modules.discover(make_dir(NDK, LUA, "ngx_http_headers_more_filter_module.so"))
        lines = modules.load_directives(
            [entry(LUA, 2), entry(NDK, 1), entry("ngx_http_headers_more_filter_module.so", 3, enabled=False)],
            avail)
        self.assertEqual(lines, [f"load_module modules/{NDK};", f"load_module modules/{LUA};"])

    def test_empty_selection(self):
        self.assertEqual(modules.load_directives([], []), [])


if __name__ == "__main__":
    unittest.main()
