"""Where carried and stacked visuals sit on screen (Task 3 of the carry-over plan)."""
import importlib.util
import unittest

HAS_MANIM = importlib.util.find_spec("manim") is not None

E = {"primitive": "equation", "params": {"formula": "newton_second", "given": [
    {"symbol": "m", "value": 5, "unit": "kg"}, {"symbol": "a", "value": 3.2, "unit": "m/s^2"}]}}
P1 = {"primitive": "plot", "params": {"x": {"label": "Time", "unit": "s", "min": 0, "max": 4},
                                      "y": {"label": "Speed", "unit": "m/s", "min": 0, "max": 16},
                                      "curves": [{"family": "linear", "coef": {"m": 3.2, "b": 0}, "label": "speed"}]}}
C = {"primitive": "compare", "params": {"columns": [{"heading": "Mitosis"}, {"heading": "Meiosis"}],
                                        "rows": [{"cells": ["2 cells", "4 cells"]}]}}


def rows(count):
    return {"primitive": "compare", "params": {"columns": [{"heading": "Left"}, {"heading": "Right"}],
                                               "rows": [{"cells": [f"row {i} left side", f"row {i} right side"]}
                                                        for i in range(count)]}}


def spec_of(*beats):
    out = []
    for visual, carry in beats:
        beat = {"segment": "concept", "narration": "A short sentence about this.", "visual": visual}
        if carry:
            beat["carry"] = carry
        out.append(beat)
    return {"series": "Place", "episode": 1, "total": 1, "title": "Check", "hookStyle": "puzzle", "topics": ["x"],
            "look": "night", "beats": out}


def free_body(*forces):
    """forces: "name" or "name magnitude"; angles are spread so labels never collide."""
    angles = {"gravity": 270, "normal": 90, "friction": 180, "applied": 0}
    out = []
    for force in forces:
        name, _, magnitude = force.partition(" ")
        out.append({"name": name, "magnitude": float(magnitude or 10), "angleDeg": angles[name]})
    return {"primitive": "free_body", "params": {"object": "box", "forces": out}}


def fb_chain(first, second):
    return spec_of((free_body(*first), None), (free_body(*second), "continue"))


def part(body, name):
    return next(m for label, m, _ in body.parts if getattr(m, "key", label) == name)


def arrow_len(body, name):
    return part(body, name)[0].get_length()


def texts_of(body):
    from manim import Text
    return sorted(str(getattr(m, "original_text", "")) for m in body.get_family() if isinstance(m, Text))


@unittest.skipUnless(HAS_MANIM, "manim not installed")
class PlaceScreenTests(unittest.TestCase):
    def tearDown(self):
        from worker.looks import use_look
        use_look(None)

    def test_continue_keeps_carried_parts_in_place(self):
        import numpy as np
        from worker.render_spec import place_screen
        s = fb_chain(["gravity", "normal"], ["gravity", "normal", "friction"])
        a, b = place_screen(s, 0).current, place_screen(s, 1).current
        for name in ("gravity", "normal"):
            self.assertTrue(np.allclose(part(a, name).get_center(), part(b, name).get_center(), atol=1e-6), name)

    def test_new_big_force_does_not_shrink_old_arrows(self):
        from worker.render_spec import place_screen
        s = fb_chain(["gravity 10"], ["gravity 10", "applied 40"])
        self.assertAlmostEqual(arrow_len(place_screen(s, 0).current, "gravity"),
                               arrow_len(place_screen(s, 1).current, "gravity"), places=6)

    def test_continue_refits_when_too_big(self):  # Review Focus 2
        from worker.render_spec import place_screen
        s = spec_of((rows(2), None), (rows(9), "continue"))
        body = place_screen(s, 1).current
        self.assertLessEqual(body.height, 6.0 + 1e-6)
        self.assertLessEqual(body.get_top()[1], 0.7 + 3.0 + 1e-6)

    def test_stack_puts_previous_on_top(self):
        from worker.render_spec import place_screen
        s = spec_of((E, None), (P1, "stack"))
        screen = place_screen(s, 1)
        self.assertEqual(texts_of(screen.top), texts_of(place_screen(s, 0).current))
        self.assertLessEqual(screen.top.get_top()[1], 3.7 + 1e-6)
        self.assertLessEqual(screen.current.get_top()[1], screen.top.get_bottom()[1] - 0.2 + 1e-6)
        self.assertGreaterEqual(screen.current.get_bottom()[1], -2.3 - 1e-6)

    def test_tall_top_stays_readable(self):  # DeepSeek keeps the free-body diagram up while the equation runs
        from manim import Text
        from worker.layout import MIN_FONT
        from worker.render_spec import place_screen
        s = spec_of((free_body("gravity 49", "normal 42"), None), (E, "stack"))
        screen = place_screen(s, 1)
        self.assertGreaterEqual(min(t.font_size for t in screen.top.get_family() if isinstance(t, Text)), MIN_FONT)
        self.assertLessEqual(screen.top.height, 3.6 + 1e-6)
        self.assertLessEqual(screen.current.get_top()[1], screen.top.get_bottom()[1] - 0.2 + 1e-6)
        self.assertGreaterEqual(screen.current.get_bottom()[1], -2.3 - 1e-6)

    def test_short_top_is_not_shrunk(self):
        from worker.render_spec import place_screen, primitive
        title = {"primitive": "title_card", "params": {"text": "Newton's second law"}}
        s = spec_of((title, None), (P1, "stack"))
        self.assertAlmostEqual(place_screen(s, 1).top.height, primitive(title).height, places=6)

    def test_second_stack_replaces_top(self):  # Review Focus 1
        from worker.render_spec import place_screen
        s = spec_of((E, None), (P1, "stack"), (C, "stack"))
        self.assertEqual(texts_of(place_screen(s, 2).top), texts_of(place_screen(s, 1).current))

    def test_fresh_has_no_top(self):
        from worker.render_spec import place_screen
        s = spec_of((E, None), (P1, "stack"), (C, "fresh"))
        self.assertIsNone(place_screen(s, 2).top)


if __name__ == "__main__":
    unittest.main()
