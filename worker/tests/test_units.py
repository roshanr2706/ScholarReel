import unittest
from collections import Counter
from worker.checks import check_beat
from worker.units import convert, format_unit, parse_unit


def q(value, unit):
    return {"value": value, "unit": unit}


def da(start, factors, target, **extra):
    return {"start": start, "factors": [{"num": n, "den": d} for n, d in factors], "target": target, **extra}


WATER = da(q(36, "g H2O"), [(q(1, "mol H2O"), q(18.02, "g H2O")), (q(6.022e23, "molecules"), q(1, "mol H2O"))],
           "molecules")


class UnitTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_unit("m/s^2"), Counter({"m": 1, "s": -2}))
        self.assertEqual(parse_unit("kg·m/s"), Counter({"kg": 1, "m": 1, "s": -1}))
        self.assertEqual(parse_unit("mol H2O"), Counter({"mol H2O": 1}))
        self.assertEqual(parse_unit("cm²"), Counter({"cm": 2}))
        self.assertEqual(format_unit(Counter({"g": 1, "mol": -1})), "g/mol")
        with self.assertRaisesRegex(ValueError, "more than one"):
            parse_unit("m/s/s")

    def test_qualified_units_cancel(self):
        value, left, struck = convert(WATER)
        self.assertAlmostEqual(value / 1e24, 1.203, places=3)
        self.assertEqual(left, Counter({"molecules": 1}))
        self.assertEqual(struck, {("start", 0), ((0, "num"), 0), ((0, "den"), 0), ((1, "den"), 0)})

    def test_speed_and_powers(self):
        value, _, _ = convert(da(q(5, "km/h"), [(q(1000, "m"), q(1, "km")), (q(1, "h"), q(3600, "s"))], "m/s"))
        self.assertAlmostEqual(value, 1.3889, places=3)
        value, _, _ = convert(da(q(2, "m^2"), [(q(10000, "cm^2"), q(1, "m^2"))], "cm^2"))
        self.assertEqual(value, 20000)

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "factor 0 cancels nothing"):  # a factor written upside down
            convert(da(q(36, "g H2O"), [(q(18.02, "g H2O"), q(1, "mol H2O"))], "g"))
        with self.assertRaisesRegex(ValueError, "factor 0 divides by zero"):
            convert(da(q(1, "m"), [(q(1, "cm"), q(0, "m"))], "cm"))
        with self.assertRaisesRegex(ValueError, "factor 0 cancels nothing"):
            convert(da(q(1, "m"), [(q(60, "s"), q(1, "min"))], "m"))
        with self.assertRaisesRegex(ValueError, "units left are mol H2O, not g"):
            convert(da(q(36, "g H2O"), [(q(1, "mol H2O"), q(18.02, "g H2O"))], "g"))

    def test_claim(self):
        params = da(q(36, "g H2O"), [(q(1, "mol H2O"), q(18.02, "g H2O"))], "mol H2O", claimed=2)
        check_beat(0, {"segment": "concept", "narration": "Thirty six grams of water is about two moles.",
                       "visual": {"primitive": "dimensional_analysis", "params": params}})
        params["claimed"] = 3
        with self.assertRaisesRegex(ValueError, "claimed result 3, computed 2"):
            check_beat(0, {"segment": "concept", "narration": "That is three moles.",
                           "visual": {"primitive": "dimensional_analysis", "params": params}})


if __name__ == "__main__":
    unittest.main()
