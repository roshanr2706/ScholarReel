"""Physical chemistry the primitives draw: reaction energy profiles, titrations, ICE tables and phase diagrams.
Pure Python: no Manim."""
import math
from .numbers import canonical_unit, fmt

PLATEAU = 0.12  # the reactant and product levels run flat over this much of the progress axis at each end


def _ease(a, b, t):
    return a + (b - a) * (1 - math.cos(math.pi * t)) / 2


def _path(levels, samples=40):
    """Points through the extrema levels: flat ends, then cosine easing (zero slope at every extremum)."""
    xs = [0.0] + [PLATEAU + (1 - 2 * PLATEAU) * i / (len(levels) - 1) for i in range(len(levels))] + [1.0]
    ys = [levels[0]] + list(levels) + [levels[-1]]
    points = []
    for i in range(len(xs) - 1):
        for j in range(samples):
            t = j / samples
            points.append((xs[i] + (xs[i + 1] - xs[i]) * t, _ease(ys[i], ys[i + 1], t)))
    points.append((1.0, levels[-1]))
    extrema = list(zip(xs[1:-1], levels))
    return points, extrema


def energy_profile(params):
    """{"points", "extrema": [(x, E)], "catalysed": points or None, "catalysed_peak", "dH", "peaks": [E]}."""
    react, prod = params["reactant"]["energy"], params["product"]["energy"]
    d_h = prod - react
    levels = [react, react + params["ea"]]
    for index, mid in enumerate(params.get("intermediates", [])):
        if not mid["energy"] < levels[-1]:
            raise ValueError(f"energy_diagram: intermediate {index} must sit below the peaks around it")
        levels += [mid["energy"], mid["energy"] + mid["ea"]]
    if not levels[-1] > prod:
        if params.get("intermediates"):
            raise ValueError("energy_diagram: the last peak must be above the products")
        raise ValueError(f"energy_diagram: the peak must be above the products (Ea must exceed ΔH = {fmt(d_h)})")
    levels.append(prod)
    points, extrema = _path(levels)
    catalysed = peak = None
    if "catalysedEa" in params:
        if params["catalysedEa"] >= params["ea"]:
            raise ValueError("energy_diagram: catalysedEa must be below ea")
        if react + params["catalysedEa"] <= prod:
            raise ValueError("energy_diagram: the catalysed peak must be above the products too")
        catalysed, cat_extrema = _path([react, react + params["catalysedEa"], prod])
        peak = cat_extrema[1]
    return {"points": points, "extrema": extrema, "catalysed": catalysed, "catalysed_peak": peak, "dH": d_h,
            "peaks": levels[1:-1:2]}


def check_energy_diagram(params):
    profile = energy_profile(params)
    unit = params.get("unit", "kJ/mol")
    inputs = [params["reactant"]["energy"], params["product"]["energy"], params["ea"], *profile["peaks"]]
    inputs += [params["catalysedEa"]] if "catalysedEa" in params else []
    inputs += [v for mid in params.get("intermediates", []) for v in (mid["energy"], mid["ea"])]
    return {"label": "ΔH", "value": profile["dH"], "unit": canonical_unit(unit), "inputs": inputs}
