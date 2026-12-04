import copy
import json
import unittest
from types import SimpleNamespace

from worker.engine import apply_say_table, sentences
from worker.heteronyms import TABLE, choose_readings, has_readings, protect
from worker.pronounce import MISAKI_CHARS


def spoken(narration, readings):
    """What the voice is sent for each sentence of one beat, the way voice.synthesize builds it."""
    keys, out = iter(readings), []
    for sentence in sentences(narration):
        held, restore = protect(sentence, keys)
        out.append(restore(apply_say_table(held)))
    return out


class FakeChooser:
    """Answers each call with the next reply; records what it was asked."""
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.asked.append(json.loads(kwargs["messages"][1]["content"])["items"])
        reply = self.replies.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=reply if isinstance(reply, str) else json.dumps({"choices": reply})))])


def spec(*narrations):
    return {"beats": [{"segment": "concept", "narration": text} for text in narrations]}


class TableTests(unittest.TestCase):
    def test_every_reading_is_distinct_kokoro_phonemes_with_a_hint_and_example(self):
        for word, readings in TABLE.items():
            with self.subTest(word=word):
                self.assertGreaterEqual(len(readings), 2)
                sounds = [r["phonemes"] for r in readings.values()]
                self.assertEqual(len(set(sounds)), len(sounds), "two readings sound the same")
                for key, reading in readings.items():
                    self.assertRegex(key, r"^[a-z_]+$")
                    self.assertLessEqual(set(reading["phonemes"]), MISAKI_CHARS)
                    self.assertIn(word, reading["example"].lower().split())
                    self.assertTrue(reading["hint"])


class ChooseTests(unittest.TestCase):
    def test_each_listed_word_is_asked_about_in_its_sentence(self):
        script = spec("Close the file, then read it. Stay close.", "The reader closes the closet.", "Nothing here.")
        chooser = FakeChooser({"b0w0": "shut", "b0w1": "past", "b0w2": "near"})
        choose_readings(script, chooser)
        self.assertEqual(script["beats"][0]["readings"], ["close|shut", "read|past", "close|near"])
        self.assertNotIn("readings", script["beats"][1])  # reader, closes, closet: one reading each
        self.assertEqual(script["beats"][0]["narration"], "Close the file, then read it. Stay close.")
        asked = chooser.asked[0]
        self.assertEqual([item["sentence"] for item in asked],
                         ["«Close» the file, then read it.", "Close the file, then «read» it.", "Stay «close»."])
        self.assertEqual(asked[1]["options"], {key: r["hint"] for key, r in TABLE["read"].items()})

    def test_a_missing_or_invented_choice_is_asked_again(self):
        script = spec("Read the log, then close it.")
        chooser = FakeChooser({"b0w0": "past", "b0w1": "adjective"}, {"b0w1": "shut"})
        choose_readings(script, chooser)
        self.assertEqual(script["beats"][0]["readings"], ["read|past", "close|shut"])
        self.assertEqual(len(chooser.asked), 2)

    def test_no_answer_means_no_reel(self):  # the voice must never be left to guess
        chooser = FakeChooser("not json", {"b0w0": "reed"}, {})
        with self.assertRaisesRegex(ValueError, "Couldn't settle how to say read"):
            choose_readings(spec("Then read it."), chooser)

    def test_beats_that_already_have_readings_are_not_asked_again(self):  # a fix keeps its untouched beats
        script = spec("Read the log.", "Now use the value.")
        script["beats"][0]["readings"] = ["read|past"]
        chooser = FakeChooser({"b1w0": "verb"})
        choose_readings(script, chooser)
        self.assertEqual(len(chooser.asked[0]), 1)
        self.assertEqual(script["beats"][1]["readings"], ["use|verb"])
        choose_readings(script, FakeChooser())  # everything settled: no call at all

    def test_readings_that_no_longer_match_the_narration_are_redone(self):
        beat = {"narration": "Close it.", "readings": ["read|past"]}
        self.assertFalse(has_readings(beat))
        self.assertTrue(has_readings({"narration": "Close it.", "readings": ["close|shut"]}))
        self.assertTrue(has_readings({"narration": "Nothing to choose."}))


class VoiceTextTests(unittest.TestCase):
    def test_each_word_says_its_chosen_reading(self):
        self.assertEqual(spoken("Read the log. Now read it again and close it.", ["read|past", "read|now", "close|shut"]),
                         ["[Read](/ɹˈɛd/) the log.", "Now [read](/ɹˈid/) it again and [close](/klˈOz/) it."])

    def test_clean_up_rules_never_touch_the_held_word(self):  # units, letters and numbers run around it
        self.assertEqual(spoken("A minute 3 mm gap; use 2 m/s.", ["minute|tiny", "use|verb"]),
                         [f"A [minute](/{TABLE['minute']['tiny']['phonemes']}/) 3 millimeters gap; "
                          f"[use](/{TABLE['use']['verb']['phonemes']}/) 2 meters per second."])

    def test_an_older_reel_without_readings_is_spoken_as_written(self):
        self.assertEqual(spoken("Close the file.", []), ["Close the file."])
        self.assertEqual(spoken("Close the file.", ["read|now"]), ["Close the file."])  # a stray reading isn't forced


if __name__ == "__main__":
    unittest.main()
