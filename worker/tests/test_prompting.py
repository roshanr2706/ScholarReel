import json
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest import mock
from worker.fix import rewrite_spec
from worker.prompting import catalogue, family_for, filtered_schema, menu, shape_example
from worker.script import make_script
from worker.tests.test_fix import FIXES, StubClient

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"
CS_ONLY = {"byte_row", "code_block", "pipeline_grid", "cache_fsm"}


def setUpModule():
    # check_layout builds Manim objects; these tests cover prompting and retries, so it is stubbed here.
    global _layout_patches
    _layout_patches = [mock.patch("worker.script.check_layout"), mock.patch("worker.fix.check_layout"),
                       mock.patch("worker.script.relax_carries", return_value=[]),
                       mock.patch("worker.fix.relax_carries", return_value=[])]
    for patcher in _layout_patches:
        patcher.start()


def tearDownModule():
    for patcher in _layout_patches:
        patcher.stop()


class FamilyTests(unittest.TestCase):
    def test_family_mapping(self):
        self.assertEqual(family_for("BIOL 200"), "biology")
        self.assertEqual(family_for("PHYS 157"), "physics")
        self.assertEqual(family_for("chem 121"), "chemistry")
        self.assertEqual(family_for("CPSC 213"), "cs")
        self.assertEqual(family_for("XYZ 101", "Organic Chemistry"), "chemistry")
        self.assertEqual(family_for("ARTS 1", "Drawing"), "general")
        self.assertEqual(family_for("", ""), "general")

    def test_prefix_beats_keyword_and_longest_prefix_wins(self):
        self.assertEqual(family_for("BIOC 300", "Chemistry of life"), "biology")
        self.assertEqual(family_for("CSC 110", ""), "cs")

    def test_general_menu_is_everything_but_cs(self):
        self.assertTrue(menu("general"))
        self.assertFalse(CS_ONLY & set(menu("general")))
        self.assertIn("vector_field", menu("general"))


