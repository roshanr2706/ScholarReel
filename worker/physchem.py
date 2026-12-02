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


# Titrations ----------------------------------------------------------------------------------------------------

KW = 1e-14


def titration_ph(acid, ka, ca, va, cb, vb):
    """pH of a monoprotic acid (ca M, va mL) after vb mL of strong base (cb M). Solves the charge balance
    [H+] + [Na+] = [OH-] + [A-] by bisection on log[H+]; [A-] = C·Ka/(Ka + [H+]), or C for a strong acid."""
    volume = va + vb
    total, sodium = ca * va / volume, cb * vb / volume

    def excess(log_h):
        h = 10 ** log_h
        base = total if acid == "strong" else total * ka / (ka + h)
        return h + sodium - KW / h - base

    low, high = -15.0, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        if excess(middle) > 0:
            high = middle
        else:
            low = middle
    return -(low + high) / 2


def titration(params):
    """{"veq" (mL), "ph_eq", "ph_half" (weak only), "ph_start", "curve": [(mL, pH)]}."""
    acid, ka = params["acid"], params.get("ka")
    ca, va, cb = params["acidConc"], params["acidVolume"], params["baseConc"]
    veq = ca * va / cb
    ph = lambda vb: titration_ph(acid, ka, ca, va, cb, vb)
    # Dense near equivalence, where the pH jumps.
    volumes = sorted({2 * veq * i / 120 for i in range(121)} | {veq * (1 + d / 400) for d in range(-40, 41)})
    curve = [(v, ph(v)) for v in volumes]
    return {"veq": veq, "ph_eq": ph(veq), "ph_half": ph(veq / 2) if acid == "weak" else None, "ph_start": ph(0),
            "curve": curve}


TITRATION_FIND = {"equivalence_ph": ("pH at equivalence", "ph_eq", None),
                  "half_equivalence_ph": ("pH at half-equivalence", "ph_half", None),
                  "equivalence_volume": ("equivalence volume", "veq", "mL")}


def check_titration(params):
    if params["acid"] == "weak" and "ka" not in params:
        raise ValueError("titration_curve: a weak acid needs ka")
    if params["acid"] == "strong" and "ka" in params:
        raise ValueError("titration_curve: a strong acid takes no ka")
    find = params.get("find", "equivalence_ph")
    if find == "half_equivalence_ph" and params["acid"] == "strong":
        raise ValueError("titration_curve: half-equivalence pH is only defined for a weak acid")
    result = titration(params)
    label, key, unit = TITRATION_FIND[find]
    inputs = [params["acidConc"], params["acidVolume"], params["baseConc"], result["veq"], result["ph_eq"],
              result["ph_start"]]
    if params["acid"] == "weak":
        inputs += [params["ka"], -math.log10(params["ka"]), result["ph_half"], result["veq"] / 2]
    return {"label": label, "value": result[key], "unit": unit, "inputs": inputs}


# ICE tables ----------------------------------------------------------------------------------------------------

def _in_k(formula):
    from .chem import parse_formula
    return parse_formula(formula).state not in ("s", "l")


def change_text(coef, sign):
    return f"{sign}{'' if coef == 1 else coef}x"


def solve_ice(reactants, products, k):
    """(x, rows): x is the shift toward products in M; rows are (formula, initial, change text, equilibrium) per species.
    Q(x) rises monotonically over the interval where every concentration stays >= 0, so bisection there finds the one
    physical root."""
    counted = [(item, -1) for item in reactants if _in_k(item["formula"])] + \
              [(item, 1) for item in products if _in_k(item["formula"])]
    high = min([item["initial"] / item["coef"] for item, sign in counted if sign < 0], default=math.inf)
    low = -min([item["initial"] / item["coef"] for item, sign in counted if sign > 0], default=math.inf)
    if high - low < 1e-15:
        if not any(item["initial"] > 0 for item, _ in counted):
            raise ValueError("ice_table: nothing can react: every initial concentration on both sides is 0")
        raise ValueError("ice_table: the reaction can't move either way: a reactant and a product both start at 0")

    def gap(x):
        total = -math.log(k)
        for item, sign in counted:
            c = item["initial"] + sign * item["coef"] * x
            if c <= 0:
                return -math.inf if sign > 0 else math.inf
            total += sign * item["coef"] * math.log(c)
        return total

    # A side with only solids and liquids doesn't bound x; widen until the root is bracketed.
    a, b = low, high
    step = 1.0
    while not math.isfinite(a):
        a = (b if math.isfinite(b) else 0.0) - step
        step *= 2
        if gap(a) > 0:
            a = -math.inf
    step = 1.0
    while not math.isfinite(b):
        b = a + step
        step *= 2
        if gap(b) < 0:
            b = math.inf
    for _ in range(200):
        middle = (a + b) / 2
        if gap(middle) > 0:
            b = middle
        else:
            a = middle
    x = (a + b) / 2
    rows = []
    for side, sign in ((reactants, -1), (products, 1)):
        for item in side:
            if _in_k(item["formula"]):
                rows.append((item["formula"], item["initial"], change_text(item["coef"], "−" if sign < 0 else "+"),
                             max(0.0, item["initial"] + sign * item["coef"] * x)))
            else:
                rows.append((item["formula"], None, None, None))
    return x, rows


def check_ice(params):
    from .chem import check_balance, parse_formula
    reactants, products = params["reactants"], params["products"]
    for item in reactants + products:
        try:
            parse_formula(item["formula"])
        except ValueError as error:
            raise ValueError(f"ice_table: {error}") from None
    try:
        check_balance(*([(item["coef"], item["formula"]) for item in side] for side in (reactants, products)))
    except ValueError as error:
        raise ValueError(f"ice_table: not balanced: {error}") from None
    x, rows = solve_ice(reactants, products, params["k"])
    inputs = [params["k"], x, abs(x)] + [v for _, i, _, e in rows if i is not None for v in (i, e)]
    find = params.get("find")
    if find is None:
        return {"label": "x", "value": x, "unit": "M", "inputs": inputs}
    match = [e for formula, _, _, e in rows if formula == find]
    if not match:
        raise ValueError(f"ice_table: find '{find}' isn't a species in the reaction")
    if match[0] is None:
        raise ValueError(f"ice_table: {find} is a solid or liquid, so it has no concentration")
    return {"label": f"[{find}] at equilibrium", "value": match[0], "unit": "M", "inputs": inputs}
