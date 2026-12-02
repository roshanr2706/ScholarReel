import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.optics import describe, image, signed_focal


def solve(element, focal, do, ho=1):
    return image(element, signed_focal(element, focal), do, ho)


def rays(element, focal, do, **extra):
    return {"primitive": "ray_diagram",
            "params": {"element": element, "focal": focal, "objectDistance": do, "objectHeight": 2, **extra}}


class ImageTests(unittest.TestCase):
    def test_converging_lens(self):
        result = solve("converging_lens", 10, 15)
        self.assertAlmostEqual(result["di"], 30)
        self.assertAlmostEqual(result["m"], -2)
        self.assertTrue(result["real"])
        self.assertFalse(result["upright"])
        self.assertEqual(describe(result, "cm"), "30 cm, real, inverted, 2× bigger")

    def test_magnifier(self):
        result = solve("converging_lens", 10, 5)
        self.assertAlmostEqual(result["di"], -10)
        self.assertAlmostEqual(result["m"], 2)
        self.assertFalse(result["real"])
        self.assertTrue(result["upright"])

    def test_diverging_lens(self):
        result = solve("diverging_lens", 10, 15)
        self.assertAlmostEqual(result["di"], -6)
        self.assertAlmostEqual(result["m"], 0.4)

    def test_mirrors(self):
        self.assertAlmostEqual(solve("concave_mirror", 10, 30)["di"], 15)
        for do in (2, 10, 50):
            self.assertFalse(solve("convex_mirror", 10, do)["real"])

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "object is at the focal point"):
            validate_visual(rays("converging_lens", 10, 10))
        with self.assertRaisesRegex(ValueError, "the image is 20× farther than the object"):
            validate_visual(rays("converging_lens", 10, 10.5))

    def test_claims(self):
        check_beat(0, {"segment": "concept", "narration": "The image forms 30 centimeters behind the lens.",
                       "visual": rays("converging_lens", 10, 15, unit="cm", claimed=30)})
        with self.assertRaisesRegex(ValueError, "claimed magnification 2, computed -2"):
            check_beat(0, {"segment": "concept", "narration": "It is magnified 2 times.",
                           "visual": rays("converging_lens", 10, 15, find="magnification", claimed=2)})


if __name__ == "__main__":
    unittest.main()
