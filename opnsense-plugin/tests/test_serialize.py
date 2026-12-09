"""Shared-vector tests for angie_lib.serialize (run: python3 -m unittest discover -s opnsense-plugin/tests)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import serialize  # noqa: E402


class SerializeVectors(unittest.TestCase):
    def test_vectors(self):
        with open(os.path.join(HERE, "vectors", "serialize.json"), encoding="utf-8") as f:
            vectors = json.load(f)
        self.assertGreater(len(vectors), 40)
        for vec in vectors:
            fn = getattr(serialize, vec["fn"])
            label = f'{vec["fn"]}({vec["args"]!r})'
            if vec.get("error"):
                with self.assertRaises(serialize.UnsafeValue, msg=label):
                    fn(*vec["args"])
            else:
                self.assertEqual(fn(*vec["args"]), vec["out"], label)

    def test_unsafe_value_is_value_error(self):
        self.assertTrue(issubclass(serialize.UnsafeValue, ValueError))

    def test_bad_match_type_rejected(self):
        with self.assertRaises(serialize.UnsafeValue):
            serialize.location_path("/a", "nope")


if __name__ == "__main__":
    unittest.main()
