import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.genetics import cross, hardy_weinberg, pedigree_layout


def pn(parent1, parent2, **extra):
    return {"primitive": "punnett", "params": {"parent1": parent1, "parent2": parent2, **extra}}


def beat_pn(parent1, parent2, narration, claimed):
    return {"segment": "walkthrough", "narration": narration, "visual": pn(parent1, parent2, claimed=claimed)}


class CrossTests(unittest.TestCase):
    def test_classic_crosses(self):
        self.assertEqual(cross("Aa", "Aa").grid, [["AA", "Aa"], ["Aa", "aa"]])
        self.assertEqual(cross("Aa", "Aa").ratio, (3, 1))
        self.assertEqual(cross("Aa", "Aa").labels, ["dominant", "recessive"])
        self.assertEqual(cross("Aa", "Aa", "incomplete").ratio, (1, 2, 1))
        self.assertEqual(cross("Aa", "Aa", "codominant").labels, ["AA", "Aa", "aa"])
        self.assertEqual(cross("AaBb", "AaBb").ratio, (9, 3, 3, 1))
        self.assertEqual(cross("AaBb", "AaBb").labels, ["A_B_", "A_bb", "aaB_", "aabb"])
        self.assertEqual(cross("AaBb", "aabb").ratio, (1, 1, 1, 1))
        self.assertEqual(cross("Aa", "aa").ratio, (1, 1))
        self.assertEqual(cross("aA", "AA").ratio, (1,))
        self.assertEqual(cross("AaBb", "AaBb").rows, ["AB", "Ab", "aB", "ab"])

    def test_x_linked(self):
        c = cross("XAXa", "XaY", x_linked=True)
        self.assertEqual(c.ratio, (1, 1, 1, 1))
        self.assertEqual(c.labels, ["female dominant", "female recessive", "male dominant", "male recessive"])
        self.assertEqual(c.grid, [["XAXa", "XAY"], ["XaXa", "XaY"]])
        self.assertEqual(cross("XAXa", "XAY", x_linked=True).ratio, (2, 1, 1))

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "punnett: 'Abc' isn't a genotype like Aa or AaBb"):
            cross("Abc", "Aa")
        with self.assertRaisesRegex(ValueError, "isn't a genotype"):
            cross("Ab", "Aa")
        with self.assertRaisesRegex(ValueError, "punnett: parents must carry the same genes"):
            cross("Aa", "Bb")
        with self.assertRaisesRegex(ValueError, "parent1 is female like XAXa and parent2 male like XAY"):
            cross("XAY", "XAXa", x_linked=True)

    def test_check_through_validate_visual(self):
        validate_visual(pn("Aa", "Aa", traits={"dominant": "purple", "recessive": "white"}))
        with self.assertRaisesRegex(ValueError, "no ratio to claim"):
            check_beat(0, beat_pn("AA", "AA", "All of them look the same.", "1:1"))
        with self.assertRaisesRegex(ValueError, "isn't a genotype"):
            validate_visual(pn("Abc", "Aa"))

    def test_ratio_claim_in_narration(self):
        check_beat(0, beat_pn("Aa", "Aa", "Expect three to one, dominant to recessive.", "3:1"))
        with self.assertRaisesRegex(ValueError, "narration says phenotype ratio is 1:1"):
            check_beat(0, beat_pn("Aa", "Aa", "It's 3:1, not 1:1.", "3:1"))
        check_beat(0, beat_pn("Aa", "Aa", "Genotypes go 1:2:1, but phenotypes go 3:1.", "3:1"))
        with self.assertRaisesRegex(ValueError, "claimed phenotype ratio 1:1, computed 3:1"):
            check_beat(0, beat_pn("Aa", "Aa", "It's 1:1.", "1:1"))


def person(pid, sex, gen, affected=False, parents=None, carrier=None):
    out = {"id": pid, "sex": sex, "generation": gen, "affected": affected}
    if parents:
        out["parents"] = parents
    if carrier is not None:
        out["carrier"] = carrier
    return out


def ped(people, mode=None):
    params = {"people": people}
    if mode:
        params["mode"] = mode
    return {"primitive": "pedigree", "params": params}


