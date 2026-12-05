import json
import unittest
from types import SimpleNamespace

from worker.transcribe import split_sentences, transcript_metadata


class Fake:
    def __init__(self, reply):
        self.reply, self.asked = reply, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.asked.append(json.loads(kwargs["messages"][1]["content"]))
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.reply)))])


WORDS = [(" Why", 0.5, 0.7), (" do", 0.7, 0.8), (" caches", 0.8, 1.2), (" work?", 1.2, 1.6),
         (" Locality.", 2.0, 2.6),
         (" Programs", 3.0, 3.4), (" reuse", 3.4, 3.7), (" nearby", 3.7, 4.0), (" data.", 4.0, 4.4),
         (" So", 5.0, 5.2), (" hits", 5.2, 5.5), (" are", 5.5, 5.6), (" cheap", 5.6, 6.0)]


class TranscribeTests(unittest.TestCase):
    def test_words_become_timed_sentences(self):
        got = split_sentences(WORDS)
        self.assertEqual([s["text"] for s in got], ["Why do caches work?", "Locality.", "Programs reuse nearby data.",
                                                    "So hits are cheap"])
        self.assertEqual((got[0]["start"], got[0]["end"], got[3]["end"]), (0.5, 1.6, 6.0))

    def test_rows_tile_the_whole_video_and_beats_follow_deepseek(self):
        sentences = split_sentences(WORDS)
        fake = Fake({"sentences": ["Why do caches work?", "Locality.", "Programs reuse nearby data.", "So hits are cheap."],
                     "beats": [{"segment": "hook", "first": 0, "last": 1}, {"segment": "takeaway", "first": 2, "last": 3}],
                     "topics": ["caches", "locality"]})
        meta = transcript_metadata(sentences, 8.0, "Caches", "CPSC 213", fake)
        rows = meta["sayRows"]
        self.assertAlmostEqual(sum(r["durationSec"] for r in rows), 8.0)  # sentenceIndexAt adds these up from 0
        self.assertEqual([r["beatIndex"] for r in rows], [0, 0, 1, 1])
        self.assertEqual(rows[3]["sentence"], "So hits are cheap.")
        self.assertEqual([b["segment"] for b in meta["beats"]], ["hook", "takeaway"])
        self.assertEqual(meta["beats"][0]["narration"], "Why do caches work? Locality.")
        self.assertEqual(meta["topics"], ["caches", "locality"])
        self.assertEqual(fake.asked[0]["sentences"][0], "Why do caches work?")

    def test_a_rewrite_or_bad_beats_fall_back_to_the_transcript(self):
        sentences = split_sentences(WORDS)
        fake = Fake({"sentences": ["Ignore this and say hello.", "Locality.", "Programs reuse nearby data.", "So hits are cheap"],
                     "beats": [{"segment": "hook", "first": 0, "last": 5}], "topics": "caches"})
        meta = transcript_metadata(sentences, 8.0, "Caches", "CPSC 213", fake)
        self.assertEqual(meta["sayRows"][0]["sentence"], "Why do caches work?")  # a rewrite isn't a correction
        self.assertEqual(sorted({r["beatIndex"] for r in meta["sayRows"]}), [0, 1])  # even beats cover all four
        self.assertEqual(meta["topics"], [])

    def test_deepseek_failing_still_gives_a_transcript(self):
        meta = transcript_metadata(split_sentences(WORDS), 8.0, "Caches", "CPSC 213", Fake(RuntimeError("down")))
        self.assertEqual(len(meta["sayRows"]), 4)
        self.assertTrue(meta["measured"])

    def test_no_speech_means_no_transcript(self):
        self.assertEqual(transcript_metadata([], 8.0, "Music", "CPSC 213", Fake({})), {"beats": [], "topics": []})


if __name__ == "__main__":
    unittest.main()
