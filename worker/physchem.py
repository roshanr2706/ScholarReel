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


# Phase diagrams ------------------------------------------------------------------------------------------------
# Drawn the way textbooks do, not to scale: real T (°C) and P (atm) map piecewise-linearly (P in log) onto a 0-1
# square, with knots at the key points, so the triple point, normal melting and boiling points and the critical
# point all sit where the curves pass through them.

def _interp(knots, value, log=False):
    f = math.log10 if log else (lambda v: v)
    xs, ys = [f(k) for k, _ in knots], [s for _, s in knots]
    v = f(value)
    for i in range(len(xs) - 1):
        if xs[i] <= v <= xs[i + 1] or i == len(xs) - 2:
            return ys[i] + (ys[i + 1] - ys[i]) * (v - xs[i]) / (xs[i + 1] - xs[i])
    return ys[0]


def _quadratic(points):
    """v(u) through three points (Lagrange), for a smooth vaporisation curve."""
    (x0, y0), (x1, y1), (x2, y2) = points

    def curve(u):
        return (y0 * (u - x1) * (u - x2) / ((x0 - x1) * (x0 - x2)) + y1 * (u - x0) * (u - x2) / ((x1 - x0) * (x1 - x2))
                + y2 * (u - x0) * (u - x1) / ((x2 - x0) * (x2 - x1)))
    return curve


class Substance:
    def __init__(self, name, t_knots, p_knots, log_p, triple, critical, sublimation_via, vapor_via, fusion_via,
                 t_unit, p_unit, t_ticks, p_ticks):
        self.name, self.t_knots, self.p_knots, self.log_p = name, t_knots, p_knots, log_p
        self.t_unit, self.p_unit, self.t_ticks, self.p_ticks = t_unit, p_unit, t_ticks, p_ticks
        self.t_range, self.p_range = (t_knots[0][0], t_knots[-1][0]), (p_knots[0][0], p_knots[-1][0])
        self.triple, self.critical = self.map(*triple), self.map(*critical)
        self.vapor = _quadratic([self.triple, self.map(*vapor_via), self.critical])
        ut, vt = self.triple
        su, sv = self.map(*sublimation_via)
        self.sub_slope = (vt - sv) / (ut - su)  # the sublimation curve is a line through the triple point
        fu, fv = self.map(*fusion_via)
        self.fusion_slope = (fu - ut) / (fv - vt)  # du per dv; negative leans left (water)

    def map(self, t, p):
        return _interp(self.t_knots, t), _interp(self.p_knots, p, self.log_p)

    def sublimation(self, u):
        return self.triple[1] - self.sub_slope * (self.triple[0] - u)

    def fusion(self, v):
        return self.triple[0] + self.fusion_slope * (v - self.triple[1])

    def phase(self, u, v, eps=0.006):
        (ut, vt), (uc, vc) = self.triple, self.critical
        if abs(u - ut) < eps and abs(v - vt) < eps:
            return "boundary:triple point"
        if u >= uc and v >= vc:
            return "supercritical"
        if v >= vt:
            uf = self.fusion(v)
            if abs(u - uf) < eps:
                return "boundary:solid/liquid"
            if u < uf:
                return "solid"
            if u <= uc:
                gap = v - self.vapor(u)
                if abs(gap) < eps:
                    return "boundary:liquid/gas"
                return "liquid" if gap > 0 else "gas"
            return "gas"
        if u < ut:
            gap = v - self.sublimation(u)
            if abs(gap) < eps:
                return "boundary:solid/gas"
            return "solid" if gap > 0 else "gas"
        gap = v - self.vapor(u) if u <= uc else -1
        return "gas" if gap < -eps else "boundary:liquid/gas"


PHASES = {
    "water": Substance("water", [(-50, 0.0), (0, 0.27), (0.01, 0.3), (100, 0.55), (374, 0.8), (450, 1.0)],
                       [(0.001, 0.0), (0.006, 0.18), (1, 0.45), (218, 0.78), (1000, 1.0)], True,
                       (0.01, 0.006), (374, 218), (-20, 0.00102), (100, 1), (0, 1), "°C", "atm",
                       [(0, "0"), (100, "100"), (374, "374")], [(0.006, "0.006"), (1, "1"), (218, "218")]),
    "co2": Substance("CO₂", [(-120, 0.0), (-78.5, 0.2), (-56.6, 0.35), (31, 0.8), (80, 1.0)],
                     [(0.1, 0.0), (1, 0.22), (5.11, 0.4), (72.8, 0.78), (1000, 1.0)], True,
                     (-56.6, 5.11), (31, 72.8), (-78.5, 1), (0, 34.9), (-40, 1000), "°C", "atm",
                     [(-78.5, "−78.5"), (-56.6, "−56.6"), (31, "31")], [(1, "1"), (5.11, "5.11"), (72.8, "72.8")]),
    "generic": Substance("generic", [(0, 0.0), (100, 1.0)], [(0, 0.0), (100, 1.0)], False,
                         (30, 25), (80, 78), (0, 3), (55, 45), (36, 100), None, None, [], []),
}


def phase_at(substance, t, p):
    s = PHASES[substance]
    return s.phase(*s.map(t, p))


def path_phases(substance, a, b, samples=400):
    """The phases met along a straight path (straight on the schematic diagram), boundaries left out."""
    s = PHASES[substance]
    (ua, va), (ub, vb) = s.map(a["T"], a["P"]), s.map(b["T"], b["P"])
    seen = []
    for i in range(samples + 1):
        t = i / samples
        phase = s.phase(ua + (ub - ua) * t, va + (vb - va) * t, eps=0)
        if not phase.startswith("boundary") and (not seen or seen[-1] != phase):
            seen.append(phase)
    return seen


def _in_range(substance, point):
    s = PHASES[substance]
    unit_t = f" {s.t_unit}" if s.t_unit else ""
    unit_p = f" {s.p_unit}" if s.p_unit else ""
    name = "generic" if substance == "generic" else s.name
    (t0, t1), (p0, p1) = s.t_range, s.p_range
    if not t0 <= point["T"] <= t1:
        raise ValueError(f"phase_diagram: point at {fmt(point['T'])}{unit_t} is outside the {name} diagram "
                         f"({fmt(t0)}–{fmt(t1)}{unit_t})".replace("-", "−"))
    if not p0 <= point["P"] <= p1:
        raise ValueError(f"phase_diagram: pressure {fmt(point['P'])}{unit_p} is outside the {name} diagram "
                         f"({fmt(p0)}–{fmt(p1)}{unit_p})")


def check_phase_diagram(params):
    substance = params["substance"]
    for point in ([params["point"]] if "point" in params else []) + params.get("path", []):
        _in_range(substance, point)
    if "path" in params and params["path"][0] == params["path"][1]:
        raise ValueError("phase_diagram: the path starts and ends at the same point")
    return None
