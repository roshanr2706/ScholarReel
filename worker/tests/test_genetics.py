import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.genetics import cross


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


if __name__ == "__main__":
    unittest.main()