class PromptTests(unittest.TestCase):
    def test_filtered_schema_only_has_menu(self):
        visuals = filtered_schema(menu("physics"))["definitions"]["visual"]["oneOf"]
        consts = [v["properties"]["primitive"]["const"] for v in visuals]
        self.assertEqual(sorted(consts), sorted(menu("physics")))
        self.assertNotIn("byte_row", catalogue("PHYS 157"))
        self.assertIn('"vector_field"', catalogue("PHYS 157"))

    def test_shape_example_skips_title_card(self):
        self.assertEqual(shape_example(["title_card", "vector_field"])["primitive"], "vector_field")
        self.assertEqual(shape_example(["title_card"])["primitive"], "title_card")

    def test_broken_json_retry_quotes_where_it_breaks(self):  # the same broken reply came back three times
        good = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        text = json.dumps(good)
        cut = text.index('"beats": [') + len('"beats": [')
        broken = text[:cut] + "," + text[cut:]  # a stray comma, outside any string
        stub = StubClient([good])
        replies = [broken, json.dumps(good)]
        stub.create = lambda **kwargs: (stub.sent.append(kwargs["messages"][:]), SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(content=replies.pop(0)))]))[1]
        stub.chat.completions.create = stub.create
        make_script({"courseCode": "CPSC 213", "hookStyle": good["hookStyle"], "rawNotes": "x"}, client=stub)
        retry = stub.sent[1][-1]["content"]
        self.assertIn("invalid JSON:", retry)
        self.assertIn(f"at character {cut}", retry)
        self.assertIn(broken[cut - 40:cut + 1], retry)

    def test_too_long_errors_give_the_limit(self):
        from worker.engine import validate_spec
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][2]["visual"] = {"primitive": "term_card", "params": {"term": "x" * 61, "definition": "y"}}
        with self.assertRaisesRegex(ValueError, r"is too long \(61 characters; at most \d+\)"):
            validate_spec(spec, "CPSC 213", "puzzle")

    def test_script_prompt_uses_course_menu(self):
        stub = StubClient([json.loads(EXAMPLE.read_text(encoding="utf-8"))])
        make_script({"courseCode": "PHYS 157", "courseTitle": "Mechanics", "hookStyle": "puzzle", "rawNotes": "forces"}, client=stub)
        system = stub.sent[0][0]["content"]
        self.assertNotIn("byte_row", system)
        self.assertIn("vector_field", system)
        self.assertIn("claimed", system)
        self.assertRegex(system, "(?i)formulas in words")
        # DeepSeek's first drafts ran 209-249 words against a 175 cap; a per-beat budget keeps it in range.
        self.assertIn("20–30 words per beat", system)
        self.assertIn("170–220 spoken words, never more than 240", system)
        self.assertNotIn("rejected", system)
        self.assertIn('"carry"', system)
        self.assertIn("Don't start every beat fresh", system)
        self.assertIn("a plot never goes below", system)
        self.assertIn("never copy their numbers", system)
        shape = system.split("Shape example")[1]
        self.assertNotIn('"claimed"', shape)  # its narration never says the number, so it taught the wrong thing  # DeepSeek pasted the example's claimed 14.5 N onto its hook  # the layout check rejects every stack with a plot under it

    def test_rewrite_without_course_keeps_used_primitives(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        beat = spec["beats"][1]
        good = {"beats": [{"index": 1, "narration": beat["narration"], "visual": beat["visual"]}]}
        stub = StubClient([good])
        rewrite_spec(spec, FIXES, client=stub)
        prompt = stub.sent[0][0]["content"]
        self.assertIn('"byte_row"', prompt)
        self.assertNotIn('"cache_fsm"', prompt)

    def test_rewrite_keeps_old_beats_that_name_formulas(self):  # review: old reels must still regenerate
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["beats"][0]["narration"] += " Plants take in CO2 too."
        beat = spec["beats"][1]
        stub = StubClient([{"beats": [{"index": 1, "narration": beat["narration"], "visual": beat["visual"]}]}])
        result = rewrite_spec(spec, FIXES, client=stub)
        self.assertIn("CO2", result["beats"][0]["narration"])
        self.assertEqual(len(stub.sent), 1)

    def test_rewrite_with_course_uses_its_menu_plus_used(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        beat = spec["beats"][1]
        stub = StubClient([{"beats": [{"index": 1, "narration": beat["narration"], "visual": beat["visual"]}]}])
        rewrite_spec(spec, FIXES, client=stub, course=("PHYS 157", "Mechanics"))
        prompt = stub.sent[0][0]["content"]
        self.assertIn('"vector_field"', prompt)
        self.assertIn('"byte_row"', prompt)




class LoadReplyTests(unittest.TestCase):
    """DeepSeek's two slips at a beat boundary; 12 of 17 broken replies saved from live rounds were one of these."""
    def setUp(self):
        self.spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.text = json.dumps(self.spec)

    def test_unclosed_beat_before_the_next_is_closed(self):
        from worker.script import load_reply
        broken = self.text.replace('}, {"segment"', ', {"segment"', 2)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(broken)
        self.assertEqual(load_reply(broken), self.spec)

    def test_beat_closed_twice_at_the_end_is_mended(self):
        from worker.script import load_reply
        end = self.text.rindex("}]")
        broken = self.text[:end] + "}" + self.text[end:]
        self.assertEqual(load_reply(broken), self.spec)

    def test_other_breaks_raise_the_original_error(self):
        from worker.script import load_reply
        broken = self.text.replace('"beats": [', '"beats": [[', 1)
        with self.assertRaises(json.JSONDecodeError) as caught:
            load_reply(broken)
        with self.assertRaises(json.JSONDecodeError) as plain:
            json.loads(broken)
        self.assertEqual((caught.exception.msg, caught.exception.pos), (plain.exception.msg, plain.exception.pos))


if __name__ == "__main__":
    unittest.main()
