import copy
import json
from pathlib import Path
import unittest
from worker.checks import CHECKS, check_beat, register
from worker.engine import apply_say_table, validate_spec, validate_visual

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"


@register("fake_force")
def _fake_force(params):
    return {"label": "net force", "value": 6.0, "unit": "N", "inputs": [10.0, 4.0]}


@register("fake_balanced")
def _fake_balanced(params):
    return {"label": "net force", "value": 0.0, "unit": "N", "inputs": [5.0, 5.0]}


@register("fake_ratio")
def _fake_ratio(params):
    return {"label": "phenotype ratio", "value": (3, 1), "unit": None, "inputs": []}


def beat(narration, claimed=None, primitive="fake_force"):
    params = {} if claimed is None else {"claimed": claimed}
    return {"segment": "walkthrough", "narration": narration, "visual": {"primitive": primitive, "params": params}}


class ClaimTests(unittest.TestCase):
    def test_claim_mismatch(self):
        with self.assertRaisesRegex(ValueError, r"beat 2: fake_force claimed net force 5 N, computed 6 N"):
            check_beat(2, beat("The net force is five newtons.", claimed=5))

    def test_narration_must_state_claim(self):
        with self.assertRaisesRegex(ValueError, r"beat 0: narration never states the computed net force \(6 N\)"):
            check_beat(0, beat("The forces do not cancel.", claimed=6))

    def test_number_words_count(self):
        check_beat(0, beat("So the net force is six newtons.", claimed=6))

    def test_conflicting_value_fails(self):
        with self.assertRaisesRegex(ValueError, r"beat 0: narration says net force is 8 N, but the visual computes 6 N"):
            check_beat(0, beat("It is 6 newtons, or really 8 newtons.", claimed=6))

    def test_inputs_with_same_unit_are_not_conflicts(self):
        check_beat(0, beat("Gravity pulls 10 newtons, friction 4 newtons, leaving 6 newtons net.", claimed=6))

    def test_working_before_the_answer_is_not_a_conflict(self):  # DeepSeek: "mg sine 30 is 24.5 N ... so net force is 16 N"
        check_beat(0, beat("The slope pulls 9 newtons, friction takes 3 newtons, so the net force is 6 newtons.",
                           claimed=6))

    def test_a_number_after_the_answer_still_conflicts(self):
        with self.assertRaisesRegex(ValueError, r"narration says net force is 9 N, but the visual computes 6 N"):
            check_beat(0, beat("The net force is 6 newtons. Then it becomes 9 newtons.", claimed=6))

    def test_unspoken_claim_says_how_to_fix_it(self):
        with self.assertRaisesRegex(ValueError, r"never states the computed net force \(6 N\); say it in this beat, or "
                                                r"make the visual compute what the narration talks about"):
            check_beat(0, beat("The forces do not cancel.", claimed=6))

    def test_claim_said_elsewhere_in_the_same_picture_counts(self):  # a continued beat needn't repeat the number
        check_beat(1, beat("Friction opposes the motion.", claimed=6), also_spoken=["So the net force is 6 newtons."])
        with self.assertRaisesRegex(ValueError, r"never states the computed net force"):
            check_beat(1, beat("Friction opposes the motion.", claimed=6), also_spoken=["It is 7 newtons."])

    def test_nothing_to_claim_says_remove_it(self):
        with self.assertRaisesRegex(ValueError, r'beat 0: equation shows no result to claim; remove "claimed"'):
            check_beat(0, {"segment": "concept", "narration": "F equals m a.", "visual": {
                "primitive": "equation", "params": {"expression": "F = m·a", "claimed": 3}}})

    def test_no_claim_no_narration_check(self):
        check_beat(0, beat("Some forces act here."))

    def test_ratio_claims(self):
        check_beat(0, beat("Expect three to one.", claimed="3:1", primitive="fake_ratio"))
        with self.assertRaisesRegex(ValueError, r"beat 1: fake_ratio claimed phenotype ratio 1:1, computed 3:1"):
            check_beat(1, beat("Expect 1:1.", claimed="1:1", primitive="fake_ratio"))
        with self.assertRaisesRegex(ValueError, r"narration never states the computed phenotype ratio \(3:1\)"):
            check_beat(0, beat("Expect a split.", claimed="3:1", primitive="fake_ratio"))
        with self.assertRaisesRegex(ValueError, r"narration says phenotype ratio is 1:1, but the visual computes 3:1"):
            check_beat(0, beat("It's 3:1, not 1:1.", claimed="3:1", primitive="fake_ratio"))
        check_beat(0, beat("Genotypes go 1:2:1, but phenotypes go 3:1.", claimed="3:1", primitive="fake_ratio"))

    def test_zero_needs_no_unit(self):  # review Important #4
        check_beat(0, beat("The two pulls cancel, so the net force is zero.", claimed=0, primitive="fake_balanced"))

    def test_say_table_runs_before_reading_numbers(self):
        check_beat(0, beat("So six newtons is the net force.", claimed=6))


