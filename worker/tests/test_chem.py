from collections import Counter
import unittest
from worker.chem import ELEMENTS, Species, check_balance, formula_segments, looks_like_formula, parse_formula


class FormulaTests(unittest.TestCase):
    def test_parses_groups_charge_state(self):
        s = parse_formula("Ca(OH)2(aq)")
        self.assertEqual(dict(s.atoms), {"Ca": 1, "O": 2, "H": 2})
        self.assertEqual((s.charge, s.state), (0, "aq"))
        self.assertEqual(parse_formula("SO4^2-").charge, -2)
        self.assertEqual(parse_formula("Fe^3+").charge, 3)
        self.assertEqual(parse_formula("OH^-").charge, -1)
        self.assertEqual(dict(parse_formula("CuSO4·5H2O").atoms), {"Cu": 1, "S": 1, "O": 9, "H": 10})
        self.assertEqual(parse_formula("e^-"), Species(Counter(), -1, None))
        self.assertEqual(parse_formula("e-"), Species(Counter(), -1, None))

    def test_charges_as_chemists_type_them(self):  # live round: "H+" in a respiration reaction cost a retry
        cases = {"H+": ({"H": 1}, 1), "Cl-(aq)": ({"Cl": 1}, -1), "NH4+": ({"N": 1, "H": 4}, 1),
                 "HCO3-": ({"H": 1, "C": 1, "O": 3}, -1), "Ca2+": ({"Ca": 1}, 2), "Fe3+(aq)": ({"Fe": 1}, 3)}
        for text, (atoms, charge) in cases.items():
            self.assertEqual((dict(parse_formula(text).atoms), parse_formula(text).charge), (atoms, charge), text)
        self.assertEqual(formula_segments("H+"), [("H", "base"), ("+", "sup")])
        check_balance([(1, "H2O")], [(1, "H+"), (1, "OH-")])
        with self.assertRaisesRegex(ValueError, "with \^"):
            parse_formula("SO42-")  # SO4^2- or SO42^-: ambiguous, so it must say

    def test_rejects_unknown_and_malformed(self):
        for bad in ["Xx2", "H2O)", "h2o", "", "H2O^", "NaCl(q)", "(OH", "H0"]:
            with self.assertRaises(ValueError, msg=bad):
                parse_formula(bad)
        with self.assertRaisesRegex(ValueError, "Unknown element 'Xx'"):
            parse_formula("XxO2")

    def test_balance(self):
        check_balance([(2, "H2"), (1, "O2")], [(2, "H2O")])
        with self.assertRaisesRegex(ValueError, "O is 2 on the left and 1 on the right"):
            check_balance([(1, "H2"), (1, "O2")], [(1, "H2O")])
        with self.assertRaisesRegex(ValueError, "charge is 2 on the left and 1 on the right"):
            check_balance([(1, "Fe^3+"), (1, "e^-")], [(1, "Fe^+")])
        check_balance([(1, "Fe^3+"), (1, "e^-")], [(1, "Fe^2+")])

    def test_segments(self):
        self.assertEqual(formula_segments("SO4^2-(aq)"), [("SO", "base"), ("4", "sub"), ("2-", "sup"), ("(aq)", "base")])
        self.assertEqual(formula_segments("C6H12O6"),
                         [("C", "base"), ("6", "sub"), ("H", "base"), ("12", "sub"), ("O", "base"), ("6", "sub")])
        self.assertEqual(formula_segments("Ca(OH)2"), [("Ca(OH)", "base"), ("2", "sub")])
        self.assertEqual(formula_segments("CuSO4·5H2O"),
                         [("CuSO", "base"), ("4", "sub"), ("·5H", "base"), ("2", "sub"), ("O", "base")])

    def test_formula_tokens(self):
        for yes in ["H2O", "CO2", "C6H12O6", "MgCl2"]:
            self.assertTrue(looks_like_formula(yes), yes)
        for no in ["F1", "ATP", "pH", "NADH", "B12", "DNA", "O2", "SHA256", "IPv4"]:
            self.assertFalse(looks_like_formula(no), no)

    def test_elements(self):
        self.assertEqual(len(ELEMENTS), 118)
        self.assertEqual(ELEMENTS["Og"]["z"], 118)
        self.assertEqual(ELEMENTS["Fe"], {"name": "Iron", "z": 26})
        self.assertEqual(sorted(e["z"] for e in ELEMENTS.values()), list(range(1, 119)))


def rx(left, right, **extra):
    side = lambda items: [{"coef": c, "formula": f} for c, f in items]
    return {"primitive": "reaction", "params": {"reactants": side(left), "products": side(right), "arrow": "forward", **extra}}


class ReactionTests(unittest.TestCase):
    def test_balanced_reactions_pass(self):
        from worker.engine import validate_visual
        validate_visual(rx([(2, "H2"), (1, "O2")], [(2, "H2O")]))
        validate_visual(rx([(1, "Fe^3+"), (1, "e^-")], [(1, "Fe^2+")]))  # half-reaction with electrons
        validate_visual(rx([(1, "CH4(g)"), (2, "O2(g)")], [(1, "CO2(g)"), (2, "H2O(l)")], deltaH={"value": -890, "unit": "kJ/mol"}))

    def test_reaction_errors(self):
        from worker.engine import validate_visual
        with self.assertRaisesRegex(ValueError, "reaction: not balanced: H is 2 on the left and 4 on the right"):
            validate_visual(rx([(1, "H2"), (1, "O2")], [(2, "H2O")]))
        with self.assertRaisesRegex(ValueError, "reaction: divide every coefficient by 2"):
            validate_visual(rx([(4, "H2"), (2, "O2")], [(4, "H2O")]))
        with self.assertRaisesRegex(ValueError, "reaction: Unknown element 'Xy'"):
            validate_visual(rx([(1, "Xy")], [(1, "Xy")]))
        with self.assertRaisesRegex(ValueError, "reaction: both sides are the same"):
            validate_visual(rx([(1, "H2O")], [(1, "H2O")]))
        twice = rx([(2, "H2"), (1, "O2")], [(2, "H2O(l)")])
        twice["params"]["products"][0]["state"] = "l"
        with self.assertRaisesRegex(ValueError, r"reaction: give the state of H2O\(l\) once"):
            validate_visual(twice)


if __name__ == "__main__":
    unittest.main()
