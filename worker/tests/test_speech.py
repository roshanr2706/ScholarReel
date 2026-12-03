"""What Kokoro is sent for text it misreads. Each case was checked against Kokoro's own phonemizer (misaki): the
left side came out wrong ("m/s" -> "em ess", "PP" and "Pp" both "pee pee", "9, A" -> "9, uh")."""
import unittest

from worker.engine import apply_say_table
from worker.numbers import quantities, ratios
from worker.speech import LETTER_PHONEMES, speakable

A = "[A](/ˈA/)"
L = lambda c: f"[{c}](/{LETTER_PHONEMES[c]}/)"


class SpeakableTests(unittest.TestCase):
    def check(self, cases):
        for written, spoken in cases:
            with self.subTest(written=written):
                self.assertEqual(speakable(written), spoken)

    def test_units_after_a_number_are_words(self):
        self.check([("Speed is 3 m/s.", "Speed is 3 meters per second."),
                    ("a is 9.8 m/s^2 here", "[a](/ˈA/) is 9.8 meters per second squared here"),
                    ("a is 9.8 m/s² here", "[a](/ˈA/) is 9.8 meters per second squared here"),
                    ("Lift 5 kg.", "Lift 5 kilograms."), ("Lift 1 kg.", "Lift 1 kilogram."),
                    ("It takes 100 ms", "It takes 100 milliseconds"), ("Add 10 mL of 2.5 mol/L acid",
                                                                       "Add 10 milliliters of 2.5 moles per liter acid"),
                    ("ΔH is -890 kJ/mol", "delta H is -890 kilojoules per mole"),
                    ("Push with 20 N for 4 s", "Push with 20 newtons for 4 seconds"),
                    ("At 300 K and 2 atm", "At 300 kelvin and 2 atmospheres"),
                    ("A 4 m² room", "A 4 square meters room"), ("Light at 500 nm", "Light at 500 nanometers")])

    def test_underscored_names_are_spaced(self):  # F_net, v_0, mu_k
        self.check([("F_net equals m a", "F net equals m [a](/ˈA/)"), ("mu_k is 0.2", "mu k is 0.2"),
                    ("from v_0 up", "from v 0 up")])

    def test_unit_letters_without_a_number_are_left_alone(self):
        self.check([("N is the normal force", "N is the normal force"), ("mass m and time s", "mass m and time s")])

    def test_maths_symbols_are_words(self):
        self.check([("8/5 = 1.6", "8 over 5 equals 1.6"), ("a 3:1 ratio", "a 3 to 1 ratio"),
                    ("9:3:3:1", "9 to 3 to 3 to 1"), ("x^2 + 1", "x squared plus 1"), ("2^10 is 1024", "2 to the 10th is 1024"),
                    ("r³", "r cubed"), ("6.02 × 10^23 atoms", "6.02 times 10 to the 23rd atoms"),
                    ("6.02e23 atoms", "6.02 times 10 to the 23rd atoms"), ("10^-3", "10 to the negative 3rd"),
                    ("n-1 steps", "n minus 1 steps"), ("n+1", "n plus 1"), ("i++", "i plus plus"),
                    ("x ≥ 3", "x greater than or equal to 3"), ("x ≤ 3", "x less than or equal to 3"),
                    ("x ≠ 3", "x not equal to 3"), ("A → B", f"{A} gives B"), ("Δx and ΔG", "delta x and delta G"),
                    ("runs in O(n log n) time", "runs in big O of n log n time"), ("2^n", "2 to the n")])

    def test_subscripts_become_digits(self):
        self.check([("CO₂", "CO2"), ("H₂O", "H2O"), ("v₀", "v0")])

    def test_ordinary_text_is_untouched(self):
        for text in ("Half-life is 5 days.", "The F1 generation", "COVID-19 spread", "a 2-step process",
                     "Type II diabetes", "It is 25 °C.", "Yield is 75%.", "1,000 cells", "mRNA and DNA"):
            self.assertEqual(speakable(text), text)

    def test_genotypes_keep_their_case(self):  # "PP, Pp, pp" all read "pee pee"
        self.check([("PP, Pp, pp.", "big P big P, big P little p, little p little p."),
                    ("A dihybrid AaBb cross", f"A dihybrid big {A} little {A} big B little b cross"),
                    ("Each parent gives P or p, so one PP", "Each parent gives big P or little p, so one big P big P"),
                    ("The allele P is dominant over p.", "The allele big P is dominant over little p."),
                    ("The allele, capital P, beats lowercase p.", "The allele, capital P, beats lowercase p.")])

    def test_lone_letters_keep_their_case_only_in_genetics(self):
        self.check([("P equals p times v", "P equals p times v")])

    def test_letter_a(self):  # Kokoro read "9, A thru E" as "9, uh thru E"
        self.check([("Digits 0 thru 9, A thru E.", f"Digits 0 thru 9, {A} thru E."),
                    ("A and B are alleles.", f"{A} and B are alleles."), ("Its type is A.", f"Its type is {A}."),
                    ("A cell divides.", "A cell divides."), ("Yes. A plant grows, A cell divides",
                                                             "Yes. A plant grows, A cell divides"),
                    ("A current of 2 A flows", "A current of 2 amps flows")])