class SpokenFormulaTests(unittest.TestCase):
    def test_formula_tokens_are_spelled_for_the_voice(self):
        self.assertEqual(apply_say_table("Plants take in CO2."), "Plants take in C O 2.")
        self.assertEqual(apply_say_table("Glucose is C6H12O6"), "Glucose is C 6 H 12 O 6")
        self.assertEqual(apply_say_table("MgCl2 dissolves"), "M G C L 2 dissolves")

    def test_other_tokens_are_left_alone(self):
        text = "The F1 generation makes ATP at pH 7 using NADH, vitamin B12 and SHA256."
        self.assertEqual(apply_say_table(text), text)

    def test_letter_a_is_said_as_a_letter(self):  # Kokoro read "9, A thru E" as "9, uh thru E"
        letter = "[A](/ˈA/)"
        self.assertEqual(apply_say_table("Digits 0 thru 9, A thru E."), f"Digits 0 thru 9, {letter} thru E.")
        self.assertEqual(apply_say_table("A and B are alleles."), f"{letter} and B are alleles.")
        self.assertEqual(apply_say_table("Its type is A."), f"Its type is {letter}.")
        self.assertEqual(apply_say_table("Allele A wins"), f"Allele {letter} wins")

    def test_article_a_is_left_alone(self):
        for text in ("A cell divides.", "Yes. A plant grows, A cell divides", "It said: A gene"):
            self.assertEqual(apply_say_table(text), text)

    def test_formula_in_narration_no_longer_fails_validation(self):
        check_beat(0, {"segment": "hook", "narration": "Why does H2O expand when it freezes?",
                       "visual": {"primitive": "title_card", "params": {"text": "Ice"}}})
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["narration"] += " Some chips store FP16 values and plants take in CO2."
        validate_spec(spec, "CPSC 213", "puzzle")


