import importlib.util
import json
from pathlib import Path
import unittest
from unittest import mock
from worker.prompting import EXAMPLES

HAS_MANIM = importlib.util.find_spec("manim") is not None
MEMORY = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"


def one_beat(visual, narration="A short sentence about this."):
    return {"series": "Layout", "episode": 1, "total": 1, "title": "Check", "hookStyle": "puzzle", "topics": ["x"],
            "beats": [{"segment": "hook", "narration": narration, "visual": visual}]}


def force(name, angle, magnitude=10):
    return {"name": name, "magnitude": magnitude, "angleDeg": angle}


@unittest.skipUnless(HAS_MANIM, "manim not installed")
class LayoutTests(unittest.TestCase):
    def test_every_look_font_is_installed(self):  # missing fonts measure as substitutes and hide real layout problems
        import manimpango
        from worker.looks import LOOKS
        installed = set(manimpango.list_fonts())
        missing = sorted({font for look in LOOKS.values() for font in (look.serif, look.sans, look.mono)} - installed)
        self.assertFalse(missing, f"fonts missing: {missing}; run the layout tests in the Docker image, which has them")

    def tearDown(self):
        from worker.looks import use_look
        use_look(None)

    def test_examples_pass_in_every_look(self):
        from worker.layout import check_layout
        from worker.looks import LOOKS
        memory = json.loads(MEMORY.read_text(encoding="utf-8"))
        for name in LOOKS:
            check_layout(memory, name)
            for example, item in EXAMPLES.items():
                with self.subTest(look=name, example=example):
                    check_layout(one_beat(item["visual"]), name)

    def test_overlapping_labels_fail(self):
        from worker.layout import check_layout
        visual = {"primitive": "free_body", "params": {"object": "box", "forces": [
            force("applied", 0), force("tension", 2)]}}
        with self.assertRaisesRegex(ValueError, r'beat 0: labels "applied 10 N" and "tension 10 N" overlap'):
            check_layout(one_beat(visual), "night")

    def test_crowded_visual_fails_small_text(self):
        from worker.layout import check_layout
        lines = [f"value_{i} = compute_the_next_term_of_the_series(value_{i - 1}, step_size)" for i in range(1, 13)]
        with self.assertRaisesRegex(ValueError, r"beat 0: text .* is too small once the visual fits"):
            check_layout(one_beat({"primitive": "code_block", "params": {"lines": lines}}), "night")

    def test_vline_label_clears_the_y_axis_title(self):  # a DeepSeek ramp reel failed every look on this plot
        from worker.layout import check_layout
        visual = {"primitive": "plot", "params": {
            "x": {"label": "Ramp angle", "unit": "degrees", "min": 0, "max": 60},
            "y": {"label": "Acceleration", "unit": "m/s^2", "min": 0, "max": 8},
            "curves": [{"family": "linear", "coef": {"m": 0.132, "b": 0}, "label": "a at 30°"}],
            "markers": [{"kind": "vline", "x": 30, "label": "30°"}, {"kind": "point", "x": 30, "y": 3.2, "label": "3.2 m/s^2"}]}}
        for name in ("night", "bold"):
            check_layout(one_beat(visual), name)

    def test_stacked_small_text_names_the_carry(self):
        from worker.layout import check_layout
        equation = {"primitive": "equation", "params": {"formula": "newton_second", "given": [
            {"symbol": "m", "value": 5, "unit": "kg"}, {"symbol": "a", "value": 3.2, "unit": "m/s^2"}]}}
        code = {"primitive": "code_block", "params": {"lines": [f"value_{i} = compute_something(argument_{i})"
                                                                for i in range(8)]}}
        spec = one_beat(equation)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": code,
                              "carry": "stack"})
        with self.assertRaisesRegex(ValueError, r'^beat 1: stacked under beat 0, .*use "fresh" or shorten it'):
            check_layout(spec, "night")

    def test_every_beat_problem_is_reported_together(self):  # DeepSeek fixed one stack per retry and ran out
        from worker.layout import check_layout
        lines = [f"value_{i} = compute_the_next_term_of_the_series(value_{i - 1}, step_size)" for i in range(1, 13)]
        crowded = {"primitive": "code_block", "params": {"lines": lines}}
        spec = one_beat(crowded)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": crowded})
        spec["beats"][1]["carry"] = "fresh"
        with self.assertRaises(ValueError) as caught:
            check_layout(spec, "night")
        self.assertRegex(str(caught.exception), r"^beat 0: .*; beat 1: ")

    def test_free_body_can_stay_on_top_of_an_equation(self):  # what DeepSeek kept asking for
        from worker.layout import check_layout
        body = {"primitive": "free_body", "params": {"object": "box", "forces": [force("gravity", 270, 49),
                                                                                 force("normal", 90, 49)]}}
        spec = one_beat(body)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "carry": "stack",
                              "visual": {"primitive": "equation", "params": {"formula": "newton_second", "given": [
                                  {"symbol": "m", "value": 5, "unit": "kg"}, {"symbol": "a", "value": 3.2,
                                                                             "unit": "m/s^2"}]}}})
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(spec, name)

    def test_tall_picture_on_top_is_named(self):
        from worker.layout import check_layout
        body = EXAMPLES["plot"]["visual"]
        equation = {"primitive": "equation", "params": {"formula": "newton_second", "given": [
            {"symbol": "m", "value": 5, "unit": "kg"}, {"symbol": "a", "value": 3.2, "unit": "m/s^2"}]}}
        spec = one_beat(body)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": equation,
                              "carry": "stack"})
        with self.assertRaisesRegex(ValueError, r'^beat 1: the plot from beat 0 is too big to stay on top of a '
                                                r'stack .*; use "fresh" for beat 1'):
            check_layout(spec, "night")

    def test_five_stage_pipeline_passes_every_look(self):
        from worker.layout import check_layout
        visual = {"primitive": "pipeline_grid", "params": {"instructions": ["irmovq", "rrmovq", "addq", "mrmovq",
                                                                            "rmmovq"],
                                                           "stages": ["F", "D", "E", "M", "W"], "cycles": 9}}
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(visual), name)

    def test_merging_flow_in_levels_fits_every_look(self):  # what _repair makes of a chain with two parents
        from worker.flowgraph import dag_tiers
        from worker.layout import check_layout
        params = {"layout": "chain", "nodes": [
            {"id": "va", "label": "Virtual address"}, {"id": "vpn", "label": "Virtual page number"},
            {"id": "offset", "label": "Offset"}, {"id": "pte", "label": "Page table entry"},
            {"id": "pa", "label": "Physical address"}],
            "edges": [{"from": "va", "to": "vpn"}, {"from": "vpn", "to": "pte"}, {"from": "pte", "to": "pa"},
                      {"from": "offset", "to": "pa"}]}
        tiers = dag_tiers(params)
        params["layout"] = "tiers"
        for node in params["nodes"]:
            node["tier"] = tiers[node["id"]]
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat({"primitive": "flow", "params": params}), name)

    def test_net_force_along_gravity_keeps_labels_apart(self):  # live projectile runs: a ball at its apex
        from worker.layout import check_layout
        visual = {"primitive": "free_body", "params": {"object": "ball", "forces": [
            {"name": "gravity", "magnitude": 9.8, "angleDeg": 270}], "showNet": True}}
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(visual), name)
        visual["params"]["forces"].append({"name": "drag", "magnitude": 2, "angleDeg": 90})  # net 7.8 N, still down
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(visual), name)

    def test_working_without_an_answer_fits_every_look(self):  # what _show_working leaves on screen
        from worker.layout import check_layout
        visual = {"primitive": "equation", "params": {
            "expression": "F_net = m g sin θ − μ m g cos θ", "label": "Net force down the slope",
            "steps": ["a = g (sin θ − μ cos θ) = 9.8 × (0.5 − 0.173)", "a = 9.8 × 0.327 ≈ 3.2 m/s² down the ramp now",
                      "v = v₀ + a t = 0 + 3.2 × 2 = 6.4 m/s after 2 s"]}}
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(visual), name)

    def test_only_listed_beats_are_checked(self):
        from worker.layout import check_layout
        spec = one_beat(EXAMPLES["term_card"]["visual"])
        spec["beats"].append({"segment": "concept", "narration": " ".join(["the membrane lets water through"] * 30) + ".",
                              "visual": EXAMPLES["term_card"]["visual"]})
        check_layout(spec, "night", beats=[0])
        with self.assertRaisesRegex(ValueError, "beat 1: the sentence"):
            check_layout(spec, "night", beats=[1])

    def test_long_sentence_fails_caption(self):
        from worker.layout import check_layout
        sentence = " ".join(["the membrane lets water through"] * 30) + "."
        with self.assertRaisesRegex(ValueError, r'beat 0: the sentence "the membrane lets water through the m.*" is too long'):
            check_layout(one_beat(EXAMPLES["term_card"]["visual"], sentence), "night")

    # Round 9: seven retries were sentences one caption couldn't hold; their captions now turn a page instead.
    REAL_LONG = ("Halfway, at twelve point five milliliters, the hydrogen ion concentration is one point two five "
                 "millimoles over thirty-seven point five milliliters, about zero point zero three three molar, so pH is "
                 "one point four eight.")

    def test_long_sentence_pages_instead_of_failing(self):
        from worker.layout import check_layout
        from worker.looks import LOOKS, use_look
        from worker.render_spec import caption_pages
        for name in LOOKS:
            check_layout(one_beat(EXAMPLES["term_card"]["visual"], self.REAL_LONG), name)
            use_look(name)
            pages = caption_pages(self.REAL_LONG)
            self.assertIn(len(pages), (1, 2, 3), name)
            self.assertEqual(" ".join(pages), self.REAL_LONG)

    def test_page_breaks_prefer_clauses_and_never_split_a_number(self):
        from worker.looks import use_look
        from worker.render_spec import caption_pages
        use_look("bold")
        sentence = ("Nothing else changes, so the pressure follows temperature directly: four point eight nine times "
                    "three hundred seventy three point one five over two hundred ninety eight point one five, about six "
                    "point one two atmospheres.")
        pages = caption_pages(sentence)
        self.assertGreater(len(pages), 1)
        self.assertRegex(pages[0], r"[,;:]$")  # the colon is near the middle, so the first page ends there
        spoken = {"four", "point", "eight", "nine", "three", "hundred", "seventy", "one", "five", "two", "ninety", "six"}
        for page, after in zip(pages, pages[1:]):
            self.assertFalse(page.split()[-1].strip(",") in spoken and after.split()[0] in spoken, (page, after))


