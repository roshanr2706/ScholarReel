import unittest
from worker.atoms import (TRENDS, boxes, configuration, group_of, notation, period_of, position, unpaired)
from worker.checks import check_beat
from worker.engine import validate_visual


def text(segments):
    return "".join(t if kind == "base" else t for t, kind in segments)


class ConfigurationTests(unittest.TestCase):
    def test_exceptions_and_ions(self):
        self.assertEqual(text(notation(configuration("Cr"))), "[Ar] 3d5 4s1")
        self.assertEqual(notation(configuration("Cu")), [("[Ar]", "base"), (" 3d", "base"), ("10", "sup"),
                                                         (" 4s", "base"), ("1", "sup")])
        self.assertEqual(text(notation(configuration("Fe", 3))), "[Ar] 3d5")  # 4s empties first
        self.assertEqual(text(notation(configuration("Fe"))), "[Ar] 3d6 4s2")
        self.assertEqual(text(notation(configuration("O"))), "1s2 2s2 2p4")
        self.assertEqual(configuration("N", -3), configuration("Ne"))
        self.assertEqual(text(notation(configuration("Na", 1))), "1s2 2s2 2p6")
        self.assertEqual(text(notation(configuration("Au"))), "[Xe] 4f14 5d10 6s1")

    def test_hund_and_unpaired(self):
        self.assertEqual(boxes(1, 4), ["ud", "u", "u"])
        self.assertEqual(boxes(2, 6), ["ud", "u", "u", "u", "u"])
        self.assertEqual(unpaired(configuration("O")), 2)
        self.assertEqual(unpaired(configuration("Fe")), 4)
        self.assertEqual(unpaired(configuration("Cr")), 6)
        self.assertEqual(unpaired(configuration("Fe", 3)), 5)

    def test_positions(self):
        self.assertEqual(position("H"), (1, 1, "s"))
        self.assertEqual(position("He"), (1, 18, "s"))
        self.assertEqual(position("Fe"), (4, 8, "d"))
        self.assertEqual(position("Al"), (3, 13, "p"))
        self.assertEqual(position("Ce")[0], 8)
        self.assertEqual(position("U")[0], 9)
        self.assertEqual(position("Hf"), (6, 4, "d"))
        self.assertEqual(position("Og"), (7, 18, "p"))
        self.assertEqual((group_of("Cl"), period_of("Cl")), (17, 3))
        self.assertIsNone(group_of("Nd"))
        self.assertEqual(period_of("Nd"), 6)
        self.assertEqual(TRENDS["atomic_radius"], ("left", "down"))

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "orbital_diagram: 'Xx' isn't an element"):
            configuration("Xx")
        with self.assertRaisesRegex(ValueError, "Li with charge 4 has no electrons left"):
            configuration("Li", 4)
        with self.assertRaisesRegex(ValueError, r"past Rn \(86\)"):
            configuration("Fr")
        with self.assertRaisesRegex(ValueError, "periodic_table: 'Qq' isn't an element"):
            validate_visual({"primitive": "periodic_table", "params": {"highlight": ["Qq"]}})
        with self.assertRaisesRegex(ValueError, "give highlight, group, period, block or trend"):
            validate_visual({"primitive": "periodic_table", "params": {"label": "the table"}})

    def test_unpaired_claim(self):
        beat = {"segment": "concept", "narration": "Iron has four unpaired electrons.",
                "visual": {"primitive": "orbital_diagram", "params": {"element": "Fe", "claimed": 4}}}
        check_beat(0, beat)
        beat["visual"]["params"]["claimed"] = 2
        with self.assertRaisesRegex(ValueError, "claimed unpaired electrons 2, computed 4"):
            check_beat(0, beat)


if __name__ == "__main__":
    unittest.main()
