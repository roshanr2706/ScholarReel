import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.waves import superpose_amplitude, wave_samples


def wave(**params):
    return {"primitive": "wave", "params": params}


class WaveTests(unittest.TestCase):
    def test_standing(self):
        data = wave_samples({"mode": "standing", "amplitude": 0.1, "length": 1.2, "harmonic": 3})
        self.assertAlmostEqual(data["wavelength"], 0.8)
        self.assertEqual(len(data["nodes"]), 4)
        self.assertEqual(len(data["antinodes"]), 3)

    def test_superposition(self):
        self.assertAlmostEqual(superpose_amplitude(0.2, 1, 0.2, 1, 0), 0.4)
        self.assertAlmostEqual(superpose_amplitude(0.2, 1, 0.2, 1, 180), 0.0)
        self.assertAlmostEqual(superpose_amplitude(0.3, 1, 0.1, 1.1, 0), 0.4, places=2)

    def test_errors(self):
        cases = [(wave(mode="traveling", amplitude=1), "need wavelength"),
                 (wave(mode="standing", amplitude=1, length=2), "standing needs length and harmonic"),
                 (wave(mode="superpose", amplitude=1, wavelength=1), "superpose needs second"),
                 (wave(mode="standing", amplitude=1, length=2, harmonic=2, frequency=5), "frequency only for traveling")]
        for visual, message in cases:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_visual(visual)

    def test_claims(self):
        check_beat(0, {"segment": "concept", "narration": "So each wavelength is 0.8 meters.",
                       "visual": wave(mode="standing", amplitude=0.1, length=1.2, harmonic=3, claimed=0.8)})
        with self.assertRaisesRegex(ValueError, "claimed speed 250 m/s, computed 340 m/s"):
            check_beat(0, {"segment": "concept", "narration": "It moves at 250 meters per second.",
                           "visual": wave(mode="traveling", amplitude=1, wavelength=0.5, frequency=680, claimed=250)})


if __name__ == "__main__":
    unittest.main()
