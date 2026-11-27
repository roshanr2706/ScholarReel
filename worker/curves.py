"""Whitelisted curve families for the plot primitive. Pure Python + numpy: no Manim, nothing evaluated from strings."""
import math
import numpy as np

FAMILIES = {
    "linear": (("m", "b"), lambda c, x: c["m"] * x + c["b"]),
    "quadratic": (("a", "b", "c"), lambda c, x: c["a"] * x ** 2 + c["b"] * x + c["c"]),
    "power": (("a", "n"), lambda c, x: c["a"] * np.power(x, c["n"])),
    "exponential": (("a", "k"), lambda c, x: c["a"] * np.exp(c["k"] * x)),
    "logistic": (("K", "r", "x0"), lambda c, x: c["K"] / (1 + np.exp(-c["r"] * (x - c["x0"])))),
    "sine": (("A", "k", "phase", "offset"), lambda c, x: c["A"] * np.sin(c["k"] * x + c["phase"]) + c["offset"]),
    "inverse": (("a",), lambda c, x: c["a"] / x),
    "gaussian": (("a", "mu", "sigma"), lambda c, x: c["a"] * np.exp(-((x - c["mu"]) ** 2) / (2 * c["sigma"] ** 2))),
    "michaelis_menten": (("vmax", "km"), lambda c, x: c["vmax"] * x / (c["km"] + x)),
}
VISIBLE_SHARE = 0.2


def best_fit(points):
    """Least-squares line through the points: (m, b)."""
    xs, ys = np.array([p[0] for p in points], float), np.array([p[1] for p in points], float)
    if np.ptp(xs) == 0:
        raise ValueError("plot: a best-fit line needs points at different x values")
    m, b = np.polyfit(xs, ys, 1)
    return float(m), float(b)


def _evaluate(curve, xs):
    xs = np.asarray(xs, dtype=float)
    with np.errstate(all="ignore"):
        if curve["family"] == "points":
            if curve.get("fit"):
                m, b = best_fit(curve["points"])
                return m * xs + b
            pts = sorted(curve["points"])
            px, py = [p[0] for p in pts], [p[1] for p in pts]
            return np.where((xs >= px[0]) & (xs <= px[-1]), np.interp(xs, px, py), np.nan)
        ys = FAMILIES[curve["family"]][1](curve["coef"], xs)
    return np.where(np.isfinite(ys), ys, np.nan)


def value_at(curve, x):
    """The curve's y at x, or nan where it isn't defined or finite."""
    return float(_evaluate(curve, [x])[0])


def sample(curve, x_min, x_max, n=200, log_x=False):
    """n points across the x range (evenly in log space for a log axis), dropping undefined or infinite values."""
    xs = np.logspace(math.log10(x_min), math.log10(x_max), n) if log_x else np.linspace(x_min, x_max, n)
    ys = _evaluate(curve, xs)
    return [(float(x), float(y)) for x, y in zip(xs, ys) if math.isfinite(y)]


def visible_runs(curve, x_axis, y_axis, n=240):
    """The curve's samples inside the y axis, split into separately drawn runs wherever it leaves the axis
    or jumps more than half the y span between neighbours (an asymptote with both sides in range)."""
    log_y = y_axis.get("scale") == "log"
    height = (lambda v: math.log10(v)) if log_y else (lambda v: v)
    span = height(y_axis["max"]) - height(y_axis["min"])
    runs, run = [], []
    for vx, vy in sample(curve, x_axis["min"], x_axis["max"], n, x_axis.get("scale") == "log"):
        if not (y_axis["min"] <= vy <= y_axis["max"] and (not log_y or vy > 0)):
            if run:
                runs.append(run)
            run = []
            continue
        if run and abs(height(vy) - height(run[-1][1])) > span / 2:
            runs.append(run)
            run = []
        run.append((vx, vy))
    if run:
        runs.append(run)
    return runs


def _check_axis(name, axis):
    if axis["min"] >= axis["max"]:
        raise ValueError(f"plot: {name} min must be below max")
    if axis.get("scale") == "log" and axis["min"] <= 0:
        raise ValueError(f"plot: log {name} axis needs min > 0")


def _inside(axis, value):
    return axis["min"] <= value <= axis["max"]


def check_plot(params):
    x, y = params["x"], params["y"]
    _check_axis("x", x)
    _check_axis("y", y)
    curves = params["curves"]
    for i, curve in enumerate(curves):
        family = curve["family"]
        if family == "points":
            points = curve.get("points")
            if not points or len(points) < 2:
                raise ValueError(f"plot: curve {i} (points) needs at least 2 points")
            for j, (px, py) in enumerate(points):
                if not (_inside(x, px) and _inside(y, py)):
                    raise ValueError(f"plot: point {j} of curve {i} is outside the axes")
            if curve.get("fit"):
                best_fit(points)
            continue
        names = FAMILIES[family][0]
        if set(curve.get("coef", {})) != set(names):
            raise ValueError(f"plot: curve {i} ({family}) needs {', '.join(names)}")
        if family == "gaussian" and curve["coef"]["sigma"] <= 0:
            raise ValueError(f"plot: curve {i} (gaussian) needs sigma > 0")
        if family == "michaelis_menten" and curve["coef"]["km"] < 0:
            raise ValueError(f"plot: curve {i} (michaelis_menten) needs km ≥ 0")
        n = 200
        visible = [p for p in sample(curve, x["min"], x["max"], n, x.get("scale") == "log") if _inside(y, p[1])]
        if len(visible) < VISIBLE_SHARE * n:
            raise ValueError(f"plot: curve {i} never shows inside the y axis ({y['min']:g}–{y['max']:g})")
    for k, marker in enumerate(params.get("markers", [])):
        kind = marker["kind"]
        need = {"point": ("x",), "vline": ("x",), "hline": ("y",), "area": ("from", "to")}[kind]
        for key in need:
            if key not in marker:
                raise ValueError(f"plot: marker {k} needs {key}")
        for key in ("x", "from", "to"):
            if key in need and not _inside(x, marker[key]):
                raise ValueError(f"plot: marker {k} is outside the x axis")
        if kind == "hline" and not _inside(y, marker["y"]):
            raise ValueError(f"plot: marker {k} is outside the y axis")
        if kind == "area" and marker["from"] >= marker["to"]:
            raise ValueError(f"plot: marker {k} needs from below to")
        if kind in ("point", "area") and marker.get("curve", 0) >= len(curves):
            raise ValueError(f"plot: marker {k} points at curve {marker.get('curve', 0)}, which doesn't exist")
