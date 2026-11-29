"""Real Manim + ffmpeg: per-beat clips join into a reel as long as its timings, and a second run reuses every clip."""
import importlib.util
import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import unittest
from unittest import mock
from worker.prompting import EXAMPLES

HAS_TOOLS = importlib.util.find_spec("manim") is not None and shutil.which("ffmpeg") is not None


def _silence(path, seconds):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds),
                    "-c:a", "pcm_s16le", str(path)], check=True)


@unittest.skipUnless(HAS_TOOLS, "manim and ffmpeg needed")
class BeatRenderTests(unittest.TestCase):
    def test_beat_clips_concat_to_timings(self):
        self._concat({"segment": "hook", "narration": "First.", "visual": EXAMPLES["term_card"]["visual"]},
                     {"segment": "concept", "narration": "Second.", "visual": EXAMPLES["free_body"]["visual"]},
                     {"segment": "takeaway", "narration": "Third.", "visual": EXAMPLES["punnett"]["visual"]})

    def test_carry_clips_concat_to_timings(self):
        import copy
        more = copy.deepcopy(EXAMPLES["free_body"]["visual"])
        more["params"]["forces"] = more["params"]["forces"][:2]
        self._concat({"segment": "hook", "narration": "First.", "visual": more},
                     {"segment": "concept", "narration": "Second.", "visual": EXAMPLES["free_body"]["visual"],
                      "carry": "continue"},
                     {"segment": "takeaway", "narration": "Third.", "visual": EXAMPLES["punnett"]["visual"],
                      "carry": "stack"})

    def _concat(self, *beats):
        from worker import pipeline
        from worker.engine import FADE_SEC
        spec = {"series": "Forces", "episode": 1, "total": 1, "title": "Three beats", "hookStyle": "puzzle",
                "topics": ["forces"], "look": "paper", "beats": list(beats)}
        seconds = [2.0, 2.0, 3.0]
        timings = [{"beatIndex": i, "segment": b["segment"], "sentence": b["narration"], "audioDurationSec": s - 0.2,
                    "durationSec": s, "pacing": s / (s - 0.2), "file": f"{i:03}.wav", "words": []}
                   for i, (b, s) in enumerate(zip(spec["beats"], seconds))]
        total = sum(seconds) + FADE_SEC

        def short_reel_sync(rows, rendered=None):  # the real check also demands 45–80 s; this reel is 8.5 s
            expected = sum(row["durationSec"] for row in rows) + FADE_SEC
            if rendered is not None and abs(expected - rendered) > 0.2:
                raise ValueError(f"drift {abs(expected - rendered):.3f}s")
            return expected

        manim_calls = []
        real_run = pipeline.run

        def spy(command, stop, *args, **kwargs):
            if "manim" in command:
                manim_calls.append(command)
            return real_run(command, stop, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline, "check_sync", side_effect=short_reel_sync), \
                mock.patch.object(pipeline, "run", side_effect=spy):
            for video in ("a", "b"):
                work = Path(tmp) / "work" / video
                work.mkdir(parents=True)
                for row in timings:
                    _silence(work / row["file"], row["durationSec"])
            for sub in ("source", "media"):
                (Path(tmp) / sub).mkdir()
            stop = threading.Event()
            pipeline.render_and_mux({"courseCode": "PHYS 157"}, spec, timings, "a", tmp, lambda stage: None, stop)
            self.assertEqual(len(manim_calls), 1)
            final = Path(tmp) / "media" / "a.mp4"
            self.assertAlmostEqual(pipeline.duration_of(final, stop), total, delta=1 / 30 + 0.03)
            pipeline.render_and_mux({"courseCode": "PHYS 157"}, spec, timings, "b", tmp, lambda stage: None, stop)
            self.assertEqual(len(manim_calls), 1, "the second render should reuse every cached clip")
            self.assertAlmostEqual(pipeline.duration_of(Path(tmp) / "media" / "b.mp4", stop), total, delta=1 / 30 + 0.03)
            self.assertEqual(len(list((Path(tmp) / "cache" / "beats").glob("*.mp4"))), 3)


if __name__ == "__main__":
    unittest.main()
