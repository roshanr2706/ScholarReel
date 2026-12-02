"""DC resistor circuits and electric field lines. Pure Python: no Manim."""
import math


def _parallel(values):
    return 1 / sum(1 / r for r in values)


def solve_circuit(params):
    """{"req", "current", "each": [(I, V)] per resistor}."""
    voltage, ohms, topology = params["voltage"], [r["ohms"] for r in params["resistors"]], params["topology"]
    if topology == "series":
        req = sum(ohms)
        current = voltage / req
        each = [(current, current * r) for r in ohms]
    elif topology == "parallel":
        req = _parallel(ohms)
        current = voltage / req
        each = [(voltage / r, voltage) for r in ohms]
    else:  # R1 in series with the rest in parallel
        group = _parallel(ohms[1:])
        req = ohms[0] + group
        current = voltage / req
        across = current * group
        each = [(current, current * ohms[0])] + [(across / r, across) for r in ohms[1:]]
    return {"req": req, "current": current, "each": each}


def check_circuit(params):
    count, topology = len(params["resistors"]), params["topology"]
    if topology == "parallel" and count < 2:
        raise ValueError("circuit: parallel needs at least 2 resistors")
    if topology == "series_parallel" and count < 3:
        raise ValueError("circuit: series_parallel needs at least 3 resistors")
    labels = [r["label"] for r in params["resistors"]]
    for label in labels:
        if labels.count(label) > 1:
            raise ValueError(f"circuit: duplicate label {label}")
    result = solve_circuit(params)
    inputs = [params["voltage"]] + [r["ohms"] for r in params["resistors"]] + [v for pair in result["each"] for v in pair]
    if params.get("find", "resistance") == "current":
        return {"label": "current", "value": result["current"], "unit": "A", "inputs": inputs + [result["req"]]}
    return {"label": "equivalent resistance", "value": result["req"], "unit": "Ω", "inputs": inputs + [result["current"]]}


# Field lines ---------------------------------------------------------------------------------------------------

BOX = (3.6, 2.6)
STEP = 0.04


def _charge(c):
    return (1 if c["sign"] == "+" else -1) * c["magnitude"]


def field(charges, x, y):
    ex = ey = 0.0
    for c in charges:
        dx, dy = x - c["x"], y - c["y"]
        r2 = dx * dx + dy * dy
        if r2 < 1e-12:
            continue
        k = _charge(c) / r2 ** 1.5
        ex, ey = ex + k * dx, ey + k * dy
    return ex, ey


def check_field_lines(params):
    charges = params["charges"]
    for i in range(len(charges)):
        for j in range(i + 1, len(charges)):
            if math.hypot(charges[i]["x"] - charges[j]["x"], charges[i]["y"] - charges[j]["y"]) < 0.8:
                raise ValueError(f"field_lines: charges {i} and {j} are too close to draw (closer than 0.8)")


def _trace(charges, x, y, sign):
    points = [(x, y)]
    for _ in range(400):
        ex, ey = field(charges, x, y)
        norm = math.hypot(ex, ey)
        if norm < 1e-9:
            break
        mx, my = x + sign * STEP / 2 * ex / norm, y + sign * STEP / 2 * ey / norm
        ex, ey = field(charges, mx, my)
        norm = math.hypot(ex, ey)
        if norm < 1e-9:
            break
        x, y = x + sign * STEP * ex / norm, y + sign * STEP * ey / norm
        points.append((x, y))
        if abs(x) > BOX[0] or abs(y) > BOX[1]:
            break
        if any(math.hypot(x - c["x"], y - c["y"]) < 0.2 for c in charges if (_charge(c) < 0) == (sign > 0)):
            break
    return points


def field_lines(charges):
    """Lines start around the positive charges (8 per unit, at most 16) and follow E; with only negative charges they
    start there and follow -E, then are reversed so every line points along the field."""
    sources = [c for c in charges if c["sign"] == "+"]
    sign = 1
    if not sources:
        sources, sign = charges, -1
    lines = []
    for c in sources:
        count = min(16, 8 * c["magnitude"])
        for k in range(count):
            angle = 2 * math.pi * (k + 0.5) / count
            start = (c["x"] + 0.22 * math.cos(angle), c["y"] + 0.22 * math.sin(angle))
            line = _trace(charges, *start, sign)
            lines.append(line if sign > 0 else line[::-1])
    return lines