class RegressionTests(unittest.TestCase):
    def test_example_is_not_an_exam(self):  # "exam\w*" rejected every script that said "for example"
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["narration"] += " For example, examine the next examples closely."
        validate_spec(spec, "CPSC 213", "puzzle")
        for phrase in ("This is on the exam.", "Two exams cover it.", "Study for the midterm."):
            spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            spec["beats"][1]["narration"] += " " + phrase
            with self.assertRaisesRegex(ValueError, "Generic-content rule violated"):
                validate_spec(spec, "CPSC 213", "puzzle")

    def test_continue_onto_another_type_becomes_fresh(self):  # DeepSeek used it to go back to an older picture
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["carry"] = "continue"  # title_card after byte_row
        self.assertEqual(validate_spec(spec, "CPSC 213", "puzzle")["beats"][1]["carry"], "fresh")

    # Live baseline, 4 subjects x 3 runs: 1/12 passed first try. These are the retries the worker can repair itself.
    def test_numbers_are_not_course_codes(self):  # "705 purple and 224 white, out of 929" failed as a course code
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["narration"] += " Mendel counted 705 purple out of 929 plants."
        validate_spec(spec, "CPSC 213", "puzzle")
        spec["beats"][1]["narration"] += " As in BIOL 121."
        with self.assertRaisesRegex(ValueError, "Generic-content rule violated: BIOL 121"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_hook_style_is_set_not_failed(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["hookStyle"] = "analogy"
        self.assertEqual(validate_spec(spec, "CPSC 213", "question")["hookStyle"], "question")

    def test_segments_are_put_in_order(self):  # segments aren't drawn any more; only their order mattered
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for beat, segment in zip(spec["beats"], ["concept", "hook", "walkthrough", "walkthrough"]):
            beat["segment"] = segment
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertEqual([b["segment"] for b in result["beats"]], ["hook", "concept", "walkthrough", "takeaway"])

    def test_claim_on_a_visual_that_computes_nothing_is_dropped(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][3]["visual"]["params"]["claimed"] = 3
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertNotIn("claimed", result["beats"][3]["visual"]["params"])

    def test_wrong_claim_is_corrected_when_the_narration_is_right(self):
        from worker.prompting import EXAMPLES
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["visual"] = copy.deepcopy(EXAMPLES["free_body"]["visual"])  # computes 14.5 N
        spec["beats"][1]["visual"]["params"]["claimed"] = 16
        spec["beats"][1]["narration"] = "Down the slope, the net force comes to 14.5 newtons."
        self.assertEqual(validate_spec(spec, "CPSC 213", "puzzle")["beats"][1]["visual"]["params"]["claimed"], 14.5)
        spec["beats"][1]["visual"]["params"]["claimed"] = 16
        spec["beats"][1]["narration"] = "Down the slope, the net force comes to 16 newtons."
        with self.assertRaisesRegex(ValueError, "beat 1: free_body claimed net force 16 N, computed 14.5 N"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_classic_five_stage_pipeline_fits(self):  # every live CS run first drew 5 instructions over 9 cycles
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"] = {"primitive": "pipeline_grid", "params": {
            "instructions": ["irmovq", "rrmovq", "addq", "mrmovq", "rmmovq"], "stages": ["F", "D", "E", "M", "W"],
            "cycles": 9}}
        validate_spec(spec, "CPSC 213", "puzzle")

    def test_subscript_symbols_are_plain(self):  # DeepSeek wrote v₀ where kinematics_v names v0
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"] = {"primitive": "equation", "params": {"formula": "kinematics_v", "given": [
            {"symbol": "v₀", "value": 0, "unit": "m/s"}, {"symbol": "a", "value": 3.2, "unit": "m/s²"},
            {"symbol": "t", "value": 2, "unit": "s"}]}}
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertEqual(result["beats"][2]["visual"]["params"]["given"][0]["symbol"], "v0")

    def test_bad_params_get_a_precise_error(self):  # was "{...} is not valid under any of the given schemas"
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"] = {"primitive": "pipeline_grid", "params": {
            "instructions": ["a", "b", "c", "d", "e", "f"], "stages": ["F", "D", "E", "M", "W"], "cycles": 12}}
        with self.assertRaises(ValueError) as caught:
            validate_spec(spec, "CPSC 213", "puzzle")
        message = str(caught.exception)
        self.assertNotIn("is not valid under any of the given schemas", message)
        self.assertIn("beats/2/visual/params/instructions", message)
        self.assertIn("beats/2/visual/params/cycles", message)

    def test_carry_inside_the_visual_moves_to_the_beat(self):  # DeepSeek wrote it there three attempts running
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"]["carry"] = "stack"
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertEqual(result["beats"][2]["carry"], "stack")
        self.assertNotIn("carry", result["beats"][2]["visual"])

    def test_continue_chain_shares_its_spoken_result(self):
        from worker.prompting import EXAMPLES
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        visual = EXAMPLES["free_body"]["visual"]  # computes and claims a 14.5 N net force
        spec["beats"][1]["visual"] = copy.deepcopy(visual)
        spec["beats"][1]["narration"] = "Down the slope, the net force comes to 14.5 newtons."
        spec["beats"][2]["visual"] = copy.deepcopy(visual)
        spec["beats"][2]["carry"] = "continue"
        validate_spec(spec, "CPSC 213", "puzzle")
        spec["beats"][2]["carry"] = "fresh"
        spec["beats"][2]["narration"] = "So the block feels 17 newtons down the slope."
        with self.assertRaisesRegex(ValueError, r"beat 2: narration never states the computed net force"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_right_claim_on_a_beat_that_doesnt_say_it_is_dropped(self):
        # Live phys runs: the free body showed the net force while its beat listed the forces, and the next beat said
        # "so the net force is about sixteen newtons". The picture is computed, so nothing spoken contradicts it.
        from worker.prompting import EXAMPLES
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["visual"] = copy.deepcopy(EXAMPLES["free_body"]["visual"])  # computes and claims 14.5 N
        spec["beats"][1]["narration"] = "Gravity pulls 49 newtons; the ramp pushes back with 42.4 newtons."
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertNotIn("claimed", result["beats"][1]["visual"]["params"])
        self.assertTrue(result["beats"][1]["visual"]["params"]["showNet"])

    def test_right_claim_on_an_equation_about_another_quantity_is_dropped(self):
        # Live phys run: kinematics_v drew v = 6.4 m/s while the narration gave the acceleration, 3.2 m/s².
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"] = {"primitive": "equation", "params": {"formula": "kinematics_v", "given": [
            {"symbol": "v0", "value": 0, "unit": "m/s"}, {"symbol": "a", "value": 3.2, "unit": "m/s²"},
            {"symbol": "t", "value": 2, "unit": "s"}], "claimed": 6.4}}
        spec["beats"][2]["narration"] = "So the acceleration is about 3.2 meters per second squared."
        result = validate_spec(spec, "CPSC 213", "puzzle")
        self.assertNotIn("claimed", result["beats"][2]["visual"]["params"])

    def test_claim_still_fails_when_the_narration_contradicts_or_the_claim_is_wrong(self):
        from worker.prompting import EXAMPLES
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][1]["visual"] = copy.deepcopy(EXAMPLES["free_body"]["visual"])
        spec["beats"][1]["narration"] = "Down the slope that leaves 17 newtons."
        with self.assertRaisesRegex(ValueError, r"beat 1: narration never states the computed net force \(14.5 N\)"):
            validate_spec(copy.deepcopy(spec), "CPSC 213", "puzzle")
        spec["beats"][1]["narration"] = "Three forces act on the block."
        spec["beats"][1]["visual"]["params"]["claimed"] = 16  # a wrong belief that later beats may repeat
        with self.assertRaisesRegex(ValueError, "beat 1: free_body claimed net force 16 N, computed 14.5 N"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_carry_is_in_the_schema(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["carry"] = "stack"
        validate_spec(spec, "CPSC 213", "puzzle")
        spec["beats"][2]["carry"] = "sideways"
        with self.assertRaisesRegex(ValueError, "carry"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_all_problems_are_reported_together(self):  # one error per retry ran DeepSeek out of its 3 tries
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][0]["visual"]["params"]["highlight"] = 7
        for beat in spec["beats"]:  # too long overall, but each beat stays under the schema's 900 characters
            beat["narration"] += " " + " ".join(["Bytes sit in memory one after another."] * 6)
        with self.assertRaises(ValueError) as caught:
            validate_spec(spec, "CPSC 213", "puzzle")
        message = str(caught.exception)
        self.assertIn("byte_row: highlight is outside the data", message)
        self.assertIn("Estimated duration", message)
        words = sum(len(beat["narration"].split()) for beat in spec["beats"])
        # Told only the range, DeepSeek cut 8 of 201 words; say how many to cut.
        self.assertIn(f"has {words} spoken words; cut about {words - 200} words", message)

    def test_length_is_a_guide_not_a_wall(self):  # the reference reels run 85-95 s; only broken lengths are rejected
        from worker.engine import check_sync
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for beat in spec["beats"]:  # about 230 words, roughly 95 s
            beat["narration"] += " " + " ".join(["Bytes sit in memory one after another."] * 3)
        validate_spec(spec, "CPSC 213", "puzzle")
        rows = [{"durationSec": 9.0, "audioDurationSec": 8.5} for _ in range(10)]
        self.assertAlmostEqual(check_sync(rows), 91.5)
        with self.assertRaisesRegex(ValueError, "Measured duration"):
            check_sync([{"durationSec": 13.0, "audioDurationSec": 12.0} for _ in range(10)])

    def test_existing_cs_specs_unchanged(self):
        validate_spec(json.loads(EXAMPLE.read_text(encoding="utf-8")), "CPSC 213", "puzzle")
        for primitive in ("byte_row", "code_block"):
            self.assertIn(primitive, CHECKS)
        bad = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        bad["beats"][0]["visual"]["params"]["highlight"] = 7
        with self.assertRaisesRegex(ValueError, "byte_row: highlight is outside the data"):
            validate_spec(bad)

    def test_validate_visual(self):
        validate_visual({"primitive": "title_card", "params": {"text": "Hi"}})
        with self.assertRaisesRegex(ValueError, "code_block: highlight is outside the data"):
            validate_visual({"primitive": "code_block", "params": {"lines": ["a"], "highlight": 3}})
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "title_card", "params": {}})


if __name__ == "__main__":
    unittest.main()
