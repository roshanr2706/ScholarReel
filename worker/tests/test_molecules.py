import importlib.util
import unittest
from worker.checks import check_beat
from worker.engine import validate_visual

HAS_RDKIT = importlib.util.find_spec("rdkit") is not None
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"


def mol(smiles, **extra):
    return {"primitive": "molecule", "params": {"smiles": smiles, **extra}}


@unittest.skipUnless(HAS_RDKIT, "rdkit not installed")
class MoleculeTests(unittest.TestCase):
    def test_aspirin(self):
        from worker.molecules import layout, molar_mass, parse_smiles
        self.assertEqual(parse_smiles(ASPIRIN).GetNumHeavyAtoms(), 13)
        self.assertAlmostEqual(molar_mass(ASPIRIN), 180.16, places=1)
        data = layout(ASPIRIN)
        self.assertEqual(len(data["atoms"]), 13)
        self.assertEqual(sorted(label for *_, label in data["atoms"] if label), ["O", "O", "O", "OH"])

    def test_benzene_is_kekulized(self):
        from worker.molecules import layout
        bonds = layout("c1ccccc1")["bonds"]
        self.assertEqual(sorted(order for *_, order in bonds), [1, 1, 1, 2, 2, 2])

    def test_skeletal_and_full_labels(self):
        from worker.molecules import layout
        self.assertEqual([a[3] for a in layout("CCO")["atoms"]], [None, None, "OH"])
        self.assertEqual([a[3] for a in layout("C")["atoms"]], ["CH4"])
        full = layout("CCO", "full")["atoms"]
        self.assertEqual(len(full), 9)
        self.assertEqual(sorted(a[3] for a in full), ["C", "C", "H", "H", "H", "H", "H", "H", "O"])
        self.assertEqual(layout("[NH4+]")["atoms"][0][3], "NH4^+")

    def test_bonds_are_unit_length(self):
        from worker.molecules import layout
        data = layout(ASPIRIN)
        for a, b, _ in data["bonds"]:
            (_, x1, y1, _), (_, x2, y2, _) = data["atoms"][a], data["atoms"][b]
            self.assertAlmostEqual(((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5, 1.0, delta=0.15)

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "molecule: 'C1CC' isn't valid SMILES"):
            validate_visual(mol("C1CC"))
        with self.assertRaisesRegex(ValueError, "31 heavy atoms; at most 30 fit"):
            validate_visual(mol("C" * 31))
        with self.assertRaisesRegex(ValueError, "full style fits at most 12"):
            validate_visual(mol(ASPIRIN, style="full"))
        with self.assertRaisesRegex(ValueError, "highlight 9 is outside the 3 atoms"):
            validate_visual(mol("CCO", highlight=[9]))

    def test_molar_mass_claim(self):
        beat = {"segment": "concept", "narration": "Aspirin weighs about one hundred eighty grams per mole.",
                "visual": mol(ASPIRIN, claimed=180)}
        check_beat(0, beat)
        beat["visual"]["params"]["claimed"] = 150
        with self.assertRaisesRegex(ValueError, "claimed molar mass 150 g/mol, computed 180 g/mol"):
            check_beat(0, beat)


if __name__ == "__main__":
    unittest.main()
