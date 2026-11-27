import importlib.util
import unittest
from worker.prompting import EXAMPLES

HAS_MANIM = importlib.util.find_spec("manim") is not None


@unittest.skipUnless(HAS_MANIM, "manim not installed")
class RenderStemTests(unittest.TestCase):
    def test_every_example_draws_without_tex(self):
        from manim import VGroup, SingleStringMathTex
        from worker.render_spec import primitive
        for name, example in EXAMPLES.items():
            with self.subTest(name):
                body = primitive(example["visual"])
                self.assertIsInstance(body, VGroup)
                self.assertGreater(body.width, 0)
                self.assertFalse(any(isinstance(m, SingleStringMathTex) for m in body.get_family()))

    def test_every_primitive_draws_in_every_look(self):
        from worker.looks import LOOKS, use_look
        from worker.render_spec import primitive
        try:
            for name in LOOKS:
                use_look(name)
                for example, item in EXAMPLES.items():
                    with self.subTest(look=name, example=example):
                        self.assertGreater(primitive(item["visual"]).width, 0)
        finally:
            use_look(None)

    def test_formula_has_subscript_below_baseline(self):
        from worker.render_stem import formula
        group = formula("H2O")
        self.assertEqual(len(group), 3)
        self.assertLess(group[1].get_bottom()[1], group[0].get_bottom()[1])
        self.assertLess(group[1].height, group[0].height)

    def test_charge_is_superscript(self):
        from worker.render_stem import formula
        group = formula("SO4^2-")  # glyphs: S O 4 2 -
        self.assertEqual(len(group), 5)
        self.assertGreater(group[3].get_top()[1], group[0].get_top()[1])
        self.assertLess(group[2].get_bottom()[1], group[0].get_bottom()[1])

    def test_unit_text_superscript(self):
        from worker.render_stem import unit_text
        group = unit_text("m/s^2")  # glyphs: m / s 2
        self.assertEqual(len(group), 4)
        self.assertGreater(group[3].get_top()[1], group[2].get_top()[1])

    def test_compare_dividers_sit_between_columns(self):
        from worker.render_spec import primitive
        table, _, dividers = primitive(EXAMPLES["compare"]["visual"])
        left, right = table[0][0].get_x(), table[0][1].get_x()
        self.assertLess(left, dividers[0].get_x())
        self.assertLess(dividers[0].get_x(), right)

    def test_punnett_variants_draw(self):
        from worker.render_spec import primitive
        for params in ({"parent1": "AaBb", "parent2": "AaBb"}, {"parent1": "XAXa", "parent2": "XaY", "xLinked": True},
                       {"parent1": "Aa", "parent2": "Aa", "dominance": "incomplete", "traits": {"dominant": "red", "recessive": "white", "blend": "pink"}}):
            with self.subTest(params):
                self.assertGreater(primitive({"primitive": "punnett", "params": params}).width, 0)

    def test_free_body_and_flow_variants_draw(self):
        from worker.render_spec import primitive
        flat = {"object": "box", "forces": [{"name": "gravity", "magnitude": 10, "angleDeg": 270},
                                             {"name": "normal", "magnitude": 10, "angleDeg": 90}], "showNet": True}
        self.assertGreater(primitive({"primitive": "free_body", "params": flat}).width, 0)
        nodes = [{"id": f"n{i}", "label": f"Step {i}", "tier": i % 3} for i in range(6)]
        for layout, edges in (("chain", [(i, i + 1) for i in range(5)]), ("branch", [(0, i) for i in range(1, 6)]),
                              ("tiers", [(0, 1), (1, 2)])):
            params = {"layout": layout, "nodes": nodes, "edges": [{"from": f"n{a}", "to": f"n{b}"} for a, b in edges]}
            with self.subTest(layout):
                self.assertGreater(primitive({"primitive": "flow", "params": params}).width, 0)

    def test_markup_is_escaped(self):
        from worker.render_stem import rich
        self.assertEqual(len(rich([("a<b&c", "base")])), 5)


if __name__ == "__main__":
    unittest.main()
