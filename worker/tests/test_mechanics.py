import unittest
from worker.checks import check_beat
from worker.engine import validate_visual
from worker.mechanics import check_free_body, collide, net_force, oscillator_state, resultant, trajectory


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


def vec(label, magnitude, angle):
    return {"label": label, "magnitude": magnitude, "angleDeg": angle}


class VectorProjectileTests(unittest.TestCase):
    def test_resultant(self):
        m, a = resultant([vec("A", 3, 0), vec("B", 4, 90)])
        self.assertAlmostEqual(m, 5)
        self.assertAlmostEqual(a, 53.13, places=2)
        self.assertEqual(resultant([vec("A", 3, 0), vec("B", 3, 180)]), (0.0, 0.0))

    def test_trajectories(self):
        path = trajectory(20, 30)
        self.assertAlmostEqual(path["range"], 35.3, places=1)
        self.assertAlmostEqual(path["max_height"], 5.10, places=2)
        self.assertAlmostEqual(path["flight_time"], 2.04, places=2)
        flat = trajectory(10, 0, 20)
        self.assertAlmostEqual(flat["flight_time"], 2.02, places=2)
        self.assertAlmostEqual(flat["range"], 20.2, places=1)
        with self.assertRaisesRegex(ValueError, "never leaves it"):
            validate_visual({"primitive": "projectile", "params": {"v0": 10, "angleDeg": 0}})

    def test_filler_bytes_are_refused(self):  # a live reel drew eight 00 bytes as "a buffer"
        with self.assertRaisesRegex(ValueError, "every byte is 00, which shows nothing"):
            validate_visual({"primitive": "byte_row", "params": {"bytes": ["00"] * 8, "startAddress": 4096}})
        validate_visual({"primitive": "byte_row", "params": {"bytes": ["12", "34", "56", "78"], "startAddress": 4096}})
        validate_visual({"primitive": "byte_row", "params": {"bytes": ["ff"], "startAddress": 0}})

    def test_claims(self):
        check_beat(0, {"segment": "concept", "narration": "It lands 35.3 meters away.",
                       "visual": {"primitive": "projectile", "params": {"v0": 20, "angleDeg": 30, "claimed": 35.3}}})
        with self.assertRaisesRegex(ValueError, "claimed resultant 7 N, computed 5 N"):
            check_beat(0, {"segment": "concept", "narration": "Together they make 7 newtons.",
                           "visual": {"primitive": "vector_add",
                                      "params": {"vectors": [vec("A", 3, 0), vec("B", 4, 90)], "unit": "N", "claimed": 7}}})


def bodies(m1, v1, m2, v2):
    return [{"label": "A", "mass": m1, "velocity": v1}, {"label": "B", "mass": m2, "velocity": v2}]


class CollisionEnergyOscillatorTests(unittest.TestCase):
    def test_collisions(self):
        self.assertEqual(collide(1, 3, 1, 0, "elastic")[:2], (0.0, 3.0))
        v1, v2, lost = collide(2, 3, 1, 0, "elastic")
        self.assertAlmostEqual(v1, 1)
        self.assertAlmostEqual(v2, 4)
        self.assertAlmostEqual(lost, 0)
        v1, v2, lost = collide(2, 3, 1, 0, "perfectly_inelastic")
        self.assertEqual((v1, v2), (2.0, 2.0))
        self.assertAlmostEqual(lost, 3)
        with self.assertRaisesRegex(ValueError, "body 1 must move toward body 2"):
            validate_visual({"primitive": "collision", "params": {"bodies": bodies(1, 0, 1, 2), "type": "elastic"}})

    def test_energy_bars(self):
        snaps = [{"label": "top", "KE": 0, "PEg": 100}, {"label": "middle", "KE": 50, "PEg": 50},
                 {"label": "bottom", "KE": 80, "PEg": 0, "thermal": 20}]
        validate_visual({"primitive": "energy_bars", "params": {"snapshots": snaps}})
        snaps[2]["thermal"] = 0
        with self.assertRaisesRegex(ValueError, "'bottom' totals 80 J, but the first snapshot's 100 J plus 0 J"):
            validate_visual({"primitive": "energy_bars", "params": {"snapshots": snaps}})
        snaps[2]["work"] = -20
        validate_visual({"primitive": "energy_bars", "params": {"snapshots": snaps}})

    def test_oscillator_phases(self):
        self.assertEqual(oscillator_state("0"), {"x": 1, "v": 0, "a": -1})
        self.assertEqual(oscillator_state("quarter")["v"], -1)
        self.assertEqual(oscillator_state("half")["a"], 1)
        self.assertEqual(oscillator_state("three_quarter"), {"x": 0, "v": 1, "a": 0})
