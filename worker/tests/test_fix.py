import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock
from worker.fix import rewrite_spec

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"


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


class StubClient:
    """Returns canned JSON replies in order and records the messages it was sent."""
    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.sent.append(copy.deepcopy(kwargs["messages"]))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)))])


FIXES = [{"action": "clarify", "change": "Say which byte is the low one.", "beats": [1],
          "reports": [{"kind": "confusing", "sentence": "Little endian storage puts the least significant byte first.",
                       "note": "Which byte is low?", "reply": "Low means least significant."}]}]


class RewriteTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        beat = self.spec["beats"][1]
        self.new_narration = beat["narration"].replace("least significant byte first.", "least significant byte, the low one, first.")
        self.good = {"beats": [{"index": 1, "narration": self.new_narration, "visual": beat["visual"]}]}

    def test_only_listed_beats_change(self):
        result = rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(result["beats"][1]["narration"], self.new_narration)
        self.assertEqual(result["beats"][1]["segment"], self.spec["beats"][1]["segment"])
        for index in (0, 2, 3):
            self.assertEqual(result["beats"][index], self.spec["beats"][index])
        for key in ("series", "episode", "total", "title", "hookStyle", "topics"):
            self.assertEqual(result[key], self.spec[key])

    def test_layout_is_checked_only_on_rewritten_beats(self):  # review: an untouched old beat could fail every retry
        from worker import fix
        rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(fix.check_layout.call_args.kwargs.get("beats"), [1])

    def test_rewrite_keeps_carry_when_model_omits_it(self):
        self.spec["beats"][1]["carry"] = "stack"
        result = rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(result["beats"][1]["carry"], "stack")

    def test_rewrite_can_set_carry(self):
        self.good["beats"][0]["carry"] = "stack"
        result = rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(result["beats"][1]["carry"], "stack")

    def test_untouched_continue_downgrades_when_previous_type_changes(self):
        title = {"primitive": "title_card", "params": {"text": "Little endian"}}
        self.spec["beats"][1]["visual"] = title
        self.spec["beats"][2]["visual"] = copy.deepcopy(title)
        self.spec["beats"][2]["carry"] = "continue"
        fixes = [dict(FIXES[0], beats=[1])]
        bytes_visual = self.spec["beats"][0]["visual"]
        reply = {"beats": [{"index": 1, "narration": self.new_narration, "visual": bytes_visual}]}
        result = rewrite_spec(self.spec, fixes, client=StubClient([reply]))
        self.assertEqual(result["beats"][2]["carry"], "fresh")

    def test_layout_checks_beats_that_build_on_rewritten_ones(self):
        from worker import fix
        self.spec["beats"][2]["visual"] = copy.deepcopy(self.spec["beats"][1]["visual"])
        self.spec["beats"][2]["carry"] = "continue"
        rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(fix.check_layout.call_args.kwargs.get("beats"), [1, 2])

    def test_rewrite_prompt_offers_carry(self):
        from worker.fix import REWRITE_PROMPT
        self.assertIn('"carry"', REWRITE_PROMPT)

    def test_rewrite_keeps_the_reels_look(self):
        from worker import fix
        self.spec["look"] = "chalk"
        result = rewrite_spec(self.spec, FIXES, client=StubClient([self.good]))
        self.assertEqual(result["look"], "chalk")
        self.assertEqual(fix.check_layout.call_args[0][1], "chalk")

    def test_extra_or_missing_beats_retry_then_fail(self):
        wrong = {"beats": [{"index": 0, "narration": "Changed.", "visual": self.spec["beats"][0]["visual"]}]}
        client = StubClient([wrong])
        with self.assertRaises(ValueError):
            rewrite_spec(self.spec, FIXES, client=client)
        self.assertEqual(len(client.sent), 3)

    def test_retry_recovers(self):
        wrong = {"beats": []}
        result = rewrite_spec(self.spec, FIXES, client=StubClient([wrong, self.good]))
        self.assertEqual(result["beats"][1]["narration"], self.new_narration)

    def test_out_of_range_beats_fail_before_calling(self):
        client = StubClient([self.good])
        with self.assertRaises(ValueError):
            rewrite_spec(self.spec, [{**FIXES[0], "beats": [9]}], client=client)
        self.assertEqual(client.sent, [])

    def test_prompt_marks_reports_untrusted(self):
        client = StubClient([self.good])
        rewrite_spec(self.spec, FIXES, client=client)
        system, user = client.sent[0][0]["content"], client.sent[0][1]["content"]
        self.assertRegex(system, "(?i)untrusted")
        self.assertIn("Low means least significant.", user)


if __name__ == "__main__":
    unittest.main()