@unittest.skipUnless(HAS_MANIM, "manim not installed")
class RelaxTests(unittest.TestCase):
    def tearDown(self):
        from worker.looks import use_look
        use_look(None)

    def test_bar_value_never_runs_into_the_axis_title(self):  # live round: "ATP per glucose" over "30", 3 retries
        from worker.layout import check_layout
        visual = {"primitive": "bar_chart", "params": {"yLabel": "ATP yield (ATP per glucose)", "bars": [
            {"label": "Electron transport", "value": 30}, {"label": "Glycolysis", "value": 2},
            {"label": "Krebs cycle", "value": 2}]}}
        for name in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(visual), name)

    def test_labels_up_to_the_schema_caps_fit(self):  # the caps reject only what layout can't place
        from worker.engine import validate_visual
        from worker.layout import check_layout
        label = "Unaffected parents, sick child"[:34]
        flow = {"primitive": "flow", "params": {"layout": "chain", "nodes": [
            {"id": f"n{i}", "label": (label + " and more words")[:34]} for i in range(4)],
            "edges": [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(3)]}}
        cell = "Two unaffected parents can have an affected child, rarely"[:56]
        table = {"primitive": "compare", "params": {"columns": [{"heading": "Pattern"}, {"heading": "Means"}],
                                                    "rows": [{"cells": [cell, cell]} for _ in range(4)]}}
        for visual in (flow, table):
            validate_visual(visual)
            for name in ("night", "paper", "chalk", "bold"):
                check_layout(one_beat(visual), name)

    def test_small_text_under_a_stack_goes_fresh_without_a_retry(self):  # live reel: a term card at 14.7 pt
        from worker.layout import check_layout, relax_carries
        flow = {"primitive": "flow", "params": {"layout": "chain", "nodes": [
            {"id": "open", "label": "open(path, flags)"}, {"id": "fd", "label": "returns fd = 3"},
            {"id": "read", "label": "read(fd, buf, n)"}, {"id": "close", "label": "close(fd)"}],
            "edges": [{"from": "open", "to": "fd"}, {"from": "fd", "to": "read"}, {"from": "read", "to": "close"}]}}
        card = {"primitive": "term_card", "params": {"term": "read(fd, buf, n)", "definition": "Copies up to n bytes into "
                "buf and returns the count actually read; 0 signals end of file.",
                "example": "read returns 4096, then 4096, then 2048, then 0"}}
        spec = one_beat(flow)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": card,
                              "carry": "stack"})
        with self.assertRaisesRegex(ValueError, r"beat 1: stacked under beat 0, text .* too small to read on a stacked"):
            check_layout(spec, "night")
        self.assertEqual(relax_carries(spec, "night"), [1])
        check_layout(spec, "night")

    def test_carry_that_does_not_fit_falls_back_to_fresh(self):
        from worker.layout import check_layout, relax_carries
        crowded = {"primitive": "code_block", "params": {"lines": [f"value_{i} = compute_something(argument_{i})"
                                                                   for i in range(8)]}}
        spec = one_beat(EXAMPLES["equation"]["visual"])
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": crowded,
                              "carry": "stack"})
        self.assertEqual(relax_carries(spec, "night"), [1])
        self.assertEqual(spec["beats"][1]["carry"], "fresh")
        check_layout(spec, "night")

    def test_a_stack_that_fails_fresh_too_reports_the_fresh_problem(self):  # live round: "use fresh" three times
        from worker.layout import check_layout, relax_carries
        branch = {"primitive": "flow", "params": {"layout": "branch", "nodes": [
            {"id": "pyr", "label": "Pyruvate"}, {"id": "acetyl", "label": "Acetyl-CoA"}, {"id": "co2", "label": "CO2 released"}],
            "edges": [{"from": "pyr", "to": "acetyl", "label": "NADH made"}, {"from": "pyr", "to": "co2"}]}}
        names = ["Acetyl-CoA", "Citrate", "α-Ketoglutarate", "Succinate", "Oxaloacetate"]
        cycle = {"primitive": "flow", "params": {"layout": "cycle", "nodes": [{"id": f"n{i}", "label": name}
                                                                             for i, name in enumerate(names)],
                 "edges": [{"from": f"n{i}", "to": f"n{(i + 1) % 5}", **({"label": "CO2 out"} if i in (1, 2) else {})}
                           for i in range(5)]}}
        spec = one_beat(branch)
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.", "visual": cycle,
                              "carry": "stack"})
        self.assertEqual(relax_carries(spec, "night"), [1])
        try:  # fresh it may now fit; if it doesn't, the error must name the fresh screen's problem
            check_layout(spec, "night")
        except ValueError as error:
            self.assertNotIn("stacked", str(error))
            self.assertNotIn('use "fresh"', str(error))

    def test_an_odd_cycle_keeps_its_bottom_boxes_apart(self):  # 7 nodes: the bottom pair sat 2.17 apart in 2.4 boxes
        from worker.layout import check_layout
        names = ["Glucose enters", "Pyruvate made", "Acetyl formed", "NADH carries", "ATP synthase", "Oxygen accepts",
                 "Water leaves"]
        cycle = {"primitive": "flow", "params": {"layout": "cycle", "nodes": [{"id": f"n{i}", "label": name}
                                                                             for i, name in enumerate(names)],
                 "edges": [{"from": f"n{i}", "to": f"n{(i + 1) % 7}"} for i in range(7)]}}
        for look in ("night", "paper", "chalk", "bold"):
            check_layout(one_beat(cycle), look)

    def test_a_two_line_flow_label_gets_a_taller_box(self):  # live reel: "Net 2 ATP + 2 NADH" squeezed to ~9 px
        from worker.looks import use_look
        from worker.render_spec import primitive
        use_look("night")
        chain = {"primitive": "flow", "params": {"layout": "chain", "nodes": [
            {"id": "a", "label": "Glucose"}, {"id": "b", "label": "Split in two"}, {"id": "c", "label": "2 Pyruvate"},
            {"id": "d", "label": "Net 2 ATP + 2 NADH"}], "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"},
                                                               {"from": "c", "to": "d"}]}}
        body = primitive(chain)
        piece = body.parts[3][1]
        self.assertGreater(piece[0].height, 0.62)
        self.assertGreaterEqual(piece[1].font_size, 18)

    def test_long_compare_cells_wrap_instead_of_shrinking(self):  # live reel: "Krebs cycle and electron transport"
        from worker.looks import use_look
        from worker.render_spec import primitive
        use_look("night")
        table = {"primitive": "compare", "params": {"columns": [{"heading": "With oxygen"}, {"heading": "No oxygen"}],
                 "rows": [{"cells": ["Krebs cycle and electron transport", "Fermentation only"]}]}}
        cell = primitive(table).parts[0][1][0]
        self.assertGreaterEqual(cell.font_size, 20)

    def test_cycle_edge_labels_sit_beside_their_arrows(self):  # live reel: "acetyl-CoA in" on its arrow, then far off
        from manim import Arrow, Text
        from worker.looks import use_look
        from worker.render_spec import primitive
        from worker.render_stem import _rect_gap
        names = ["Citrate", "Isocitrate", "α-Ketoglutarate", "Succinate", "Fumarate", "Oxaloacetate"]
        labels = {0: "", 1: "CO2 out", 2: "CO2 out", 5: "acetyl-CoA in"}
        cycle = {"primitive": "flow", "params": {"layout": "cycle", "nodes": [{"id": f"n{i}", "label": name}
                                                                             for i, name in enumerate(names)],
                 "edges": [{"from": f"n{i}", "to": f"n{(i + 1) % 6}", **({"label": labels[i]} if labels.get(i) else {})}
                           for i in range(6)]}}
        for name in ("night", "paper", "chalk", "bold"):
            use_look(name)
            body = primitive(cycle)
            boxes = [part[1][0] for part in body.parts]
            edge_texts = [m for part in body.parts for m in part[1].submobjects[2:] if isinstance(m, Text)]
            self.assertEqual(len(edge_texts), 3)
            arrows = [m for part in body.parts for m in part[1].submobjects[2:] if isinstance(m, Arrow)]
            for label in edge_texts:
                for box in boxes:
                    apart = (label.get_left()[0] >= box.get_right()[0] or box.get_left()[0] >= label.get_right()[0]
                             or label.get_bottom()[1] >= box.get_top()[1] or box.get_bottom()[1] >= label.get_top()[1])
                    self.assertTrue(apart, f"{name}: '{label.text}' overlaps a box")
                gaps = []
                for arrow in arrows:  # no arrow runs through a label, and the nearest one sits right beside it
                    start, end = arrow.get_start(), arrow.get_end()
                    points = [start + (end - start) * k / 40 for k in range(41)]
                    gap = min(_rect_gap(label.get_center(), (label.width / 2, label.height / 2), q) for q in points)
                    self.assertGreater(gap, 0.02, f"{name}: an arrow runs through '{label.text}'")
                    gaps.append(gap)
                self.assertLess(min(gaps), 0.35, f"{name}: '{label.text}' is far from every arrow")

    def test_a_membrane_names_its_sides(self):  # live reel: mitochondrial pumping said "out of the cell"
        from manim import Text
        from worker.looks import use_look
        from worker.render_spec import primitive
        use_look("night")
        pump = {"primitive": "membrane_transport", "params": {"mode": "active", "particle": "H+", "outside": 9,
                "inside": 3, "direction": "out", "sides": {"outside": "intermembrane space", "inside": "matrix"}}}
        words = [m.text for m in primitive(pump).get_family() if isinstance(m, Text)]
        self.assertTrue(any("intermembrane" in w for w in words))
        self.assertFalse(any("cell" in w for w in words))

    def test_carry_that_fits_is_kept(self):
        from worker.layout import relax_carries
        spec = one_beat(EXAMPLES["equation"]["visual"])
        spec["beats"].append({"segment": "concept", "narration": "A short sentence about this.",
                              "visual": EXAMPLES["term_card"]["visual"], "carry": "stack"})
        self.assertEqual(relax_carries(spec, "night"), [])
        self.assertEqual(spec["beats"][1]["carry"], "stack")