FAMILY = [person("I1", "male", 1), person("I2", "female", 1), person("II1", "female", 2, True, ["I1", "I2"]),
          person("II2", "male", 2, False, ["I1", "I2"]), person("II3", "female", 2)]


class PedigreeTests(unittest.TestCase):
    def test_structure_errors(self):
        cases = [([person("A", "male", 1), person("A", "female", 1)], "duplicate id 'A'"),
                 ([person("B", "female", 1), person("A", "male", 2, parents=["X", "Y"])], "names unknown parent 'X'"),
                 ([person("A", "male", 1), person("B", "male", 1), person("C", "female", 2, parents=["A", "B"])],
                  "must be one male and one female"),
                 ([person("A", "male", 1), person("B", "female", 1), person("C", "female", 3, parents=["A", "B"])],
                  "in generation 3, so its parents must be in generation 2"),
                 ([person("A", "male", 1, True, carrier=True), person("B", "female", 1)], "both affected and carrier")]
        for people, message in cases:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_visual(ped(people))

    def test_modes(self):
        validate_visual(ped(FAMILY, "autosomal_recessive"))
        with self.assertRaisesRegex(ValueError, "'II1' is affected but neither parent is, which rules out autosomal dominant"):
            validate_visual(ped(FAMILY, "autosomal_dominant"))
        with self.assertRaisesRegex(ValueError, "affected daughter of an unaffected father, which rules out x linked recessive"):
            validate_visual(ped(FAMILY, "x_linked_recessive"))
        both = [person("I1", "male", 1, True), person("I2", "female", 1, True), person("II1", "male", 2, False, ["I1", "I2"])]
        with self.assertRaisesRegex(ValueError, "rules out autosomal recessive"):
            validate_visual(ped(both, "autosomal_recessive"))
        validate_visual(ped(both, "autosomal_dominant"))
        dad = [person("I1", "male", 1, True), person("I2", "female", 1), person("II1", "female", 2, False, ["I1", "I2"])]
        with self.assertRaisesRegex(ValueError, "unaffected daughter of an affected father, which rules out x linked dominant"):
            validate_visual(ped(dad, "x_linked_dominant"))
        with self.assertRaisesRegex(ValueError, "male carrier"):
            validate_visual(ped([person("I1", "male", 1, carrier=True), person("I2", "female", 1)], "x_linked_recessive"))

    def test_layout(self):
        people = FAMILY + [person("III1", "male", 3, False, ["II2", "II3"]), person("III2", "female", 3, True, ["II2", "II3"])]
        spots, couples, sibships = pedigree_layout(people)
        self.assertEqual(couples, [("I1", "I2"), ("II2", "II3")])
        self.assertEqual(abs(spots["II2"][0] - spots["II3"][0]), 1.3)  # the partner who married in sits beside II2
        middle = (spots["II2"][0] + spots["II3"][0]) / 2
        self.assertLess(abs((spots["III1"][0] + spots["III2"][0]) / 2 - middle), 1.4)
        self.assertTrue(all(-3.5 <= x <= 3.5 for x, _ in spots.values()))
        self.assertEqual(sibships[0], (("I1", "I2"), ["II1", "II2"]))


class HardyWeinbergTests(unittest.TestCase):
    def test_values(self):
        v = hardy_weinberg("q2", 0.09)
        self.assertAlmostEqual(v["q"], 0.3)
        self.assertAlmostEqual(v["2pq"], 0.42)
        self.assertAlmostEqual(hardy_weinberg("p", 0.6)["q2"], 0.16)

    def test_claim(self):
        params = {"given": "q2", "value": 0.16, "find": "2pq", "claimed": 0.48}
        check_beat(0, {"segment": "concept", "narration": "So carriers make up 0.48 of the population.",
                       "visual": {"primitive": "hardy_weinberg", "params": params}})
        params["claimed"] = 0.4
        with self.assertRaisesRegex(ValueError, "claimed 2pq 0.4, computed 0.48"):
            check_beat(0, {"segment": "concept", "narration": "Carriers are 0.4.",
                           "visual": {"primitive": "hardy_weinberg", "params": params}})


if __name__ == "__main__":
    unittest.main()
