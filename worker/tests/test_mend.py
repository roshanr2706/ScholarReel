import json
import unittest
from types import SimpleNamespace

from worker.mend import long_visual_text, prune_extras, shorten_visual_text


class Fake:
    def __init__(self, *replies):
        self.replies, self.asked, self.followups = list(replies), [], []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.asked.append(json.loads(kwargs["messages"][1]["content"])["items"])
        if len(kwargs["messages"]) > 2:
            self.followups.append(kwargs["messages"][-1]["content"])
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"texts": reply})))])


def flow(*labels):
    return {"primitive": "flow", "params": {"layout": "chain", "nodes": [{"id": f"n{i}", "label": label}
                                                                       for i, label in enumerate(labels)],
                                            "edges": [{"from": "n0", "to": "n1"}]}}


def spec(visual, narration="A long enough sentence about the thing on screen."):
    return {"series": "S", "episode": 1, "total": 1, "title": "T", "hookStyle": "puzzle", "topics": ["x"],
            "beats": [{"segment": "hook", "narration": narration, "visual": visual}]}


class PruneTests(unittest.TestCase):
    def test_fields_the_schema_lacks_are_dropped(self):  # live rounds: "claimed" and "label" cost whole retries
        script = spec(flow("Open", "Read"))
        script["beats"][0]["visual"]["params"]["claimed"] = 3
        script["beats"][0]["visual"]["params"]["nodes"][0]["colour"] = "red"
        script["beats"][0]["mood"] = "calm"
        script["extra"] = 1
        prune_extras(script)
        self.assertNotIn("claimed", script["beats"][0]["visual"]["params"])
        self.assertEqual(script["beats"][0]["visual"]["params"]["nodes"][0], {"id": "n0", "label": "Open"})
        self.assertNotIn("mood", script["beats"][0])
        self.assertNotIn("extra", script)
        self.assertEqual(script["beats"][0]["visual"]["params"]["layout"], "chain")

    def test_an_unknown_primitive_is_left_for_validation_to_name(self):
        script = spec({"primitive": "hologram", "params": {"x": 1}})
        prune_extras(script)
        self.assertEqual(script["beats"][0]["visual"], {"primitive": "hologram", "params": {"x": 1}})


class ShortenTests(unittest.TestCase):
    LONG = "Affected daughter, unaffected father, so it is recessive"

    def test_long_visual_text_is_shortened_in_one_small_call(self):
        script = spec(flow(self.LONG, "Read"))
        fake = Fake({"t0": [self.LONG[:40], "Girl affected, dad not: recessive", "Recessive"]})
        shorten_visual_text(script, fake)
        self.assertEqual(script["beats"][0]["visual"]["params"]["nodes"][0]["label"], "Girl affected, dad not: recessive")
        self.assertEqual(fake.asked[0], [{"id": "t0", "text": self.LONG, "max": 34, "visual": "flow",
                                         "field": "params/nodes/0/label"}])
        self.assertEqual(long_visual_text(script), [])

    def test_a_reply_still_too_long_is_asked_again(self):  # the model can't count; the worker does
        script = spec(flow(self.LONG, "Read"))
        fake = Fake({"t0": ["Affected daughter with an unaffected father", "An affected daughter, unaffected dad!"]},
                    {"t0": ["Recessive: girl hit, dad not"]})
        shorten_visual_text(script, fake)
        self.assertEqual(script["beats"][0]["visual"]["params"]["nodes"][0]["label"], "Recessive: girl hit, dad not")
        self.assertEqual(len(fake.asked), 2)
        # the re-ask quotes the shortest attempt and its count, so the model sees how far off it is
        self.assertIn('"An affected daughter, unaffected dad!" is 37 characters, at most 34', fake.followups[0])

    def test_failure_leaves_the_text_for_validation_to_report(self):
        script = spec(flow(self.LONG, "Read"))
        shorten_visual_text(script, Fake(RuntimeError("network")))
        self.assertEqual(script["beats"][0]["visual"]["params"]["nodes"][0]["label"], self.LONG)

    def test_narration_and_fitting_text_are_never_sent(self):
        script = spec(flow("Open", "Read"), narration="word " * 200)
        fake = Fake()
        shorten_visual_text(script, fake)
        self.assertEqual(fake.asked, [])


if __name__ == "__main__":
    unittest.main()
