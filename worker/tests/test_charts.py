import unittest
from worker.charts import PRESETS, P50, WIEN, format_si, hill, most_probable, nice_ticks, planck
from worker.engine import validate_visual


def visual(primitive, **params):
    return {"primitive": primitive, "params": params}


class TickTests(unittest.TestCase):
    def test_nice_ticks(self):
        self.assertEqual(nice_ticks(0, 87), [0, 20, 40, 60, 80, 100])
        self.assertEqual(nice_ticks(0, 4.6), [0, 1, 2, 3, 4, 5])
        self.assertEqual(nice_ticks(-12, 30), [-20, -10, 0, 10, 20, 30])

    def test_format_si(self):
        self.assertEqual(format_si(5e-7, "m"), "500 nm")
        self.assertEqual(format_si(2.5e-6, "m"), "2.5 µm")
        self.assertEqual(format_si(3000, "m"), "3 km")
        self.assertEqual(format_si(7, None), "7")


class BarChartTests(unittest.TestCase):
    def test_errors(self):
        bars = [{"label": "a", "value": 0}, {"label": "b", "value": 0}]
        with self.assertRaisesRegex(ValueError, "every value is 0"):
            validate_visual(visual("bar_chart", bars=bars))
        bars[0]["value"] = 3
        bars[1]["error"] = -1
        with self.assertRaisesRegex(ValueError, "error must be ≥ 0"):
            validate_visual(visual("bar_chart", bars=bars))
        del bars[1]["error"]
        with self.assertRaisesRegex(ValueError, "highlight 5 is past the last bar"):
            validate_visual(visual("bar_chart", bars=bars, highlight=5))


class ScaleBarTests(unittest.TestCase):
    def test_range(self):
        with self.assertRaisesRegex(ValueError, "marker 'X' at 15 is outside the ph scale"):
            validate_visual(visual("scale_bar", kind="ph", markers=[{"label": "X", "value": 15}]))
        with self.assertRaisesRegex(ValueError, r"marker 'X' at 1e5 m is outside the em_spectrum scale \(1e-12–1000 m\)"):
            validate_visual(visual("scale_bar", kind="em_spectrum", markers=[{"label": "X", "value": 1e5}]))
        with self.assertRaisesRegex(ValueError, "custom_log needs range with 0 < min < max"):
            validate_visual(visual("scale_bar", kind="custom_log", markers=[{"label": "X", "value": 3}]))
        validate_visual(visual("scale_bar", kind="custom_log", markers=[{"label": "X", "value": 3}],
                               range={"min": 1, "max": 1000}, unit="Hz"))


class PresetTests(unittest.TestCase):
    def test_curves_stay_inside_axes(self):
        for kind, preset in PRESETS.items():
            x, y = preset["x"], preset["y"]
            for curve in preset["curves"]:
                for px, py in curve:
                    self.assertTrue(x["min"] - 1e-9 <= px <= x["max"] + 1e-9, kind)
                    self.assertTrue(y["min"] - 1e-9 <= py <= y["max"] + 1e-9, (kind, px, py))

    def test_physics(self):
        self.assertAlmostEqual(WIEN / 5000 * 1e9, 580, delta=5)
        peak = max(range(300, 1000), key=lambda nm: planck(nm, 5000))
        self.assertAlmostEqual(peak, 580, delta=5)
        self.assertAlmostEqual(hill(P50), 50)
        self.assertAlmostEqual(most_probable(300), 422, delta=2)

    def test_phase_names(self):
        with self.assertRaisesRegex(ValueError, "heating_curve has no phase 'peak'; use one of solid, melting"):
            validate_visual(visual("preset_graph", kind="heating_curve", highlight="peak"))
        for kind, preset in PRESETS.items():
            for phase in preset["phases"]:
                validate_visual(visual("preset_graph", kind=kind, highlight=phase))


if __name__ == "__main__":
    unittest.main()
