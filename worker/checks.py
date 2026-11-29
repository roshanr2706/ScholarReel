"""Per-primitive semantic checks, plus the claim and narration checks every primitive shares.

A check takes a visual's params, raises ValueError("<primitive>: ...") when they are wrong, and returns a
Derived dict when the visual shows a result the narration could state (or None when it shows none).
"""
import re
from typing import Callable, TypedDict
from .numbers import fmt, matches, normalize_numbers, quantities, ratios


class Derived(TypedDict):
    label: str
    value: float | tuple
    unit: str | None
    inputs: list


CHECKS: dict[str, Callable[[dict], Derived | None]] = {}


def register(name):
    def wrap(fn):
        CHECKS[name] = fn
        return fn
    return wrap


def _show(value, unit=None):
    text = ":".join(map(str, value)) if isinstance(value, tuple) else fmt(value)
    return f"{text} {unit}" if unit else text


def _parse_claim(claimed, value):
    if isinstance(value, tuple):
        if not isinstance(claimed, str) or not re.fullmatch(r"\d+(:\d+)+", claimed):
            raise ValueError(f"claimed must be a ratio like 3:1, got {claimed!r}")
        return tuple(int(n) for n in claimed.split(":"))
    if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
        raise ValueError(f"claimed must be a number, got {claimed!r}")
    return float(claimed)


def _same(a, b):
    return a == b if isinstance(b, tuple) else matches(a, b)


def _said(narration, derived):
    """The values in narration that could be this result, in spoken order."""
    from .engine import apply_say_table
    value, unit = derived["value"], derived["unit"]
    spoken = normalize_numbers(apply_say_table(narration))
    if isinstance(value, tuple):
        return [r for r in ratios(spoken) if len(r) == len(value)]
    return [n for n, u in quantities(spoken) if unit is None or u == unit or (value == 0 and n == 0 and u is None)]


def _check_claim_in_narration(index, narration, derived, also_spoken=()):
    """The narration must say the computed result. also_spoken: the other beats of the same continued picture, any of
    which may say it instead, so a carried picture's number isn't repeated every beat."""
    label, value, unit = derived["label"], derived["value"], derived["unit"]
    said = _said(narration, derived)
    hits = [k for k, n in enumerate(said) if _same(n, value)]
    if not hits:
        if any(_same(n, value) for other in also_spoken for n in _said(other, derived)):
            return
        raise ValueError(f"beat {index}: narration never states the computed {label} ({_show(value, unit)}); say it in "
                         "this beat, or make the visual compute what the narration talks about")
    # Numbers before the answer are working ("the slope pulls 24.5 newtons, friction 8.5, so 16 newtons net");
    # a different value after it contradicts the answer.
    after = said[hits[-1] + 1:]
    if isinstance(value, tuple):
        conflicts = [r for r in after if r != value]
    else:
        conflicts = [] if unit is None else [n for n in after if not matches(n, value)
                                             and not any(matches(n, given) for given in derived.get("inputs", []))]
    if conflicts:
        raise ValueError(f"beat {index}: narration says {label} is {_show(conflicts[0], unit)}, "
                         f"but the visual computes {_show(value, unit)}")


def check_visual(visual):
    """Run a visual's semantic check: the Derived result or None."""
    check = CHECKS.get(visual["primitive"])
    return check(visual["params"]) if check else None


def check_beat(index, beat, also_spoken=()):
    visual = beat["visual"]
    params = visual["params"]
    derived = check_visual(visual)
    if "claimed" not in params:
        return
    if derived is None:
        raise ValueError(f'beat {index}: {visual["primitive"]} shows no result to claim; remove "claimed"')
    try:
        claimed = _parse_claim(params["claimed"], derived["value"])
    except ValueError as error:
        raise ValueError(f"beat {index}: {visual['primitive']}: {error}") from None
    if not _same(claimed, derived["value"]):
        raise ValueError(f"beat {index}: {visual['primitive']} claimed {derived['label']} {_show(claimed, derived['unit'])}, "
                         f"computed {_show(derived['value'], derived['unit'])}")
    _check_claim_in_narration(index, beat["narration"], derived, also_spoken)


def _highlight(name, key):
    def check(params):
        if "highlight" in params and params["highlight"] >= len(params[key]):
            raise ValueError(f"{name}: highlight is outside the data")
    return check


register("byte_row")(_highlight("byte_row", "bytes"))
register("code_block")(_highlight("code_block", "lines"))


@register("equation")
def _equation(params):
    if "formula" not in params:
        return None
    from .formulas import solve
    symbol, value, unit = solve(params["formula"], params["given"])
    return {"label": symbol, "value": value, "unit": unit, "inputs": [float(g["value"]) for g in params["given"]]}


@register("compare")
def _compare(params):
    columns = len(params["columns"])
    for index, row in enumerate(params["rows"]):
        if len(row["cells"]) != columns:
            raise ValueError(f"compare: row {index} has {len(row['cells'])} cells for {columns} columns")


@register("plot")
def _plot(params):
    from .curves import check_plot
    check_plot(params)


@register("flow")
def _flow(params):
    from .flowgraph import check_flow
    check_flow(params)


@register("reaction")
def _reaction(params):
    from math import gcd
    from .chem import check_balance, parse_formula
    sides = (params["reactants"], params["products"])
    for side in sides:
        for item in side:
            try:
                species = parse_formula(item["formula"])
            except ValueError as error:
                raise ValueError(f"reaction: {error}") from None
            if item.get("state") and species.state:
                raise ValueError(f"reaction: give the state of {item['formula']} once")
    key = lambda side: sorted((item["coef"], item["formula"]) for item in side)
    if key(sides[0]) == key(sides[1]):
        raise ValueError("reaction: both sides are the same")
    try:
        check_balance(*([(item["coef"], item["formula"]) for item in side] for side in sides))
    except ValueError as error:
        raise ValueError(f"reaction: not balanced: {error}") from None
    common = 0
    for side in sides:
        for item in side:
            common = gcd(common, item["coef"])
    if common > 1:
        raise ValueError(f"reaction: divide every coefficient by {common}")


@register("free_body")
def _free_body(params):
    from .mechanics import check_free_body
    return check_free_body(params)


@register("punnett")
def _punnett(params):
    from .genetics import cross
    result = cross(params["parent1"], params["parent2"], params.get("dominance", "complete"), params.get("xLinked", False))
    if len(result.ratio) < 2:
        if "claimed" in params:
            raise ValueError("punnett: every offspring has the same phenotype, so there's no ratio to claim")
        return None
    return {"label": "phenotype ratio", "value": result.ratio, "unit": None, "inputs": []}
