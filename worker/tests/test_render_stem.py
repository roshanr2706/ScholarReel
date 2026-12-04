import importlib.util
import unittest
from worker.prompting import EXAMPLES

HAS_MANIM = importlib.util.find_spec("manim") is not None
RAMP_PLOT = {"x": {"label": "Ramp angle", "unit": "degrees", "min": 0, "max": 60},
             "y": {"label": "Acceleration", "unit": "m/s^2", "min": 0, "max": 8},
             "curves": [{"family": "linear", "coef": {"m": 0.132, "b": 0}, "label": "a at 30°"}],
             "markers": [{"kind": "vline", "x": 30, "label": "30°"}, {"kind": "point", "x": 30, "y": 3.2, "label": "3.2 m/s^2"}]}
NEWTON = {"formula": "newton_second", "given": [{"symbol": "m", "value": 5, "unit": "kg"},
                                                {"symbol": "a", "value": 3.2, "unit": "m/s^2"}], "steps": ["F = m a"]}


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

    def test_reveal_beat_renders(self):
        from manim import tempconfig
        from worker.looks import use_look
        from worker.render_spec import SpecScene

        def words(text, start=0.6, step=0.3):
            return [{"word": w.strip("."), "start": round(start + i * step, 3), "end": round(start + (i + 1) * step, 3)}
                    for i, w in enumerate(text.split())]
        first, second = "Cross Aa with Aa and AA shows up.", "Then aa appears last."
        rows = [{"beatIndex": 0, "segment": "walkthrough", "sentence": first, "audioDurationSec": 2.6, "durationSec": 2.8,
                 "words": words(first)},
                {"beatIndex": 0, "segment": "walkthrough", "sentence": second, "audioDurationSec": 1.5, "durationSec": 1.7,
                 "words": words(second)}]

        class Beat(SpecScene):
            spec = {"series": "Genetics", "episode": 1, "total": 1, "title": "Punnett", "look": "chalk",
                    "beats": [{"segment": "walkthrough", "narration": first + " " + second,
                               "visual": EXAMPLES["punnett"]["visual"]}]}
            timings = rows
            added = []

            def add(self, *mobjects):
                self.added.extend((round(self.renderer.time, 3), m) for m in mobjects)
                return super().add(*mobjects)
        try:
            with tempconfig({"dry_run": True, "frame_rate": 30, "disable_caching": True}):
                scene = Beat()
                scene.render()
            self.assertAlmostEqual(scene.renderer.time, 2.8 + 1.7 + 1.5, delta=1 / 30)
            # Cells appear on the spoken "Aa"/"AA" words (0.9, 1.5, 2.1 s), after the 0.5 s entrance; the last is named only in the second
            # sentence, so it is clamped to the end of the first sentence's audio (2.6 s).
            cells = [t for t, m in scene.added if len(m.submobjects) == 2 and type(m.submobjects[0]).__name__ == "Square"]
            self.assertEqual(len(cells), 4)
            for got, want in zip(cells, [0.9, 1.5, 2.1, 2.6]):
                self.assertAlmostEqual(got, want, delta=2 / 30)
        finally:
            use_look(None)

    def test_events_a_float_hair_apart_do_not_break_the_timeline(self):  # found rendering a chalk free_body beat
        from manim import tempconfig
        from worker.looks import use_look
        from worker.render_spec import SpecScene
        first = "The normal force pushes back while gravity pulls down the slope."
        spoken = [{"word": w.strip("."), "start": round(0.6 + i * 0.3, 3), "end": round(0.9 + i * 0.3, 3)}
                  for i, w in enumerate(first.split())]

        class Beat(SpecScene):
            spec = {"series": "Forces", "episode": 1, "total": 1, "title": "Ramp", "look": "chalk",
                    "beats": [{"segment": "walkthrough", "narration": first, "visual": EXAMPLES["free_body"]["visual"]}]}
            timings = [{"beatIndex": 0, "segment": "walkthrough", "sentence": first, "audioDurationSec": 4.0,
                        "durationSec": 4.2, "words": spoken}]
        try:
            with tempconfig({"dry_run": True, "frame_rate": 30, "disable_caching": True}):
                scene = Beat()
                scene.render()
            self.assertAlmostEqual(scene.renderer.time, 4.2 + 1.5, delta=1 / 30)
        finally:
            use_look(None)

    def test_beat_scene_is_exactly_its_frames(self):  # static waits round down in Manim, animations round up
        from manim import tempconfig
        from worker.looks import use_look
        from worker.render_spec import BeatScene

        class Beat(BeatScene):
            spec = {"series": "Forces", "episode": 1, "total": 1, "title": "Ramp", "look": "paper",
                    "beats": [{"segment": "concept", "narration": "Second.", "visual": EXAMPLES["free_body"]["visual"]}]}
            timings = [{"beatIndex": 0, "segment": "concept", "sentence": "Second.", "audioDurationSec": 1.8,
                        "durationSec": 2.0, "words": []}]
        try:
            with tempconfig({"dry_run": True, "frame_rate": 30, "disable_caching": True}):
                scene = Beat()
                scene.render()
            self.assertAlmostEqual(scene.renderer.time, 2.0, delta=0.5 / 30)
            Beat.is_last = True
            with tempconfig({"dry_run": True, "frame_rate": 30, "disable_caching": True}):
                scene = Beat()
                scene.render()
            self.assertAlmostEqual(scene.renderer.time, 3.5, delta=0.5 / 30)
        finally:
            use_look(None)

    def test_plot_has_curve_and_marker_parts(self):
        from worker.render_stem import draw_plot
        body = draw_plot(RAMP_PLOT)
        self.assertEqual([m.key for _, m, _ in body.parts], ["curve:a at 30°", "marker:30°", "marker:3.2 m/s^2"])
        self.assertEqual([label for label, _, _ in body.parts], ["a at 30°", "30°", "3.2 m/s^2"])
        self.assertTrue(all(container is body for _, _, container in body.parts))

    def test_equation_lines_are_unnamed_parts(self):
        from worker.render_stem import draw_equation
        body = draw_equation(NEWTON)
        self.assertEqual([label for label, _, _ in body.parts], ["", "", "", ""])
        self.assertEqual([m.key for _, m, _ in body.parts], ["given:m", "given:a", "step:F = m a", "result:F"])

    def test_section_names_are_not_drawn(self):  # "HOOK" / "TAKEAWAY" badges made every reel look like a demo
        from worker.render_spec import play_beat

        class StubScene:
            def __init__(self):
                self.shown = []

            def add(self, *mobjects):
                self.shown += mobjects

            def remove(self, *mobjects):
                pass

        scene = StubScene()
        beat = {"segment": "hook", "narration": "Why does ice float?",
                "visual": {"primitive": "title_card", "params": {"text": "Ice"}}}
        rows = [{"sentence": "Why does ice float?", "durationSec": 1.0, "words": []}]
        spec = {"beats": [beat]}
        drawn = play_beat(scene, spec, 0, rows, lambda animations, seconds: [scene.add(a.mobject) for a in animations])
        texts = [str(getattr(m, "original_text", "")) for item in [*scene.shown, *drawn] if item is not None
                 for m in item.get_family()]
        self.assertFalse([t for t in texts if t.strip().upper() == "HOOK"], texts)

    def test_long_caption_turns_its_page_on_the_first_word_of_the_next(self):
        from worker.looks import use_look
        from worker.render_spec import caption_pages, play_beat
        use_look("bold")
        sentence = ("Five moles of oxygen make three moles of carbon dioxide, so eight moles of oxygen make eight times "
                    "three divided by five, which is four point eight moles of carbon dioxide.")
        pages = caption_pages(sentence)
        self.assertEqual(len(pages), 2)
        count = len(sentence.split())
        words = [{"word": w, "start": 0.3 * k, "end": 0.3 * k + 0.25} for k, w in enumerate(sentence.split())]
        rows = [{"sentence": sentence, "durationSec": 0.3 * count + 0.4, "audioDurationSec": 0.3 * count, "words": words}]
        shown, clock = [], [0.0]

        class StubScene:
            def add(self, *mobjects):
                shown.extend((clock[0], str(getattr(m, "original_text", ""))) for m in mobjects)

            def remove(self, *mobjects):
                pass

        def advance(animations, seconds):
            clock[0] += seconds

        beat = {"segment": "concept", "narration": sentence, "visual": {"primitive": "title_card", "params": {"text": "O2"}}}
        try:
            screen = play_beat(StubScene(), {"beats": [beat]}, 0, rows, advance)
        finally:
            use_look(None)
        turns = [at for at, text_ in shown if text_.replace(chr(10), " ") == pages[1]]
        self.assertEqual(len(turns), 1)
        first = len(pages[0].split())
        self.assertAlmostEqual(turns[0], 0.3 * first, delta=1 / 30 + 0.5)  # a frame, plus the intro the stub counts
        self.assertEqual(str(screen.caption.original_text).replace(chr(10), " "), pages[1])

    def test_every_part_leaves_its_body_when_detached(self):  # a pedigree's parents never appeared in a live reel
        from worker.prompting import EXAMPLES
        from worker.render_spec import _detach, primitive
        for name, example in EXAMPLES.items():
            body = primitive(example["visual"])
            for key, mobject, parent in _detach(body):
                self.assertFalse(any(mobject is m for m in body.get_family()), f"{name}: {key} is still in the body")
                self.assertTrue(any(parent is m for m in body.get_family()), f"{name}: {key} goes back outside the body")

    def test_caption_has_one_glyph_per_letter(self):  # review: fi/fl ligatures shifted the karaoke highlight
        from worker.looks import LOOKS, use_look
        from worker.render_spec import _caption_words, caption_mobject
        sentence = "The first field flows fine, efficiently. It wraps onto a second line of the caption here."
        try:
            for name in LOOKS:
                use_look(name)
                caption, _ = caption_mobject(sentence)
                words = _caption_words(caption, sentence)
                self.assertEqual([len(w) for w in words], [len(w) for w in sentence.split()], name)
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

    def test_every_preset_phase_draws(self):
        from worker.charts import PRESETS
        from worker.render_spec import primitive
        for kind, preset in PRESETS.items():
            for phase in [None, *preset["phases"]]:
                params = {"kind": kind, **({"highlight": phase} if phase else {})}
                with self.subTest(kind=kind, phase=phase):
                    self.assertGreater(primitive({"primitive": "preset_graph", "params": params}).width, 0)

    def test_batch_2_3_variants_draw(self):
        from worker.bonding import SHAPES
        from worker.render_spec import primitive
        variants = [("vsepr_shape", {"central": "S", "bonding": b, "lonePairs": l, "ligand": "F"}) for b, l in SHAPES]
        variants += [("ray_diagram", {"element": e, "focal": 10, "objectDistance": d, "objectHeight": 2})
                     for e in ("converging_lens", "diverging_lens", "concave_mirror", "convex_mirror") for d in (5, 25)]
        variants += [("membrane_transport", {"mode": m, "particle": "glucose", "outside": 8, "inside": 2})
                     for m in ("diffusion", "facilitated", "osmosis")]
        variants += [
            ("oscillator", {"kind": "pendulum", "amplitudeDeg": 20, "phase": "quarter"}),
            ("oscillator", {"kind": "spring", "amplitude": 0.1, "phase": "half"}),
            ("collision", {"bodies": [{"label": "A", "mass": 2, "velocity": 3}, {"label": "B", "mass": 1, "velocity": -1}],
                           "type": "perfectly_inelastic"}),
            ("titration_curve", {"acid": "strong", "acidConc": 0.1, "acidVolume": 25, "baseConc": 0.1}),
            ("ice_table", {"reactants": [{"coef": 1, "formula": "CaCO3(s)", "initial": 1}],
                           "products": [{"coef": 1, "formula": "CaO(s)", "initial": 0},
                                        {"coef": 1, "formula": "CO2(g)", "initial": 0}], "k": 0.5}),
            ("phase_diagram", {"substance": "co2", "point": {"T": -60, "P": 10}}),
            ("phase_diagram", {"substance": "generic", "path": [{"T": 50, "P": 10}, {"T": 50, "P": 90}]}),
            ("scale_bar", {"kind": "em_spectrum", "markers": [{"label": "green", "value": 5.3e-7}]}),
            ("scale_bar", {"kind": "custom_log", "markers": [{"label": "A4", "value": 440}],
                           "range": {"min": 20, "max": 20000}, "unit": "Hz"}),
            ("bar_chart", {"bars": [{"label": "loss", "value": -12}, {"label": "gain", "value": 30}]}),
            ("projectile", {"v0": 10, "angleDeg": 0, "height": 20, "find": "flight_time"}),
        ]
        for name, params in variants:
            with self.subTest(name=name, params=params):
                self.assertGreater(primitive({"primitive": name, "params": params}).width, 0)

    def test_resultant_never_borrows_a_bare_r(self):  # a projectile reel called v0 "R", then used R for range
        from manim import MarkupText, Text
        from worker.render_spec import primitive
        parts = [{"label": "vx", "magnitude": 17.3, "angleDeg": 0}, {"label": "vy", "magnitude": 10, "angleDeg": 90}]

        def words(params):
            body = primitive({"primitive": "vector_add", "params": {"vectors": parts, "unit": "m/s", "showComponents": True, **params}})
            return " ".join(m.text for m in body.get_family() if isinstance(m, (Text, MarkupText)))
        named, unnamed = words({"resultantLabel": "v0"}), words({})
        self.assertIn("v0=20m/s", named.replace(" ", ""))
        self.assertIn("Resultant", unnamed)
        for drawn in (named, unnamed):
            self.assertNotRegex(drawn.replace(" ", ""), r"(?<![A-Za-z])R[xy]?=")

    def test_markup_is_escaped(self):
        from worker.render_stem import rich
        self.assertEqual(len(rich([("a<b&c", "base")])), 5)


if __name__ == "__main__":
    unittest.main()
