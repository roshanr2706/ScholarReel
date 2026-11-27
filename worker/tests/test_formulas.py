import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.formulas import FORMULAS, solve


def g(symbol, value, unit):
    return {"symbol": symbol, "value": value, "unit": unit}


def equation(formula, given, **extra):
    return {"primitive": "equation", "params": {"formula": formula, "given": given, **extra}}


class SolveTests(unittest.TestCase):
    def test_solves_each_unknown(self):
        self.assertEqual(solve("ohms_law", [g("I", 2, "A"), g("R", 3, "Ω")]), ("V", 6.0, "V"))
        self.assertEqual(solve("ohms_law", [g("V", 6, "V"), g("R", 3, "Ω")]), ("I", 2.0, "A"))
        self.assertEqual(solve("newton_second", [g("F", 10, "N"), g("a", 2, "m/s^2")]), ("m", 5.0, "kg"))
        self.assertEqual(solve("kinematics_v", [g("v0", 3, "m/s"), g("a", 2, "m/s^2"), g("t", 4, "s")]), ("v", 11.0, "m/s"))
        self.assertEqual(solve("kinematics_v", [g("v", 11, "m/s"), g("v0", 3, "m/s"), g("a", 2, "m/s^2")]), ("t", 4.0, "s"))
        symbol, value, unit = solve("kinetic_energy", [g("KE", 50, "J"), g("m", 4, "kg")])
        self.assertEqual((symbol, unit), ("v", "m/s"))
        self.assertAlmostEqual(value, 5.0)
        self.assertAlmostEqual(solve("ideal_gas", [g("V", 22.4, "L"), g("n", 1, "mol"), g("T", 273, "K")])[1], 1.0, places=2)

    def test_wrong_unit_and_shape(self):
        with self.assertRaisesRegex(ValueError, "equation: P must be in atm, got kPa"):
            solve("ideal_gas", [g("P", 101, "kPa"), g("n", 1, "mol"), g("T", 273, "K")])
        with self.assertRaisesRegex(ValueError, "equation: ohms_law needs all but one of V, I, R"):
            solve("ohms_law", [g("I", 2, "A")])
        with self.assertRaisesRegex(ValueError, "needs all but one"):
            solve("ohms_law", [g("I", 2, "A"), g("R", 3, "Ω"), g("V", 6, "V")])
        with self.assertRaisesRegex(ValueError, "equation: I would divide by zero"):
            solve("ohms_law", [g("V", 6, "V"), g("R", 0, "Ω")])
        with self.assertRaisesRegex(ValueError, "equation: no real v solves this"):
            solve("kinetic_energy", [g("KE", -50, "J"), g("m", 4, "kg")])
        with self.assertRaisesRegex(ValueError, "equation: ohms_law has no symbol Q"):
            solve("ohms_law", [g("Q", 1, "A"), g("R", 3, "Ω")])
        with self.assertRaisesRegex(ValueError, "equation: unknown formula"):
            solve("nope", [])

    def test_superscript_units_match(self):  # DeepSeek wrote "m/s²" and lost a retry to it
        self.assertEqual(solve("newton_second", [{"symbol": "m", "value": 5, "unit": "kg"},
                                                 {"symbol": "a", "value": 3.2, "unit": "m/s²"}]), ("F", 16.0, "N"))
        with self.assertRaisesRegex(ValueError, "a must be in m/s\\^2"):
            solve("newton_second", [{"symbol": "m", "value": 5, "unit": "kg"}, {"symbol": "a", "value": 3, "unit": "m/s³"}])

    def test_overflow_becomes_a_validation_error(self):
        with self.assertRaisesRegex(ValueError, "equation: KE is too large to compute"):
            solve("kinetic_energy", [g("m", 4, "kg"), g("v", 1e200, "m/s")])

    def test_every_formula_has_display_and_units(self):
        for formula in FORMULAS.values():
            self.assertTrue(formula["display"])
            self.assertGreaterEqual(len(formula["symbols"]), 3)


class EquationVisualTests(unittest.TestCase):
    def test_plain_expression_still_works(self):
        validate_visual({"primitive": "equation", "params": {"expression": "E = mc²"}})

    def test_needs_expression_or_formula(self):
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "equation", "params": {"label": "nothing"}})

    def test_formula_without_given_is_a_validation_error(self):  # review: was a KeyError that skipped the retries
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "equation", "params": {"expression": "F = m·a", "formula": "newton_second"}})

    def test_equation_claim_goes_through_check_beat(self):
        visual = equation("ohms_law", [g("I", 2, "A"), g("R", 3, "Ω")], claimed=5)
        with self.assertRaisesRegex(ValueError, "beat 0: equation claimed V 5 V, computed 6 V"):
            check_beat(0, {"segment": "walkthrough", "narration": "That gives five volts.", "visual": visual})
        visual["params"]["claimed"] = 6
        check_beat(0, {"segment": "walkthrough", "narration": "Two amps through three ohms gives six volts.", "visual": visual})

    def test_formula_errors_surface_in_validation(self):
        with self.assertRaisesRegex(ValueError, "P must be in atm"):
            validate_visual(equation("ideal_gas", [g("P", 101, "kPa"), g("n", 1, "mol"), g("T", 273, "K")]))


class CardTests(unittest.TestCase):
    def test_term_card(self):
        validate_visual({"primitive": "term_card", "params": {"term": "Osmosis", "definition": "Water moving across a membrane."}})
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "term_card", "params": {"term": "x" * 41, "definition": "too long a term"}})

    def test_compare_row_width(self):
        columns = [{"heading": "Mitosis"}, {"heading": "Meiosis"}]
        validate_visual({"primitive": "compare", "params": {"columns": columns, "rows": [{"cells": ["2 cells", "4 cells"]}]}})
        with self.assertRaisesRegex(ValueError, "compare: row 0 has 1 cells for 2 columns"):
            validate_visual({"primitive": "compare", "params": {"columns": columns, "rows": [{"cells": ["2 cells"]}]}})


if __name__ == "__main__":
    unittest.main()
