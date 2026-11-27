import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.mechanics import check_free_body, net_force


def f(name, magnitude, angle):
    return {"name": name, "magnitude": magnitude, "angleDeg": angle}


def fb(obj, forces, incline=None, **extra):
    params = {"object": obj, "forces": forces, **extra}
    if incline is not None:
        params["inclineDeg"] = incline
    return params


FLAT = [f("gravity", 10, 270), f("normal", 10, 90), f("applied", 6, 0), f("friction", 2, 180)]


def beat_fb(narration, claimed):
    return {"segment": "walkthrough", "narration": narration,
            "visual": {"primitive": "free_body", "params": fb("box", FLAT, showNet=True, claimed=claimed)}}


class NetForceTests(unittest.TestCase):
    def test_net_force(self):
        magnitude, angle = net_force(FLAT)
        self.assertAlmostEqual(magnitude, 4.0)
        self.assertAlmostEqual(angle, 0.0)
        magnitude, angle = net_force([f("applied", 3, 0), f("tension", 4, 90)])
        self.assertAlmostEqual(magnitude, 5.0)
        self.assertAlmostEqual(angle, 53.1301, places=3)
        self.assertEqual(net_force([f("gravity", 10, 270), f("normal", 10, 90)])[0], 0.0)

    def test_angle_is_in_range(self):
        self.assertAlmostEqual(net_force([f("applied", 2, 0), f("tension", 2, 270)])[1], 315.0)


class DirectionTests(unittest.TestCase):
    def test_direction_rules(self):
        with self.assertRaisesRegex(ValueError, r"free_body: gravity must point straight down \(270°\)"):
            check_free_body(fb("box", [f("gravity", 10, 260)]))
        with self.assertRaisesRegex(ValueError, r"free_body: the normal force must be perpendicular to the surface \(120°\)"):
            check_free_body(fb("block_on_incline", [f("normal", 8, 90)], incline=30))
        with self.assertRaisesRegex(ValueError, r"perpendicular to the surface \(90°\)"):
            check_free_body(fb("box", [f("normal", 8, 100)]))
        with self.assertRaisesRegex(ValueError, "free_body: friction must point along the surface"):
            check_free_body(fb("block_on_incline", [f("friction", 5, 0)], incline=30))
        check_free_body(fb("block_on_incline", [f("gravity", 10, 270), f("normal", 8.66, 120), f("friction", 5, 30)], incline=30))
        check_free_body(fb("block_on_incline", [f("friction", 5, 210)], incline=30))
        check_free_body(fb("box", [f("gravity", 10, 269.5), f("friction", 1, 180)]))

    def test_counts_and_incline(self):
        with self.assertRaisesRegex(ValueError, "free_body: only one gravity force"):
            check_free_body(fb("box", [f("gravity", 10, 270), f("gravity", 5, 270)]))
        with self.assertRaisesRegex(ValueError, "free_body: block_on_incline needs inclineDeg"):
            check_free_body(fb("block_on_incline", [f("gravity", 10, 270)]))
        with self.assertRaisesRegex(ValueError, "free_body: inclineDeg only applies to block_on_incline"):
            check_free_body(fb("box", [f("gravity", 10, 270)], incline=30))

    def test_derived(self):
        derived = check_free_body(fb("box", FLAT))
        self.assertEqual((derived["label"], derived["unit"]), ("net force", "N"))
        self.assertAlmostEqual(derived["value"], 4.0)
        self.assertEqual(derived["inputs"], [10, 10, 6, 2])


class ClaimTests(unittest.TestCase):
    def test_narration_claim_end_to_end(self):  # Review Focus 1
        check_beat(0, beat_fb("Gravity and the normal force cancel at 10 newtons each, 6 newtons push right, "
                              "2 newtons of friction resist, so 4 newtons net.", 4))
        with self.assertRaisesRegex(ValueError, "claimed net force 6 N, computed 4 N"):
            check_beat(0, beat_fb("So 6 newtons net.", 6))

    def test_schema(self):
        validate_visual({"primitive": "free_body", "params": fb("box", FLAT, showNet=True)})
        with self.assertRaises(ValueError):
            validate_visual({"primitive": "free_body", "params": fb("box", [f("magic", 1, 0)])})
