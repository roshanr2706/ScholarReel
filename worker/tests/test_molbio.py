import unittest
from worker.engine import validate_visual
from worker.molbio import CODONS, band_y, classify, complement, mutation_result, transcribe, translate


def seq(kind, residues, **extra):
    return {"primitive": "sequence", "params": {"kind": kind, "residues": residues, **extra}}


class SequenceTests(unittest.TestCase):
    def test_codon_table(self):
        self.assertEqual(len(CODONS), 64)
        self.assertEqual((CODONS["AUG"], CODONS["UAA"], CODONS["UGG"], CODONS["GCC"]), ("M", "*", "W", "A"))

    def test_ops(self):
        self.assertEqual(complement("ATGGCC"), "TACCGG")
        self.assertEqual(transcribe("ATGGCC"), "AUGGCC")
        self.assertEqual(transcribe("TACCGG", "template"), "AUGGCC")
        self.assertEqual(translate("AUGUUUUAAGGG"), ["Met", "Phe", "Stop"])

    def test_mutation_classes(self):
        self.assertEqual(classify("GCU", "GCC", "substitution"), "silent")
        self.assertEqual(classify("AUGGCU", "AUGCCU", "substitution"), "missense")
        self.assertEqual(classify("AUGUGG", "AUGUGA", "substitution"), "nonsense")
        p = seq("dna", "ATGGCCTTT", op="mutate", mutation={"kind": "insertion", "position": 4, "base": "A"})["params"]
        self.assertEqual(mutation_result(p)[2], "frameshift")

    def test_errors(self):
        cases = [(seq("dna", "ATGXC"), "'X' at position 4 isn't a DNA base"),
                 (seq("rna", "AUG", op="complement"), "complement needs DNA"),
                 (seq("protein", "MKV", op="translate"), "proteins only show"),
                 (seq("dna", "ATGGCC", op="mutate"), "mutate needs mutation"),
                 (seq("dna", "ATGGCC", op="mutate", mutation={"kind": "substitution", "position": 4, "base": "G"}),
                  "position 4 is already G"),
                 (seq("dna", "ATGGCC", op="mutate", mutation={"kind": "deletion", "position": 10}),
                  "position 10 is past the end")]
        for visual, message in cases:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_visual(visual)
        validate_visual(seq("dna", "ATGGCCTTTAAAGGCTAA", op="translate"))


class GelTests(unittest.TestCase):
    def test_positions(self):
        ladder = [100, 1000, 10000]
        self.assertEqual(band_y(10000, ladder), 0)
        self.assertEqual(band_y(100, ladder), 1)
        self.assertAlmostEqual(band_y(1000, ladder), 0.5)
        self.assertLess(band_y(3000, ladder), band_y(2000, ladder))

    def test_out_of_range(self):
        with self.assertRaisesRegex(ValueError, "gel: lane 'B' has a 30000 bp band, outside the ladder \\(100–10000 bp\\)"):
            validate_visual({"primitive": "gel", "params": {"ladder": [100, 1000, 10000],
                                                             "lanes": [{"label": "B", "bands": [30000]}]}})


if __name__ == "__main__":
    unittest.main()
