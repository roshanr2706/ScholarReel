import importlib.util
import json
import unittest
from worker.engine import SHARED, validate_visual
from worker.prompting import EXAMPLES, SUBJECTS, menu

SCHEMA = json.loads((SHARED / "scene-spec.schema.json").read_text(encoding="utf-8"))
HAS_RDKIT = importlib.util.find_spec("rdkit") is not None
NEEDS_RDKIT = {"molecule"}
NAMES = {v["properties"]["primitive"]["const"] for v in SCHEMA["definitions"]["visual"]["oneOf"]}


class ExampleTests(unittest.TestCase):
    def test_every_schema_primitive_has_one_example(self):
        self.assertEqual(NAMES, set(EXAMPLES))

    def test_every_example_is_valid(self):
        for name, example in EXAMPLES.items():
            with self.subTest(name):
                self.assertEqual(example["visual"]["primitive"], name)
                self.assertTrue(example["hint"])
                if name in NEEDS_RDKIT and not HAS_RDKIT:
                    continue  # the worker image installs RDKit; a bare dev Python may not have it
                validate_visual(example["visual"])

    def test_menus_only_name_real_primitives(self):
        for family in SUBJECTS["families"]:
            with self.subTest(family):
                self.assertLessEqual(set(menu(family)), NAMES)
                self.assertIn("title_card", menu(family))


if __name__ == "__main__":
    unittest.main()
