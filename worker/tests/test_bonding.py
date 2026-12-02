import unittest
from worker.bonding import check_lewis, valence_electrons, vsepr
from worker.checks import check_beat
from worker.engine import validate_visual


def atom(element, lone=0):
    return {"element": element, "lonePairs": lone}


def bond(a, b, order=1):
    return {"a": a, "b": b, "order": order}


CO2 = {"atoms": [atom("O", 2), atom("C"), atom("O", 2)], "bonds": [bond(0, 1, 2), bond(1, 2, 2)]}


def lewis(params):
    return {"primitive": "lewis_structure", "params": params}


class LewisTests(unittest.TestCase):
    def test_valence(self):
        self.assertEqual([valence_electrons(s) for s in ("H", "C", "N", "O", "F", "Na", "Mg", "Al", "He")],
                         [1, 4, 5, 6, 7, 1, 2, 3, 2])
        with self.assertRaisesRegex(ValueError, "Fe isn't a main-group element"):
            valence_electrons("Fe")

    def test_carbon_dioxide(self):
        self.assertEqual(check_lewis(CO2), {"total": 16, "formal": [0, 0, 0]})
        check_beat(0, {"segment": "concept", "narration": "Carbon dioxide has 16 valence electrons.",
                       "visual": lewis({**CO2, "claimed": 16})})

    def test_ammonium(self):
        params = {"atoms": [atom("N")] + [atom("H")] * 4, "bonds": [bond(0, i) for i in range(1, 5)], "charge": 1}
        self.assertEqual(check_lewis(params)["formal"], [1, 0, 0, 0, 0])

    def test_errors(self):
        extra = {"atoms": [atom("O", 3), atom("C"), atom("O", 2)], "bonds": CO2["bonds"]}
        with self.assertRaisesRegex(ValueError, "18 electrons drawn, but CO2 with charge 0 has 16"):
            validate_visual(lewis(extra))
        water = {"atoms": [atom("H"), atom("O", 2), atom("H")], "bonds": [bond(0, 1), bond(0, 2)]}
        with self.assertRaisesRegex(ValueError, "H can make only one bond"):
            validate_visual(lewis(water))
        with self.assertRaisesRegex(ValueError, "bond 1 joins atom 1 to itself"):
            validate_visual(lewis({"atoms": CO2["atoms"], "bonds": [bond(0, 1, 2), bond(1, 1)]}))
        with self.assertRaisesRegex(ValueError, "atoms 0 and 1 are bonded twice"):
            validate_visual(lewis({"atoms": CO2["atoms"], "bonds": [bond(0, 1, 2), bond(1, 0)]}))
        with self.assertRaisesRegex(ValueError, "atom 2 isn't bonded to anything"):
            validate_visual(lewis({"atoms": CO2["atoms"], "bonds": [bond(0, 1, 2)]}))
        with self.assertRaisesRegex(ValueError, "Fe isn't a main-group element"):
            validate_visual(lewis({"atoms": [atom("Fe"), atom("O", 2)], "bonds": [bond(0, 1, 2)]}))
        crowded = {"atoms": [atom("N", 1)] + [atom("F", 3)] * 4, "bonds": [bond(0, i) for i in range(1, 5)],
                   "charge": -1}
        with self.assertRaisesRegex(ValueError, "N has 10 electrons around it; period-2 atoms hold at most 8"):
            validate_visual(lewis(crowded))


class VseprTests(unittest.TestCase):
    def test_table(self):
        water = vsepr(2, 2)
        self.assertEqual((water["shape"], water["angle"], water["geometry"]), ("bent", 104.5, "tetrahedral"))
        self.assertEqual(vsepr(4, 2)["shape"], "square planar")
        self.assertEqual(vsepr(3, 2)["shape"], "T-shaped")
        self.assertEqual(vsepr(3, 1)["angle"], 107)
        self.assertIsNone(vsepr(4, 1)["angle"])
        for (bonding, lone), (_, _, positions, lone_slots) in __import__("worker.bonding").bonding.SHAPES.items():
            self.assertEqual((len(positions), len(lone_slots)), (bonding, lone))

    def test_schema_and_claims(self):
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "vsepr_shape", "params": {"central": "S", "bonding": 7, "lonePairs": 0}})
        with self.assertRaisesRegex(ValueError, "use 2 to 6"):
            validate_visual({"primitive": "vsepr_shape", "params": {"central": "Xe", "bonding": 5, "lonePairs": 2}})
        with self.assertRaisesRegex(ValueError, "claimed bond angle 110°, computed 104°"):
            check_beat(0, {"segment": "concept", "narration": "Water's angle is 109.5 degrees.",
                           "visual": {"primitive": "vsepr_shape",
                                      "params": {"central": "O", "bonding": 2, "lonePairs": 2, "claimed": 109.5}}})


if __name__ == "__main__":
    unittest.main()
