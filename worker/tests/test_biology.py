import unittest
from worker.biology import leaves, net_direction, tree_layout
from worker.engine import validate_visual
from worker.prompting import filtered_schema, menu

VERTEBRATES = ["lamprey", ["shark", ["frog", ["mouse", ["lizard", "bird"]]]]]


def tree(clade, traits=()):
    return {"primitive": "tree", "params": {"tree": clade, "traits": list(traits)}}


def trait(label, clade):
    return {"label": label, "clade": clade}


class TreeTests(unittest.TestCase):
    def test_layout(self):
        nodes, edges = tree_layout(VERTEBRATES)
        names = leaves(VERTEBRATES)
        leaf_paths = [path for path in nodes if path not in {parent for parent, _ in edges}]
        by_y = sorted(leaf_paths, key=lambda path: -nodes[path][1])
        self.assertEqual(len(by_y), len(names))
        self.assertTrue(all(nodes[path][0] == nodes[by_y[0]][0] for path in by_y))
        self.assertEqual(nodes[()][0], 0)
        self.assertEqual(len(edges), 2 * (len(names) - 1))

    def test_traits(self):
        validate_visual(tree(VERTEBRATES, [trait("amniotic egg", ["mouse", "lizard", "bird"])]))
        with self.assertRaisesRegex(ValueError, "trait 'feathers' names bird and frog, which aren't one clade"):
            validate_visual(tree(VERTEBRATES, [trait("feathers", ["bird", "frog"])]))
        with self.assertRaisesRegex(ValueError, "trait 'cells' marks the whole tree"):
            validate_visual(tree(VERTEBRATES, [trait("cells", leaves(VERTEBRATES))]))
        with self.assertRaisesRegex(ValueError, "names cat, which isn't a leaf"):
            validate_visual(tree(VERTEBRATES, [trait("fur", ["cat"])]))

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "leaf 'bird' appears twice"):
            validate_visual(tree(["bird", ["frog", "bird"]]))
        nine = ["a", ["b", ["c", ["d", ["e", ["f", ["g", ["h", "i"]]]]]]]]
        with self.assertRaisesRegex(ValueError, "2–8 leaves fit, got 9"):
            validate_visual(tree(nine))

    def test_filtered_schema_keeps_clade(self):
        schema = filtered_schema(menu("biology"))
        self.assertIn("clade", schema["definitions"])
        from jsonschema import Draft7Validator
        Draft7Validator({"$ref": "#/definitions/visual", "definitions": schema["definitions"]}).validate(tree(VERTEBRATES))


def membrane(mode, outside, inside, direction=None):
    params = {"mode": mode, "particle": "glucose", "outside": outside, "inside": inside}
    if direction:
        params["direction"] = direction
    return {"primitive": "membrane_transport", "params": params}


class MembraneTests(unittest.TestCase):
    def test_directions(self):
        self.assertEqual(net_direction("diffusion", 8, 2), "in")
        self.assertEqual(net_direction("facilitated", 2, 8), "out")
        self.assertEqual(net_direction("osmosis", 8, 2), "out")
        self.assertEqual(net_direction("osmosis", 2, 8), "in")
        self.assertIsNone(net_direction("diffusion", 4, 4))
        self.assertEqual(net_direction("active", 8, 2, "out"), "out")

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, r"diffusion runs down the gradient \(outside 8, inside 2\), so the net "
                                                "movement is in, not out"):
            validate_visual(membrane("diffusion", 8, 2, "out"))
        with self.assertRaisesRegex(ValueError, "active transport needs direction"):
            validate_visual(membrane("active", 8, 2))
        with self.assertRaisesRegex(ValueError, "with more outside, pumping in runs down it"):
            validate_visual(membrane("active", 8, 2, "in"))
        with self.assertRaisesRegex(ValueError, "osmosis moves water toward more solute"):
            validate_visual(membrane("osmosis", 8, 2, "in"))
        validate_visual(membrane("active", 8, 2, "out"))
        validate_visual(membrane("osmosis", 8, 2, "out"))


if __name__ == "__main__":
    unittest.main()
