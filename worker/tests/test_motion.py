"""What moves, fades and stays between beats (Task 4 of the carry-over plan). A stub scene records animations."""
import importlib.util
import unittest
from unittest import mock

from worker.tests.test_place_screen import E, P1, fb_chain, spec_of

HAS_MANIM = importlib.util.find_spec("manim") is not None
BYTES_H0 = {"primitive": "byte_row", "params": {"bytes": ["01", "02", "03", "04"], "startAddress": 256, "highlight": 0}}
BYTES_H2 = {"primitive": "byte_row", "params": {"bytes": ["01", "02", "03", "04"], "startAddress": 256, "highlight": 2}}
PUNNETT = {"primitive": "punnett", "params": {"parent1": "Aa", "parent2": "Aa",
                                              "traits": {"dominant": "purple", "recessive": "white"}}}


class StubScene:
    def __init__(self):
        self.added, self.removed = [], []

    def add(self, *mobjects):
        self.added += mobjects

    def remove(self, *mobjects):
        self.removed += mobjects


def rows_naming(*words):
    """One 2-second sentence whose words (after the 0.5 s entrance) are spoken 0.3 s apart."""
    timed = [{"word": w, "start": 0.8 + 0.3 * k, "end": 1.0 + 0.3 * k} for k, w in enumerate(words)]
    return [{"sentence": " ".join(words) or "A sentence.", "durationSec": 2.0, "audioDurationSec": 1.8, "words": timed}]


def run_beat(spec, index, shown=None, words=()):
    from worker.render_spec import play_beat
    scene, anims = StubScene(), []
    end = play_beat(scene, spec, index, rows_naming(*words), lambda animations, seconds: anims.extend(animations), shown)
    return anims, end, scene


def key_of(animation):
    # FadeTransform animates a group of (old, new); the part it brings in is to_add_on_completion.
    return getattr(getattr(animation, "to_add_on_completion", None) or animation.mobject, "key", None)


