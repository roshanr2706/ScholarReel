import unittest
from worker.carry import CARRIES, carry_problems, chain, depends_on, resolve_carry, screen_at, screen_before

P1 = {"x": 1}
P2 = {"x": 2}
E = {"formula": "newton_second"}
C = {"rows": 2}
F = {"forces": 1}


def spec_of(*beats):
    """beats: (primitive, params, carry or None). Carry functions only read visuals and carry."""
    out = []
    for primitive, params, carry in beats:
        beat = {"segment": "concept", "narration": "A sentence.", "visual": {"primitive": primitive, "params": params}}
        if carry is not None:
            beat["carry"] = carry
        out.append(beat)
    return {"beats": out}


class CarryTests(unittest.TestCase):
    def test_carries(self):
        self.assertEqual(CARRIES, ("continue", "stack", "fresh"))

    def test_missing_carry_continues_only_identical_visuals(self):
        s = spec_of(("plot", P1, None), ("plot", P1, None), ("plot", P2, None))
        self.assertEqual(resolve_carry(s), ["fresh", "continue", "fresh"])

    def test_beat_zero_is_always_fresh(self):
        self.assertEqual(resolve_carry(spec_of(("plot", P1, "stack")))[0], "fresh")
        self.assertEqual(carry_problems(spec_of(("plot", P1, "continue"))), [])

    def test_stack_rolls(self):  # Review Focus 1
        s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("compare", C, "stack"))
        self.assertEqual(screen_at(s, 0), (None, 0))
        self.assertEqual(screen_at(s, 1), (0, 1))
        self.assertEqual(screen_at(s, 2), (1, 2))

    def test_continue_keeps_top(self):
        s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("plot", P2, "continue"))
        self.assertEqual(screen_at(s, 2), (0, 2))
        self.assertEqual(screen_before(s, 2), (0, 1))
        self.assertEqual(screen_before(s, 0), (None, None))

    def test_fresh_clears_top(self):
        s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("compare", C, "fresh"))
        self.assertEqual(screen_at(s, 2), (None, 2))

    def test_depends_on(self):
        s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("plot", P2, "continue"), ("compare", C, "fresh"))
        self.assertEqual(chain(s, 1), [1, 2])
        self.assertEqual(chain(s, 2), [1, 2])
        self.assertEqual(chain(s, 0), [0])
        self.assertEqual(depends_on(s, 2), [0, 1, 2])
        self.assertEqual(depends_on(s, 1), [0, 1, 2])
        self.assertEqual(depends_on(s, 3), [3])

    def test_continue_needs_same_type(self):
        s = spec_of(("free_body", F, None), ("plot", P1, "continue"))
        self.assertEqual(carry_problems(s), ['beat 1: carry "continue" needs the same visual type as beat 0 '
                                             '(free_body), not plot; continue only changes the picture of the '
                                             'beat right before, so use "stack" or "fresh"'])
        self.assertEqual(carry_problems(spec_of(("free_body", F, None), ("plot", P1, "stack"))), [])


if __name__ == "__main__":
    unittest.main()
