import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock
from worker import beatcache
from worker.beatcache import beat_key, cached, progress_filter, prune, render_version, store, video_graph
from worker.looks import LOOKS

MEMORY = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"


def rows_for(spec):
    rows = []
    for index, beat in enumerate(spec["beats"]):
        rows.append({"beatIndex": index, "segment": beat["segment"], "sentence": beat["narration"], "durationSec": 2.0,
                     "audioDurationSec": 1.8, "words": [{"word": "x", "start": 0.1, "end": 0.3}], "file": f"{index:03}.wav"})
    return rows


class KeyTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(MEMORY.read_text(encoding="utf-8"))
        self.spec["look"] = "night"
        self.rows = [rows_for(self.spec)[1]]

    def key(self, spec=None, rows=None, last=False):
        return beat_key(spec or self.spec, 1, rows or self.rows, last)

    def test_key_is_stable_and_sensitive(self):
        base = self.key()
        self.assertEqual(base, self.key(copy.deepcopy(self.spec), copy.deepcopy(self.rows)))
        changed = []
        spec = copy.deepcopy(self.spec); spec["beats"][1]["visual"]["params"]["highlight"] = 0; changed.append(self.key(spec))
        spec = copy.deepcopy(self.spec); spec["look"] = "paper"; changed.append(self.key(spec))
        spec = copy.deepcopy(self.spec); spec["title"] = "Other"; changed.append(self.key(spec))
        rows = copy.deepcopy(self.rows); rows[0]["durationSec"] = 2.1; changed.append(self.key(rows=rows))
        rows = copy.deepcopy(self.rows); rows[0]["words"][0]["start"] = 0.2; changed.append(self.key(rows=rows))
        changed.append(self.key(last=True))
        self.assertNotIn(base, changed)
        self.assertEqual(len(set(changed)), len(changed))

    def test_other_beats_and_audio_files_do_not_matter(self):
        spec = copy.deepcopy(self.spec)
        spec["beats"][0]["narration"] = "Something else entirely."
        rows = copy.deepcopy(self.rows)
        rows[0]["file"] = "999.wav"
        self.assertEqual(self.key(), self.key(spec, rows))

    def test_key_follows_what_the_beat_builds_on(self):
        spec = copy.deepcopy(self.spec)
        spec["beats"][2]["visual"] = copy.deepcopy(spec["beats"][1]["visual"])
        spec["beats"][2]["carry"] = "continue"
        base = beat_key(spec, 2, self.rows, False)
        changed = copy.deepcopy(spec)
        changed["beats"][1]["visual"]["params"] = {"text": "Something else"}
        self.assertNotEqual(base, beat_key(changed, 2, self.rows, False))
        unrelated = copy.deepcopy(spec); unrelated["beats"][0]["visual"]["params"]["highlight"] = 3
        self.assertEqual(base, beat_key(unrelated, 2, self.rows, False))

    def test_stack_key_follows_the_top_it_fades_out(self):  # final review: a fix to beat 0 left beat 2's clip stale
        spec = copy.deepcopy(self.spec)
        spec["beats"][1]["carry"] = "stack"
        spec["beats"][2]["carry"] = "stack"
        base = beat_key(spec, 2, self.rows, False)
        changed = copy.deepcopy(spec); changed["beats"][0]["visual"]["params"]["highlight"] = 3
        self.assertNotEqual(base, beat_key(changed, 2, self.rows, False))

    def test_fresh_key_ignores_previous_beat(self):
        spec = copy.deepcopy(self.spec)
        spec["beats"][1]["carry"] = "fresh"
        base = self.key(spec)
        changed = copy.deepcopy(spec); changed["beats"][0]["visual"]["params"]["highlight"] = 3
        self.assertEqual(base, self.key(changed))

    def test_key_changes_with_carry(self):
        spec = copy.deepcopy(self.spec)
        spec["beats"][1]["carry"] = "stack"
        self.assertNotEqual(self.key(), self.key(spec))

    def test_old_spec_without_look_is_night(self):
        spec = copy.deepcopy(self.spec)
        del spec["look"]
        self.assertEqual(self.key(), self.key(spec))

    def test_render_version_changes_with_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "render.py"
            source.write_text("A = 1\n")
            with mock.patch.object(beatcache, "RENDER_FILES", [source]):
                first = render_version()
                source.write_text("A = 2\n")
                self.assertNotEqual(first, render_version())


class StoreTests(unittest.TestCase):
    def test_cached_and_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "beats"
            self.assertIsNone(cached(cache, "k"))
            clip = Path(tmp) / "clip.mp4"
            clip.write_bytes(b"video")
            stored = store(cache, "k", clip)
            self.assertEqual(stored.read_bytes(), b"video")
            os.utime(stored, (1, 1))
            self.assertEqual(cached(cache, "k"), stored)
            self.assertGreater(stored.stat().st_mtime, 1000)  # a hit counts as a use

    def test_prune_age_then_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, now = Path(tmp), 100 * 86400
            ages = {"old.mp4": 40, "a.mp4": 3, "b.mp4": 2, "c.mp4": 1}
            for name, days in ages.items():
                path = cache / name
                path.write_bytes(b"x" * 100)
                os.utime(path, (now - days * 86400, now - days * 86400))
            removed = prune(cache, max_age_days=30, max_bytes=250, now=now)
            self.assertEqual([p.name for p in removed], ["old.mp4", "a.mp4"])
            self.assertEqual(sorted(p.name for p in cache.iterdir()), ["b.mp4", "c.mp4"])


class FilterTests(unittest.TestCase):
    def test_fade_goes_to_the_looks_background(self):  # review: paper reels faded cream to black
        graph = video_graph(56.8, LOOKS["paper"])
        self.assertIn("fade=t=out:st=56.8:d=1.5:color=0xF5F1E8[v]", graph)
        self.assertTrue(graph.startswith(progress_filter(56.8, LOOKS["paper"])))

    def test_progress_filter(self):
        text = progress_filter(60, LOOKS["night"])
        self.assertIn("x='min(84,84-912+912*t/60)'", text)
        self.assertIn("eval=frame", text)
        self.assertIn("0x080B10", text)
        self.assertIn("0x38BDF8", text)


if __name__ == "__main__":
    unittest.main()