class RetryTests(unittest.TestCase):
    def test_layout_error_is_retried(self):
        from worker.script import make_script
        memory = json.loads(MEMORY.read_text(encoding="utf-8"))

        class Stub:
            def __init__(self):
                self.calls = 0
                self.chat = self
                self.completions = self

            def create(self, **_):
                self.calls += 1
                message = mock.Mock(content=json.dumps(memory))
                return mock.Mock(choices=[mock.Mock(message=message)])
        stub = Stub()
        failures = [ValueError('beat 0: labels "a" and "b" overlap; shorten them or show fewer'), None]
        with mock.patch("worker.script.check_layout", side_effect=failures) as layout, \
                mock.patch("worker.script.relax_carries", return_value=[]):
            make_script({"courseCode": "CPSC 213", "hookStyle": memory["hookStyle"], "rawNotes": "x"}, client=stub)
        self.assertEqual(stub.calls, 2)
        self.assertEqual(layout.call_count, 2)

    def test_script_asks_for_a_steady_temperature(self):  # default 1.0 made the same notes pass or fail at random
        from worker.script import make_script
        memory = json.loads(MEMORY.read_text(encoding="utf-8"))
        sent = {}

        class Stub:
            def __init__(self):
                self.chat = self
                self.completions = self

            def create(self, **kwargs):
                sent.update(kwargs)
                return mock.Mock(choices=[mock.Mock(message=mock.Mock(content=json.dumps(memory)))])
        with mock.patch("worker.script.check_layout"), mock.patch("worker.script.relax_carries", return_value=[]):
            make_script({"courseCode": "CPSC 213", "hookStyle": memory["hookStyle"], "rawNotes": "x"}, client=Stub())
        self.assertLessEqual(sent.get("temperature", 1.0), 0.7)


if __name__ == "__main__":
    unittest.main()
