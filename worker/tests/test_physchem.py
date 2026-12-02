import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.physchem import energy_profile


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


if __name__ == "__main__":
    unittest.main()
