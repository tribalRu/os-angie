import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import check_forms  # noqa: E402

CORE_APP = "/tmp/core/src/opnsense/mvc/app"


class CheckFormsTest(unittest.TestCase):
    def test_forms_controllers_and_model_agree(self):
        self.assertEqual(check_forms.check(), [])

    @unittest.skipUnless(os.path.isdir(CORE_APP), "opnsense/core checkout not available")
    def test_used_core_classes_exist(self):
        self.assertEqual(check_forms.check(CORE_APP), [])


if __name__ == "__main__":
    unittest.main()
