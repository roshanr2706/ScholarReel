import math
import unittest
from worker.curves import FAMILIES, best_fit, check_plot, sample, value_at, visible_runs
from worker.engine import validate_visual


def plot(curve=None, x=(0, 10), y=(0, 10), x_scale="linear", y_scale="linear", markers=None):
    params = {"x": {"label": "time", "unit": "s", "min": x[0], "max": x[1], "scale": x_scale},
              "y": {"label": "speed", "unit": "m/s", "min": y[0], "max": y[1], "scale": y_scale},
              "curves": [curve or {"family": "linear", "coef": {"m": 1, "b": 0}}]}
    if markers:
        params["markers"] = markers
    return params


class CurveTests(unittest.TestCase):
    def test_sampling_and_fit(self):
        mm = {"family": "michaelis_menten", "coef": {"vmax": 10, "km": 2}}
        self.assertAlmostEqual(value_at(mm, 2), 5.0)
        self.assertEqual(len(sample(mm, 0, 20)), 200)
        self.assertEqual(tuple(round(v, 6) for v in best_fit([[0, 1], [1, 3], [2, 5]])), (2.0, 1.0))
        self.assertAlmostEqual(value_at({"family": "points", "points": [[0, 1], [1, 3], [2, 5]], "fit": True}, 3), 7.0)

    def test_every_family_evaluates(self):
        coefs = {"linear": {"m": 1, "b": 0}, "quadratic": {"a": 1, "b": 0, "c": 0}, "power": {"a": 1, "n": 2},
                 "exponential": {"a": 1, "k": 0.1}, "logistic": {"K": 10, "r": 1, "x0": 5},
                 "sine": {"A": 1, "k": 1, "phase": 0, "offset": 0}, "inverse": {"a": 1},
                 "gaussian": {"a": 1, "mu": 0, "sigma": 1}, "michaelis_menten": {"vmax": 1, "km": 1}}
        self.assertEqual(set(coefs), set(FAMILIES))
        for family, coef in coefs.items():
            self.assertTrue(math.isfinite(value_at({"family": family, "coef": coef}, 1.0)), family)
        self.assertAlmostEqual(value_at({"family": "logistic", "coef": coefs["logistic"]}, 5), 5.0)

    def test_asymptote_and_overflow_do_not_raise(self):
        pts = sample({"family": "inverse", "coef": {"a": 1}}, -2, 2)
        self.assertTrue(all(math.isfinite(y) for _, y in pts))
        sample({"family": "exponential", "coef": {"a": 1, "k": 900}}, 0, 10)
        self.assertTrue(math.isnan(value_at({"family": "inverse", "coef": {"a": 1}}, 0)))
        check_plot(plot({"family": "inverse", "coef": {"a": 1}}, x=(-2, 2), y=(-5, 5)))
        check_plot(plot({"family": "exponential", "coef": {"a": 1, "k": 900}}, x=(-1, 0.01), y=(0, 10)))

    def test_runs_split_at_an_asymptote_even_when_both_sides_are_in_range(self):  # review: 1/x was joined across x=0
        params = plot({"family": "inverse", "coef": {"a": 1}}, x=(-5, 5), y=(-50, 50))
        runs = visible_runs(params["curves"][0], params["x"], params["y"], 240)
        self.assertEqual(len(runs), 2)
        for run in runs:
            xs = [px for px, _ in run]
            self.assertTrue(max(xs) < 0 or min(xs) > 0)

    def test_smooth_curve_is_one_run(self):
        params = plot({"family": "quadratic", "coef": {"a": 1, "b": 0, "c": 0}}, x=(-3, 3), y=(0, 9))
        self.assertEqual(len(visible_runs(params["curves"][0], params["x"], params["y"], 240)), 1)

    def test_log_axis_samples_evenly_in_log_space(self):
        xs = [x for x, _ in sample({"family": "linear", "coef": {"m": 1, "b": 0}}, 1, 1000, n=4, log_x=True)]
        self.assertEqual([round(x) for x in xs], [1, 10, 100, 1000])

    def test_invisible_curve_and_bad_axes(self):
        with self.assertRaisesRegex(ValueError, r"plot: curve 0 never shows inside the y axis \(0–10\)"):
            check_plot(plot({"family": "linear", "coef": {"m": 0, "b": 500}}))
        with self.assertRaisesRegex(ValueError, "plot: log x axis needs min > 0"):
            check_plot(plot(x=(0, 10), x_scale="log"))
        with self.assertRaisesRegex(ValueError, "plot: y min must be below max"):
            check_plot(plot(y=(5, 5)))
        with self.assertRaisesRegex(ValueError, r"plot: curve 0 \(logistic\) needs K, r, x0"):
            check_plot(plot({"family": "logistic", "coef": {"K": 1}}))
        with self.assertRaisesRegex(ValueError, r"needs m, b"):
            check_plot(plot({"family": "linear", "coef": {"m": 1, "b": 0, "z": 2}}))
        with self.assertRaisesRegex(ValueError, "plot: curve 0 .gaussian. needs sigma > 0"):
            check_plot(plot({"family": "gaussian", "coef": {"a": 1, "mu": 5, "sigma": 0}}))

    def test_points_and_markers(self):
        with self.assertRaisesRegex(ValueError, "plot: point 1 of curve 0 is outside the axes"):
            check_plot(plot({"family": "points", "points": [[1, 1], [20, 1]]}))
        with self.assertRaisesRegex(ValueError, "plot: marker 0 is outside the x axis"):
            check_plot(plot(markers=[{"kind": "vline", "x": 12}]))
        with self.assertRaisesRegex(ValueError, "plot: marker 0 points at curve 2, which doesn't exist"):
            check_plot(plot(markers=[{"kind": "point", "x": 2, "curve": 2}]))
        with self.assertRaisesRegex(ValueError, "plot: marker 0 needs x"):
            check_plot(plot(markers=[{"kind": "point"}]))
        check_plot(plot(markers=[{"kind": "point", "x": 2, "label": "here"}, {"kind": "hline", "y": 4},
                                 {"kind": "area", "from": 1, "to": 3}]))

    def test_schema_and_check_run_through_validate_visual(self):
        validate_visual({"primitive": "plot", "params": plot()})
        with self.assertRaisesRegex(ValueError, "never shows"):
            validate_visual({"primitive": "plot", "params": plot({"family": "linear", "coef": {"m": 0, "b": 500}})})


if __name__ == "__main__":
    unittest.main()
