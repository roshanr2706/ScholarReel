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
    return (f"{text}{unit}" if unit == "°" else f"{text} {unit}") if unit else text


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


def _check_claim_in_narration(index, narration, derived, also_spoken=(), known=()):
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
        # Inputs are working; values from the notes or another visual are other facts ("7.2 volts across the six
        # ohm one"), not a second answer.
        excused = [*derived.get("inputs", []), *known]
        conflicts = [] if unit is None else [n for n in after if not matches(n, value)
                                             and not any(matches(n, other) for other in excused)]
    if conflicts:
        raise ValueError(f"beat {index}: narration says {label} is {_show(conflicts[0], unit)}, "
                         f"but the visual computes {_show(value, unit)}")


def check_visual(visual):
    """Run a visual's semantic check: the Derived result or None."""
    check = CHECKS.get(visual["primitive"])
    return check(visual["params"]) if check else None


def check_beat(index, beat, also_spoken=(), known=None):
    """known: unit -> values the notes state or other visuals compute, which a narration may mention after a result."""
    visual = beat["visual"]
    params = visual["params"]
    try:
        derived = check_visual(visual)
    except ValueError as error:
        raise ValueError(f"beat {index}: {error}") from None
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
    _check_claim_in_narration(index, beat["narration"], derived, also_spoken, (known or {}).get(derived["unit"], ()))


def _highlight(name, key):
    def check(params):
        if "highlight" in params and params["highlight"] >= len(params[key]):
            raise ValueError(f"{name}: highlight is outside the data")
    return check


@register("byte_row")
def _byte_row(params):
    _highlight("byte_row", "bytes")(params)
    # Eight "00" bytes stood in for "a buffer" in a live reel and showed nothing; bytes are there to be read.
    if len(params["bytes"]) > 1 and len({b.upper() for b in params["bytes"]}) == 1:
        raise ValueError(f"byte_row: every byte is {params['bytes'][0]}, which shows nothing; give the real bytes the "
                         "narration is about, or use another visual")
register("code_block")(_highlight("code_block", "lines"))


_UNIT_WORDS = {"cycles", "cycle", "B", "bytes", "bits", "bit", "°", "°C", "M", "h", "min", "m/s²", "kg·m/s"}
_SCALED = {"KB", "MB", "GB", "kB", "km", "cm", "mm", "nm", "ms", "ns", "μs", "kJ", "kPa", "mL", "mg", "kg", "kHz", "MHz",
           "GHz", "mA", "kW", "%", "min", "h"}
_ARITHMETIC = re.compile(r"[\d.\s+\-−×*/÷()^²³]+")


def _unit_pattern():
    from .speech import UNITS
    words = sorted(set(UNITS) | _UNIT_WORDS | {"%"}, key=len, reverse=True)
    # A unit sits right after a number or a closing bracket; a bare letter like the x in "2x" is a variable.
    return re.compile(r"(?<=[\d.)])\s*(" + "|".join(re.escape(w) for w in words) + r")(?![\w/^²³])")


