import unittest
from worker.numbers import canonical_unit, fmt, matches, normalize_numbers, quantities, ratios


class NumberTests(unittest.TestCase):
    def test_words_to_digits(self):
        self.assertEqual(normalize_numbers("four point five ohms"), "4.5 ohms")
        self.assertEqual(normalize_numbers("twenty one newtons"), "21 newtons")
        self.assertEqual(normalize_numbers("Twenty-one newtons"), "21 newtons")
        self.assertEqual(normalize_numbers("three quarters of them"), "0.75 of them")
        self.assertEqual(normalize_numbers("a half-life of one hundred and two years"), "a half-life of 102 years")
        self.assertEqual(normalize_numbers("negative nine point eight"), "-9.8")
        self.assertEqual(normalize_numbers("two thousand five hundred"), "2500")
        self.assertEqual(normalize_numbers("one of the forces"), "1 of the forces")
        # Live VSEPR run: "one hundred four and a half degrees" was read as 104 and 0.5
        self.assertEqual(normalize_numbers("down to one hundred four and a half degrees"), "down to 104.5 degrees")
        self.assertEqual(normalize_numbers("two and a quarter meters"), "2.25 meters")
        self.assertEqual(normalize_numbers("four and a half-life"), "4 and a half-life")

    def test_quantities_with_units(self):
        self.assertEqual(quantities("a net force of 6 newtons and 2.5 m/s^2"), [(6.0, "N"), (2.5, "m/s^2")])
        self.assertEqual(quantities("nine point eight meters per second squared"), [(9.8, "m/s^2")])
        self.assertEqual(quantities("about 45 percent of 3 cells"), [(45.0, "%"), (3.0, None)])
        self.assertEqual(quantities("6 N, 4.5 Ω and 1,200 joules"), [(6.0, "N"), (4.5, "Ω"), (1200.0, "J")])
        self.assertEqual(quantities("it moves at 3 metres per second for 2 s"), [(3.0, "m/s"), (2.0, "s")])

    def test_batch_2_3_units(self):
        self.assertEqual(quantities("30 centimeters and 0.1 molar"), [(30.0, "cm"), (0.1, "M")])
        self.assertEqual(quantities("an angle of 104.5 degrees"), [(104.5, "°")])
        self.assertEqual(quantities("180 grams per mole, 36 g"), [(180.0, "g/mol"), (36.0, "g")])
        self.assertEqual(quantities("-50 kJ/mol or 75 kilojoules per mole"), [(-50.0, "kJ/mol"), (75.0, "kJ/mol")])
        self.assertEqual(quantities("25 mL at 25 degrees Celsius"), [(25.0, "mL"), (25.0, "°C")])
        self.assertEqual(quantities("0.8 m, 500 nm, 440 hertz, 3 km, 1000 bp, 2 eV, 4 kJ"),
                         [(0.8, "m"), (500.0, "nm"), (440.0, "Hz"), (3.0, "km"), (1000.0, "bp"), (2.0, "eV"), (4.0, "kJ")])

    def test_minus_is_a_sign_only_before_a_number(self):
        self.assertEqual(quantities("Delta H is minus fifty kilojoules per mole"), [(-50.0, "kJ/mol")])
        self.assertEqual(normalize_numbers("fifty minus twenty"), "50 minus 20")
        self.assertEqual(normalize_numbers("50 minus twenty"), "50 minus 20")

    def test_new_units_do_not_shadow_old(self):
        self.assertEqual(quantities("5 mol, 3 m/s, 10 min, 2 M and 9.8 meters per second squared"),
                         [(5.0, "mol"), (3.0, "m/s"), (10.0, None), (2.0, "M"), (9.8, "m/s^2")])

    def test_ratios(self):
        self.assertEqual(ratios("a 9:3:3:1 split, or three to one"), [(9, 3, 3, 1), (3, 1)])
        self.assertEqual(ratios("from 3 to 5 newtons"), [(3, 5)])
        self.assertEqual(ratios("only 4 here"), [])

    def test_common_phrasings(self):  # review Important #4
        self.assertEqual(quantities("a 6-volt battery"), [(6.0, "V")])
        self.assertEqual(normalize_numbers("half a second"), "0.5 second")
        self.assertEqual(quantities("half an atmosphere"), [(0.5, "atm")])
        self.assertEqual(normalize_numbers("point five moles"), "0.5 moles")
        self.assertEqual(normalize_numbers("at this point two forces act"), "at this point 2 forces act")
        self.assertEqual(ratios("three purple to one white"), [(3, 1)])
        self.assertEqual(ratios("9 round yellow : 3 round green : 3 wrinkled yellow : 1 wrinkled green"), [(9, 3, 3, 1)])

    def test_stated_significant_figures(self):
        self.assertTrue(matches(0.7, 0.735))
        self.assertTrue(matches(7.0, 7.4))
        self.assertFalse(matches(1.0, 0.6))
        self.assertFalse(matches(0.8, 0.735))
        self.assertFalse(matches(5.0, 6.0))

    def test_canonical_unit(self):
        self.assertEqual(canonical_unit("ohms"), "Ω")
        self.assertEqual(canonical_unit("Newton"), "N")
        self.assertIsNone(canonical_unit("cells"))

    def test_tolerance_and_format(self):
        self.assertTrue(matches(6.3, 6.32))
        self.assertFalse(matches(6.0, 4.0))
        self.assertTrue(matches(0.0, 0.004))
        self.assertEqual([fmt(4.0), fmt(6.3246), fmt(0.000123), fmt(1200.0), fmt(-9.81)], ["4", "6.32", "0.000123", "1200", "-9.81"])


if __name__ == "__main__":
    unittest.main()