@unittest.skipUnless(HAS_MANIM, "manim not installed")
class MotionTests(unittest.TestCase):
    def tearDown(self):
        from worker.looks import use_look
        use_look(None)

    def test_continue_does_not_refade_carried_parts(self):
        from manim import FadeIn
        from worker.render_spec import place_screen
        s = fb_chain(["gravity", "normal"], ["gravity", "normal", "friction"])
        anims, _, _ = run_beat(s, 1, shown=place_screen(s, 0), words=("friction",))
        self.assertFalse([a for a in anims if isinstance(a, FadeIn) and key_of(a) in ("gravity", "normal")])
        self.assertTrue([a for a in anims if isinstance(a, FadeIn) and key_of(a) == "friction"])

    def test_dropped_part_fades_out(self):
        from manim import FadeOut
        from worker.render_spec import place_screen
        s = fb_chain(["gravity", "normal", "friction"], ["gravity", "normal"])
        anims, _, _ = run_beat(s, 1, shown=place_screen(s, 0))
        self.assertEqual([key_of(a) for a in anims if isinstance(a, FadeOut)], ["friction"])

    def test_duplicate_labels_pair_in_order(self):  # Review Focus 3
        from manim import FadeIn, FadeOut
        from worker.render_spec import place_screen
        s = spec_of((PUNNETT, None), (PUNNETT, "continue"))
        anims, _, _ = run_beat(s, 1, shown=place_screen(s, 0))
        self.assertFalse([a for a in anims if isinstance(a, (FadeIn, FadeOut))])

    def test_partless_continue_morphs(self):  # Review Focus 4
        from manim import FadeIn, Transform
        from worker.render_spec import place_screen
        s = spec_of((BYTES_H0, None), (BYTES_H2, "continue"))
        anims, _, _ = run_beat(s, 1, shown=place_screen(s, 0))
        self.assertTrue(anims and isinstance(anims[0], Transform))
        self.assertFalse([a for a in anims if isinstance(a, FadeIn)])

    def test_stack_moves_previous_to_top(self):
        import numpy as np
        from manim import Transform
        from worker.render_spec import place_screen
        s = spec_of((E, None), (P1, "stack"))
        shown = place_screen(s, 0)
        anims, end, _ = run_beat(s, 1, shown=shown)
        moved = [a for a in anims if isinstance(a, Transform) and a.mobject is shown.current]
        self.assertEqual(len(moved), 1)
        self.assertTrue(np.allclose(end.top.get_center(), place_screen(s, 1).top.get_center(), atol=1e-3))

    def test_stack_enters_after_the_move(self):  # a live reel showed old and new text colliding mid-move
        from manim import Transform
        from worker.render_spec import place_screen, play_beat
        s = spec_of((E, None), (P1, "stack"))
        shown, calls = place_screen(s, 0), []
        end = play_beat(StubScene(), s, 1, rows_naming(), lambda animations, seconds: calls.append(list(animations)),
                        shown)
        move = next(i for i, call in enumerate(calls)
                    if any(isinstance(a, Transform) and a.mobject is shown.current for a in call))
        entering = [i for i, call in enumerate(calls) if any(a.mobject is end.current for a in call)]
        self.assertTrue(entering)
        self.assertGreater(min(entering), move)

    def test_short_stack_beat_is_frame_exact(self):  # final review: 31 frames for a 1.0 s beat at 30 fps
        from manim import config
        from worker.render_spec import frames, place_screen, play_beat
        term = {"primitive": "term_card", "params": {"term": "Normal force", "definition": "The push of a surface."}}
        from worker.prompting import EXAMPLES
        s = spec_of((term, None), (EXAMPLES["equation"]["visual"], "stack"))  # four unnamed lines, spread evenly
        rows = [{"sentence": "A sentence.", "durationSec": 1.0, "audioDurationSec": 0.9, "words": []}]
        spent = []
        play_beat(StubScene(), s, 1, rows, lambda animations, seconds: spent.append(round(seconds * config.frame_rate)),
                  place_screen(s, 0))
        self.assertEqual(sum(spent), frames(1.0))

    def test_changed_label_cross_fades(self):  # a live reel morphed "net 24.5 N" glyph by glyph into "net 16 N"
        from manim import FadeTransform, ReplacementTransform
        from worker.render_spec import place_screen
        s = fb_chain(["gravity 10", "normal 10"], ["gravity 20", "normal 10"])
        anims, _, _ = run_beat(s, 1, shown=place_screen(s, 0))
        by_key = {key_of(a): a for a in anims if key_of(a) in ("gravity", "normal")}
        self.assertIsInstance(by_key["gravity"], FadeTransform)
        self.assertIsInstance(by_key["normal"], ReplacementTransform)

    def test_old_top_leaves_before_the_move(self):  # a live reel faded the old top out where the next one landed
        from manim import FadeOut, Transform, config
        from worker.render_spec import frames, place_screen, play_beat
        term = {"primitive": "term_card", "params": {"term": "Normal force", "definition": "The push of a surface."}}
        s = spec_of((term, None), (E, "stack"), (P1, "stack"))
        shown, calls = place_screen(s, 1), []

        def advance(animations, seconds):
            calls.append((list(animations), round(seconds * config.frame_rate)))
        play_beat(StubScene(), s, 2, rows_naming(), advance, shown)
        leave = next(i for i, (call, _) in enumerate(calls) if any(isinstance(a, FadeOut) and a.mobject is shown.top
                                                                   for a in call))
        move = next(i for i, (call, _) in enumerate(calls)
                    if any(isinstance(a, Transform) and a.mobject is shown.current for a in call))
        self.assertLess(leave, move)
        self.assertEqual(sum(n for _, n in calls), frames(2.0))

    def test_fresh_clears_what_was_shown(self):
        from worker.render_spec import place_screen
        s = spec_of((E, None), (P1, "fresh"))
        shown = place_screen(s, 0)
        _, _, scene = run_beat(s, 1, shown=shown)
        self.assertIn(shown.current, scene.removed)

    def test_spec_scene_keeps_carried_body(self):  # Review Focus 5
        from worker import render_spec
        from worker.render_spec import Screen, SpecScene
        s = fb_chain(["gravity"], ["gravity", "normal"])
        timings = [{"beatIndex": i, "sentence": "A sentence.", "durationSec": 2.0, "audioDurationSec": 1.8, "words": []}
                   for i in range(2)]
        first, second = Screen("top0", "current0", "caption0"), Screen(None, "current1", "caption1")
        calls = []

        def fake_play_beat(scene, spec, index, rows, advance, shown=None):
            calls.append((index, shown))
            return [first, second][index]

        fake = mock.MagicMock()
        fake.spec, fake.timings, fake.mobjects = s, timings, []
        with mock.patch.object(render_spec, "play_beat", side_effect=fake_play_beat):
            SpecScene.construct(fake)
        self.assertEqual(calls, [(0, None), (1, first)])
        removed = [m for call in fake.remove.call_args_list for m in call.args]
        self.assertNotIn("current0", removed)
        self.assertIn("caption0", removed)


if __name__ == "__main__":
    unittest.main()