def _evaluate(text):
    """The value of plain arithmetic (numbers, + − × ÷ / ^ ² ³, brackets), or None for anything else."""
    import ast
    import operator
    if not _ARITHMETIC.fullmatch(text) or not re.search(r"\d", text):
        return None
    source = (text.replace("−", "-").replace("×", "*").replace("÷", "/").replace("^", "**")
              .replace("²", "**2").replace("³", "**3"))
    source = re.sub(r"([\d.)])\s*\(", r"\1*(", source)  # 9.8 (0.5 − 0.173)
    source = re.sub(r"\)\s*([\d.])", r")*\1", source)
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}

    def walk(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](walk(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("exponent")
            return ops[type(node.op)](left, right)
        raise ValueError("not arithmetic")
    try:
        return walk(ast.parse(source.strip(), mode="eval").body)
    except (SyntaxError, ValueError, ArithmeticError, TypeError):
        return None


def check_working(lines):
    """Shown working must add up: wherever both sides of an = or ≈ are plain arithmetic (units aside), the written
    result matches the arithmetic to the figures it gives. Sides in differently scaled units (2^20 × 4 B = 4 MB) are
    conversions and are left alone."""
    units = _unit_pattern()
    for line in lines:
        sides = [side.strip() for side in re.split(r"=|≈", line)]
        for left, right in zip(sides, sides[1:]):
            left_units, right_units = set(units.findall(left)), set(units.findall(right))
            if (left_units & _SCALED) != (right_units & _SCALED):
                continue
            left_bare, right_bare = units.sub("", left).strip(), units.sub("", right).strip()
            computed, written = _evaluate(left_bare), _evaluate(right_bare)
            if computed is None or written is None:
                continue
            if not matches(written, computed):
                raise ValueError(f'equation: "{line}" doesn\'t add up: {left_bare} is {fmt(computed)}, not {right_bare}')


@register("equation")
def _equation(params):
    check_working([*([params["expression"]] if "expression" in params else []), *params.get("steps", [])])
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


@register("molecule")
def _molecule(params):
    from .molecules import check_molecule
    return check_molecule(params)


@register("periodic_table")
def _periodic_table(params):
    from .atoms import check_periodic_table
    check_periodic_table(params)


@register("orbital_diagram")
def _orbital_diagram(params):
    from .atoms import check_orbital_diagram
    return check_orbital_diagram(params)


@register("energy_diagram")
def _energy_diagram(params):
    from .physchem import check_energy_diagram
    return check_energy_diagram(params)


@register("dimensional_analysis")
def _dimensional_analysis(params):
    from .units import check_dimensional_analysis
    return check_dimensional_analysis(params)


@register("sequence")
def _sequence(params):
    from .molbio import check_sequence
    check_sequence(params)


@register("gel")
def _gel(params):
    from .molbio import check_gel
    check_gel(params)


@register("pedigree")
def _pedigree(params):
    from .genetics import check_pedigree
    check_pedigree(params)


@register("hardy_weinberg")
def _hardy_weinberg(params):
    from .genetics import check_hardy_weinberg
    return check_hardy_weinberg(params)


@register("wave")
def _wave(params):
    from .waves import check_wave
    return check_wave(params)


@register("circuit")
def _circuit(params):
    from .electric import check_circuit
    return check_circuit(params)


@register("field_lines")
def _field_lines(params):
    from .electric import check_field_lines
    check_field_lines(params)


@register("vector_add")
def _vector_add(params):
    from .mechanics import check_vector_add
    return check_vector_add(params)


@register("projectile")
def _projectile(params):
    from .mechanics import check_projectile
    return check_projectile(params)


@register("collision")
def _collision(params):
    from .mechanics import check_collision
    return check_collision(params)


@register("energy_bars")
def _energy_bars(params):
    from .mechanics import check_energy_bars
    return check_energy_bars(params)


@register("oscillator")
def _oscillator(params):
    from .mechanics import check_oscillator
    check_oscillator(params)


@register("titration_curve")
def _titration_curve(params):
    from .physchem import check_titration
    return check_titration(params)


@register("ice_table")
def _ice_table(params):
    from .physchem import check_ice
    return check_ice(params)


@register("lewis_structure")
def _lewis_structure(params):
    from .bonding import check_lewis
    result = check_lewis(params)
    return {"label": "valence electrons", "value": result["total"], "unit": None,
            "inputs": [params.get("charge", 0), *result["formal"], len(params["atoms"]), len(params["bonds"])]}


@register("vsepr_shape")
def _vsepr_shape(params):
    from .bonding import check_vsepr
    return check_vsepr(params)


@register("phase_diagram")
def _phase_diagram(params):
    from .physchem import check_phase_diagram
    return check_phase_diagram(params)


@register("ray_diagram")
def _ray_diagram(params):
    from .optics import check_ray_diagram
    return check_ray_diagram(params)


@register("tree")
def _tree(params):
    from .biology import check_tree
    return check_tree(params)


@register("membrane_transport")
def _membrane_transport(params):
    from .biology import check_membrane
    return check_membrane(params)


@register("bar_chart")
def _bar_chart(params):
    from .charts import check_bar_chart
    return check_bar_chart(params)


@register("scale_bar")
def _scale_bar(params):
    from .charts import check_scale_bar
    return check_scale_bar(params)


@register("preset_graph")
def _preset_graph(params):
    from .charts import check_preset_graph
    return check_preset_graph(params)
