import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.physchem import PHASES, energy_profile, path_phases, phase_at, solve_ice, titration, titration_ph


def energy(react=50, prod=0, ea=75, **extra):
    return {"reactant": {"label": "reactants", "energy": react}, "product": {"label": "products", "energy": prod},
            "ea": ea, **extra}


def beat(primitive, params, narration):
    return {"segment": "concept", "narration": narration, "visual": {"primitive": primitive, "params": params}}


class EnergyDiagramTests(unittest.TestCase):
    def test_profile(self):
        profile = energy_profile(energy())
        self.assertEqual(profile["dH"], -50)
        self.assertEqual(profile["extrema"][1][1], 125)
        ys = [y for _, y in profile["points"]]
        peak = ys.index(max(ys))
        self.assertTrue(all(a <= b + 1e-9 for a, b in zip(ys[:peak], ys[1:peak + 1])))
        self.assertTrue(all(a >= b - 1e-9 for a, b in zip(ys[peak:], ys[peak + 1:])))
        self.assertEqual(energy_profile(energy(0, 40, 90))["dH"], 40)

    def test_intermediates_and_catalyst(self):
        profile = energy_profile(energy(intermediates=[{"energy": 80, "ea": 30}], catalysedEa=40))
        self.assertEqual([y for _, y in profile["extrema"]], [50, 125, 80, 110, 0])
        self.assertEqual(profile["catalysed_peak"][1], 90)

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, r"peak must be above the products \(Ea must exceed ΔH = 40\)"):
            energy_profile(energy(0, 40, 30))
        with self.assertRaisesRegex(ValueError, "catalysedEa must be below ea"):
            energy_profile(energy(catalysedEa=80))
        with self.assertRaisesRegex(ValueError, "intermediate 0 must sit below the peaks around it"):
            energy_profile(energy(intermediates=[{"energy": 130, "ea": 10}]))
        validate_visual({"primitive": "energy_diagram", "params": energy()})

    def test_claim(self):
        check_beat(0, beat("energy_diagram", energy(claimed=-50), "The barrier is 75 kilojoules per mole, and "
                                                                 "delta H is minus fifty kilojoules per mole."))
        with self.assertRaisesRegex(ValueError, "claimed ΔH 50 kJ/mol, computed -50 kJ/mol"):
            check_beat(0, beat("energy_diagram", energy(claimed=50), "It releases 50 kilojoules per mole."))


def weak(**extra):
    return {"acid": "weak", "ka": 1.8e-5, "acidConc": 0.1, "acidVolume": 25, "baseConc": 0.1, **extra}


class TitrationTests(unittest.TestCase):
    def test_strong(self):
        self.assertAlmostEqual(titration_ph("strong", None, 0.1, 25, 0.1, 25), 7.0, places=2)
        self.assertAlmostEqual(titration_ph("strong", None, 0.1, 25, 0.1, 0), 1.0, places=2)

    def test_weak(self):
        result = titration(weak())
        self.assertAlmostEqual(result["veq"], 25)
        self.assertAlmostEqual(result["ph_half"], 4.74, delta=0.02)
        self.assertAlmostEqual(result["ph_eq"], 8.72, delta=0.05)
        ph = [y for _, y in result["curve"]]
        self.assertTrue(all(a <= b + 1e-9 for a, b in zip(ph, ph[1:])))

    def test_errors_and_claims(self):
        with self.assertRaisesRegex(ValueError, "a weak acid needs ka"):
            validate_visual({"primitive": "titration_curve", "params": {k: v for k, v in weak().items() if k != "ka"}})
        with self.assertRaisesRegex(ValueError, "half-equivalence pH is only defined for a weak acid"):
            validate_visual({"primitive": "titration_curve",
                             "params": {"acid": "strong", "acidConc": 0.1, "acidVolume": 25, "baseConc": 0.1,
                                        "find": "half_equivalence_ph"}})
        check_beat(0, beat("titration_curve", weak(find="equivalence_volume", claimed=25),
                           "It takes 25 milliliters of base to reach equivalence."))
        with self.assertRaisesRegex(ValueError, "claimed pH at equivalence 7, computed 8.72"):
            check_beat(0, beat("titration_curve", weak(claimed=7), "At equivalence the pH is 7."))


def species(coef, formula, initial):
    return {"coef": coef, "formula": formula, "initial": initial}


class IceTests(unittest.TestCase):
    def test_hydrogen_iodide(self):
        x, rows = solve_ice([species(1, "H2", 1), species(1, "I2", 1)], [species(2, "HI", 0)], 50)
        self.assertAlmostEqual(x, 0.780, places=3)
        self.assertEqual(rows[2][2], "+2x")
        self.assertAlmostEqual(rows[2][3], 1.56, places=2)

    def test_from_products(self):
        x, _ = solve_ice([species(1, "H2", 0), species(1, "I2", 0)], [species(2, "HI", 2)], 50)
        self.assertLess(x, 0)

    def test_solids_stay_out_of_k(self):
        x, rows = solve_ice([species(1, "CaCO3(s)", 1)], [species(1, "CaO(s)", 0), species(1, "CO2(g)", 0)], 0.5)
        self.assertAlmostEqual(x, 0.5)
        self.assertIsNone(rows[0][1])

    def test_errors(self):
        params = {"reactants": [species(1, "H2", 1), species(1, "I2", 1)], "products": [species(1, "HI", 0)], "k": 50}
        with self.assertRaisesRegex(ValueError, "ice_table: not balanced: H is 2 on the left and 1 on the right"):
            validate_visual({"primitive": "ice_table", "params": params})
        params["products"] = [species(2, "HI", 0)]
        params["reactants"] = [species(1, "H2", 0), species(1, "I2", 0)]
        with self.assertRaisesRegex(ValueError, "nothing can react"):
            validate_visual({"primitive": "ice_table", "params": params})


class PhaseDiagramTests(unittest.TestCase):
    def test_water(self):
        self.assertEqual(phase_at("water", 25, 1), "liquid")
        self.assertEqual(phase_at("water", -10, 1), "solid")
        self.assertEqual(phase_at("water", 150, 1), "gas")
        self.assertEqual(phase_at("water", 400, 250), "supercritical")
        self.assertEqual(phase_at("water", 100, 1), "boundary:liquid/gas")
        self.assertEqual(path_phases("water", {"T": -20, "P": 1}, {"T": 120, "P": 1}), ["solid", "liquid", "gas"])

    def test_carbon_dioxide(self):
        self.assertEqual(phase_at("co2", 25, 1), "gas")
        self.assertEqual(phase_at("co2", -60, 10), "solid")
        self.assertEqual(path_phases("co2", {"T": -100, "P": 1}, {"T": 20, "P": 1}), ["solid", "gas"])

    def test_fusion_lines_lean_opposite_ways(self):
        self.assertLess(PHASES["water"].fusion_slope, 0)
        self.assertGreater(PHASES["co2"].fusion_slope, 0)

    def test_range(self):
        with self.assertRaisesRegex(ValueError, "point at 900 °C is outside the water diagram \\(−50–450 °C\\)"):
            validate_visual({"primitive": "phase_diagram", "params": {"substance": "water", "point": {"T": 900, "P": 1}}})


if __name__ == "__main__":
    unittest.main()
