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

    def test_quantities_with_units(self):
        self.assertEqual(quantities("a net force of 6 newtons and 2.5 m/s^2"), [(6.0, "N"), (2.5, "m/s^2")])
        self.assertEqual(quantities("nine point eight meters per second squared"), [(9.8, "m/s^2")])
        self.assertEqual(quantities("about 45 percent of 3 cells"), [(45.0, "%"), (3.0, None)])
        self.assertEqual(quantities("6 N, 4.5 Ω and 1,200 joules"), [(6.0, "N"), (4.5, "Ω"), (1200.0, "J")])
        self.assertEqual(quantities("it moves at 3 metres per second for 2 s"), [(3.0, "m/s"), (2.0, "s")])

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
