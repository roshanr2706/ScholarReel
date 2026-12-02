"""Units as symbols that cancel, for dimensional analysis. Pure Python: no Manim.

Grammar: unit := side ("/" side)?, side := term (("·" | "*") term)*, term := name (" " qualifier)? ("^" -?digit)?.
A qualifier names what is counted, so "mol O2" and "mol H2O" are different units and never cancel each other.
"""
import re
from collections import Counter

_TERM = re.compile(r"^([A-Za-zµμΩ°%]+)(?: ([A-Za-z0-9()+\-]+))?(?:\^(-?\d))?$")
_SUPERS = str.maketrans({"²": "^2", "³": "^3", "⁻": "^-", "¹": "^1"})


def terms(text):
    """[(key, power, name, qualifier)] for one unit string, with denominator terms at negative power."""
    text = text.translate(_SUPERS).replace("^-^", "^-").strip()
    if not text:
        return []
    sides = text.split("/")
    if len(sides) > 2:
        raise ValueError(f"'{text}' has more than one '/'")
    out = []
    for sign, side in zip((1, -1), sides):
        for raw in re.split(r"\s*[·*]\s*", side.strip()):
            match = _TERM.match(raw.strip())
            if not match:
                raise ValueError(f"'{raw}' isn't a unit like g, mol H2O or m^2")
            name, qualifier, power = match[1], match[2], int(match[3] or 1)
            key = f"{name} {qualifier}" if qualifier else name
            out.append((key, sign * power, name, qualifier))
    return out


def parse_unit(text):
    counts = Counter()
    for key, power, *_ in terms(text):
        counts[key] += power
    return Counter({k: v for k, v in counts.items() if v})


def format_unit(counts):
    def side(items):
        return "·".join(k if p == 1 else f"{k}^{p}" for k, p in items)
    top = [(k, p) for k, p in counts.items() if p > 0]
    bottom = [(k, -p) for k, p in counts.items() if p < 0]
    if not top and not bottom:
        return "no unit"
    return (side(top) or "1") + (f"/{side(bottom)}" if bottom else "")


def _parse(text, where):
    try:
        return terms(text)
    except ValueError as error:
        raise ValueError(f"dimensional_analysis: {where}: {error}") from None


def convert(params):
    """(value, leftover units, struck) where struck holds (where, index) for every displayed term that cancels.
    where is "start" or (factor index, "num" | "den")."""
    value = params["start"]["value"]
    displayed = [("start", _parse(params["start"]["unit"], "start"))]
    running = parse_unit(params["start"]["unit"]) if displayed[0][1] else Counter()
    for index, factor in enumerate(params["factors"]):
        if factor["den"]["value"] == 0:
            raise ValueError(f"dimensional_analysis: factor {index} divides by zero")
        num, den = _parse(factor["num"]["unit"], f"factor {index}"), _parse(factor["den"]["unit"], f"factor {index}")
        change = Counter()
        for key, power, *_ in num:
            change[key] += power
        for key, power, *_ in den:
            change[key] -= power
        if not any(running.get(key, 0) * power < 0 for key, power in change.items()):
            raise ValueError(f"dimensional_analysis: factor {index} cancels nothing; its units must cancel one "
                             "left by the steps before it")
        running.update(change)
        running = Counter({k: v for k, v in running.items() if v})
        value *= factor["num"]["value"] / factor["den"]["value"]
        displayed += [((index, "num"), num), ((index, "den"), [(k, -p, n, q) for k, p, n, q in den])]
    target = parse_unit(params["target"]) if params["target"].strip() else Counter()
    if running != target:
        raise ValueError(f"dimensional_analysis: units left are {format_unit(running)}, not "
                         f"{format_unit(target) if target else 'no unit'}")
    return value, running, _struck(displayed)


def _struck(displayed):
    """Match every unit's up and down appearances in display order; the matched terms are struck through."""
    up, down = {}, {}
    for where, items in displayed:
        for index, (key, power, *_) in enumerate(items):
            (up if power > 0 else down).setdefault(key, []).append([(where, index), abs(power)])
    struck = set()
    for key in up:
        tops, bottoms = up[key], down.get(key, [])
        while tops and bottoms:
            take = min(tops[0][1], bottoms[0][1])
            for side in (tops, bottoms):
                side[0][1] -= take
                if side[0][1] == 0:
                    struck.add(side[0][0])
                    side.pop(0)
    return struck


def check_dimensional_analysis(params):
    from .numbers import canonical_unit
    value, _, _ = convert(params)
    inputs = [params["start"]["value"]] + [f[side]["value"] for f in params["factors"] for side in ("num", "den")]
    return {"label": "result", "value": value, "unit": canonical_unit(params["target"].strip()), "inputs": inputs}
