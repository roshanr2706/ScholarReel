import math
import unittest
from worker.checks import check_beat
from worker.electric import field, field_lines, solve_circuit
from worker.engine import validate_visual


def circuit(topology, ohms, voltage=12, **extra):
    return {"voltage": voltage, "topology": topology,
            "resistors": [{"label": f"R{i + 1}", "ohms": r} for i, r in enumerate(ohms)], **extra}


def charge(sign, x, y=0, magnitude=1):
    return {"sign": sign, "magnitude": magnitude, "x": x, "y": y}


class CircuitTests(unittest.TestCase):
    def test_req(self):
        self.assertEqual(solve_circuit(circuit("series", [2, 4]))["req"], 6)
        self.assertAlmostEqual(solve_circuit(circuit("parallel", [6, 3]))["req"], 2)
        result = solve_circuit(circuit("series_parallel", [2, 6, 3]))
        self.assertAlmostEqual(result["req"], 4)
        self.assertAlmostEqual(result["current"], 3)
        self.assertAlmostEqual(result["each"][1][0] + result["each"][2][0], 3)
        self.assertAlmostEqual(result["each"][1][1], 6)

    def test_errors(self):
        for params, message in ((circuit("parallel", [2]), "parallel needs at least 2"),
                                (circuit("series_parallel", [2, 3]), "series_parallel needs at least 3")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_visual({"primitive": "circuit", "params": params})

    def test_claims(self):
        with self.assertRaisesRegex(ValueError, "claimed equivalent resistance 6 Ω, computed 4 Ω"):
            check_beat(0, {"segment": "concept", "narration": "The total is 6 ohms.",
                           "visual": {"primitive": "circuit", "params": circuit("series_parallel", [2, 6, 3], claimed=6)}})
        check_beat(0, {"segment": "concept", "narration": "Twelve volts across four ohms gives three amps.",
                       "visual": {"primitive": "circuit",
                                  "params": circuit("series", [4], find="current", claimed=3)}})


class FieldTests(unittest.TestCase):
    def test_single_charge_is_radial(self):
        for line in field_lines([charge("+", 0)]):
            (x0, y0), (x1, y1) = line[0], line[-1]
            self.assertAlmostEqual(math.atan2(y0, x0), math.atan2(y1, x1), delta=math.radians(1))

    def test_dipole_lines_end_on_the_negative(self):
        lines = field_lines([charge("+", -1.5), charge("-", 1.5)])
        ends = [math.hypot(x - 1.5, y) for x, y in (line[-1] for line in lines)]
        self.assertTrue(any(d < 0.25 for d in ends))
        ex, ey = field([charge("+", -1.5), charge("-", 1.5)], 0, 0)
        self.assertGreater(ex, 0)
        self.assertAlmostEqual(ey, 0)

    def test_negative_only_points_inward(self):
        line = field_lines([charge("-", 0)])[0]
        self.assertGreater(math.hypot(*line[0]), math.hypot(*line[-1]))

    def test_too_close(self):
        with self.assertRaisesRegex(ValueError, "charges 0 and 1 are too close"):
            validate_visual({"primitive": "field_lines", "params": {"charges": [charge("+", 0), charge("-", 0.5)]}})


if __name__ == "__main__":
    unittest.main()
