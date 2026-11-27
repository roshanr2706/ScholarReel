import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from worker.engine import validate_spec
from worker.looks import LOOKS, contrast, look, pick_look, use_look

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "memory.spec.json"


class LookTests(unittest.TestCase):
    def tearDown(self):
        use_look(None)

    def test_every_look_is_readable(self):
        for name, item in LOOKS.items():
            with self.subTest(look=name):
                self.assertGreaterEqual(contrast(item.ink, item.bg), 4.5)
                self.assertGreaterEqual(contrast(item.muted, item.bg), 4.5)
                for color in (item.accent, *item.curves):
                    self.assertGreaterEqual(contrast(color, item.bg), 3, color)

    def test_pick_is_stable_per_series(self):
        self.assertEqual(pick_look("Forces"), pick_look("  forces "))
        picks = {pick_look(f"S{i}") for i in range(40)}
        self.assertTrue(picks <= set(LOOKS))
        self.assertGreaterEqual(len(picks), 3)

    def test_unknown_look_falls_back(self):
        self.assertEqual(use_look("nope").name, "night")
        self.assertEqual(use_look(None).name, "night")
        self.assertEqual(use_look("paper").name, "paper")
        self.assertEqual(look().name, "paper")

    def test_model_cannot_set_look(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["look"] = "bold"
        self.assertNotIn("look", validate_spec(spec))


class PipelineLookTests(unittest.TestCase):
    def _generate(self, spec):
        from worker import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            job = {"courseCode": "CPSC 213", "hookStyle": spec["hookStyle"], "voice": "af_heart"}
            with mock.patch("worker.pipeline.render_and_mux", side_effect=lambda job, s, *a: s), \
                    mock.patch("worker.voice.synthesize", return_value=[]), \
                    mock.patch("worker.queue.connect"):
                return pipeline.generate(job, "vid", tmp, lambda stage: None, None, spec=spec)

    def test_pipeline_adds_look(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(self._generate(spec)["look"], pick_look(spec["series"]))

    def test_pipeline_keeps_a_stored_look(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["look"] = "chalk"
        self.assertEqual(self._generate(spec)["look"], "chalk")


if __name__ == "__main__":
    unittest.main()