class ChecksStillReadTests(unittest.TestCase):
    """The claim checks read numbers from apply_say_table's output, so the spoken forms must still parse."""
    def test_spelled_units_parse(self):
        self.assertEqual(quantities(apply_say_table("It speeds up at 3.2 m/s^2 to 9 m/s with 16 N.")),
                         [(3.2, "m/s^2"), (9.0, "m/s"), (16.0, "N")])

    def test_spelled_ratios_parse(self):
        self.assertEqual(ratios(apply_say_table("That gives 9:3:3:1, not 3:1.")), [(9, 3, 3, 1), (3, 1)])


if __name__ == "__main__":
    unittest.main()


class HexTests(unittest.TestCase):
    """Kokoro read "hex 00 40 3A 7C" as "hex forty three A seven C" and "hex 00403" as "four hundred three"."""
    def test_hex_is_said_digit_by_digit_in_fours(self):
        for written, spoken in [
                ("Take virtual address hex 00 40 3A 7C.", f"Take virtual address hex 0 0 4 0, 3 {A} 7 {L('C')}."),
                ("The VPN is hex 00403.", "The VPN is hex 0, 0 4 0 3."),
                ("Number hex 1F2, then a hit", f"Number hex 1 {L('F')} 2, then a hit"),
                ("hex A7C be", f"hex {A} 7 {L('C')} be"), ("Load 0x01020304 now", "Load hex 0 1 0 2, 0 3 0 4 now"),
                ("at 0xff.", f"at hex {L('F')} {L('F')}.")]:
            with self.subTest(written=written):
                self.assertEqual(apply_say_table(written), spoken)


class LetterTests(unittest.TestCase):
    """Kokoro read "R A X" with an "uh", shortened "F F F F F" to three F's, and read "a is two" as "uh is two"."""
    def test_every_capital_letter_has_fixed_sounds(self):
        self.assertEqual(apply_say_table("Answer: F F F F F."), "Answer: " + " ".join([L("F")] * 5) + ".")
        self.assertEqual(apply_say_table("Write A to F"), f"Write {A} to {L('F')}")
        self.assertEqual(apply_say_table("The ALU adds."), f"The {A} {L('L')} {L('U')} adds.")

    def test_words_and_the_pronoun_are_left_alone(self):
        for text in ("I think so.", "An X-ray of the TLB", "A cell divides.", "It's B's turn"):
            with self.subTest(text=text):
                self.assertEqual(apply_say_table(text), text)

    def test_lower_case_a_is_a_letter_only_as_the_variable(self):
        v = "[a](/ˈA/)"
        for written, spoken in [("a is two to the fifth", f"{v} is two to the fifth"),
                                ("So multiply by a.", f"So multiply by {v}."), ("Draw a plus sign.", "Draw a plus sign."),
                                ("a (small) cost", "a (small) cost"), ("It is a 2-step process", "It is a 2-step process")]:
            with self.subTest(written=written):
                self.assertEqual(speakable(written), spoken)


class YearTests(unittest.TestCase):
    """Kokoro read "1988" as "nineteen hundred eighty-eight"."""
    def test_years_are_said_in_pairs(self):
        for written, spoken in [("In 1988, Belady showed it.", "In nineteen eighty-eight, Belady showed it."),
                                ("from 1965 to 1975 the", "from nineteen sixty-five to nineteen seventy-five the"),
                                ("since 1905.", "since nineteen oh five."), ("in 1900 when", "in nineteen hundred when")]:
            with self.subTest(written=written):
                self.assertEqual(speakable(written), spoken)

    def test_other_four_digit_numbers_are_left_alone(self):
        for text in ("It took 1500 cycles.", "in 1500 cells", "from 1200 to 1300 joules"):
            with self.subTest(text=text):
                self.assertEqual(speakable(text), text)
