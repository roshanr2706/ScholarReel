"""Drawing for the chem STEM primitives. Results are recomputed with the same pure modules the checks use."""
import math
import numpy as np
from manim import DOWN, LEFT, RIGHT, UP, Arrow, Circle, DashedLine, Dot, Line, Polygon, Rectangle, RoundedRectangle, Square, VGroup, VMobject
from .looks import look
from .numbers import fmt
from .render_spec import text
from .render_stem import draw, formula, rich

BRIGHT_ELEMENTS = {"O": "#FB7185", "N": "#60A5FA", "S": "#FBBF24", "P": "#FB923C", "F": "#34D399", "Cl": "#34D399",
                   "Br": "#34D399", "I": "#34D399"}
INK_ELEMENTS = {"O": "#BE123C", "N": "#1D4ED8", "S": "#B45309", "P": "#C2410C", "F": "#047857", "Cl": "#047857",
                "Br": "#047857", "I": "#047857"}


def element_color(symbol):
    """Heteroatoms keep their hue across looks (darker inks on paper); carbon, hydrogen and the rest use the ink."""
    return (INK_ELEMENTS if look().name == "paper" else BRIGHT_ELEMENTS).get(symbol, look().ink)


def bond_lines(a, b, order, trim_a, trim_b, width=4, gap=0.12, color=None):
    """One, two or three parallel lines between points a and b, trimmed where an atom label sits."""
    color = color or look().ink
    direction = b - a
    length = float(np.hypot(direction[0], direction[1]))
    if length < 1e-6:
        return VGroup()
    unit = direction / length
    start, end = a + unit * trim_a, b - unit * trim_b
    normal = np.array([-unit[1], unit[0], 0.0])
    offsets = {1: [0.0], 2: [-gap / 2, gap / 2], 3: [-gap, 0.0, gap]}[order]
    return VGroup(*(Line(start + normal * o, end + normal * o, color=color, stroke_width=width) for o in offsets))


def draw_skeleton(atoms, bonds, highlight=(), max_size=(7.2, 4.8)):
    """atoms: [(symbol, x, y, label or None)] with bonds about 1 long. Returns (group, {index: atom mobject})."""
    xs, ys = [a[1] for a in atoms], [a[2] for a in atoms]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    scale = min(1.15, max_size[0] / width if width else 1.15, max_size[1] / height if height else 1.15)
    size = int(round(30 * min(1.0, max(0.75, scale))))
    points = [np.array([x * scale, y * scale, 0.0]) for _, x, y, _ in atoms]
    group, marks = VGroup(), {}
    trims = []
    for index, (symbol, _, _, label) in enumerate(atoms):
        if label:
            mark = formula(label, size, element_color(symbol))
            mark.shift(points[index] - mark[0].get_center())  # the element symbol sits on the atom, H's trail it
            marks[index] = mark
            trims.append(0.26 * size / 30)
        else:
            trims.append(0.0)
    for a, b, order in bonds:
        group.add(bond_lines(points[a], points[b], order, trims[a], trims[b]))
    for index in highlight:
        group.add(Circle(radius=0.32 * size / 30, color=look().accent, stroke_width=4).move_to(points[index]))
    for mark in marks.values():
        group.add(mark)
    return group, marks


@draw("molecule")
def draw_molecule(p):
    from .molecules import layout
    data = layout(p["smiles"], p.get("style", "skeletal"))
    body, _ = draw_skeleton(data["atoms"], data["bonds"], p.get("highlight", []))
    items = [body]
    if p.get("label"):
        items.append(text(p["label"], 26, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.45)


TREND_NAMES = {"atomic_radius": "atomic radius", "electronegativity": "electronegativity",
               "ionization_energy": "ionization energy"}


@draw("periodic_table")
def draw_periodic_table(p):
    from .atoms import TRENDS, position
    from .chem import ELEMENTS
    cell = 0.4
    chosen = set(p.get("highlight", []))
    selected = lambda symbol: (("group" in p and position(symbol)[1] == p["group"] and position(symbol)[2] != "f")
                               or ("period" in p and _period(symbol) == p["period"])
                               or ("block" in p and position(symbol)[2] == p["block"]))
    marked = any(key in p for key in ("highlight", "group", "period", "block"))
    group, pieces = VGroup(), {}
    for symbol in ELEMENTS:
        row, column, _ = position(symbol)
        y = -(row - 1) * cell - (0.25 if row >= 8 else 0)
        box = Square(cell, stroke_width=1.5, color=look().track).move_to([(column - 9.5) * cell, y, 0])
        ink = look().muted if marked else look().ink
        if symbol in chosen:
            box.set_fill(look().accent, 1).set_stroke(look().accent)
            ink = look().bg
        elif marked and selected(symbol):
            box.set_fill(look().accent, 0.35).set_stroke(look().accent)
            ink = look().ink
        label = text(symbol, 13, ink).move_to(box)
        piece = VGroup(box, label)
        group.add(piece)
        pieces[symbol] = piece
    if p.get("trend"):
        across, down = TRENDS[p["trend"]]
        # The empty block above the transition metals (rows 1-3, columns 3-12) holds the trend key.
        left, right = (3 - 9.5) * cell, (12 - 9.5) * cell
        title = text(f"{TREND_NAMES[p['trend']]} increases", 17, look().accent)
        horizontal = Arrow(LEFT * 0.4, RIGHT * 0.4, buff=0, color=look().accent, stroke_width=4, tip_length=0.14)
        if across == "left":
            horizontal.rotate(math.pi)
        vertical = Arrow(UP * 0.2, DOWN * 0.2, buff=0, color=look().accent, stroke_width=4, tip_length=0.14)
        if down == "up":
            vertical.rotate(math.pi)
        rows = [VGroup(horizontal, text("across a period", 15, look().ink)).arrange(RIGHT, buff=0.15),
                VGroup(vertical, text(f"{down} a group", 15, look().ink)).arrange(RIGHT, buff=0.15)]
        key = VGroup(*rows).arrange(DOWN, buff=0.1, aligned_edge=LEFT)
        VGroup(title, key).arrange(DOWN, buff=0.1).move_to([(left + right) / 2, -cell, 0])
        group.add(title, key)
    items = [group]
    if p.get("label"):
        items.append(text(p["label"], 24, look().muted))
    body = VGroup(*items).arrange(DOWN, buff=0.35)
    body.parts = [(ELEMENTS[symbol]["name"], pieces[symbol], group) for symbol in p.get("highlight", [])]
    return body


def _period(symbol):
    from .atoms import period_of
    return period_of(symbol)


def _orbital_box(state, size=0.5):
    box = Square(size, color=look().ink, stroke_width=2)
    arrows = VGroup()
    if state:
        up = Arrow(DOWN * 0.18, UP * 0.18, buff=0, color=look().accent, stroke_width=3, tip_length=0.1,
                   max_tip_length_to_length_ratio=0.35).move_to(box).shift(LEFT * size * (0.18 if state == "ud" else 0))
        arrows.add(up)
        if state == "ud":
            arrows.add(Arrow(UP * 0.18, DOWN * 0.18, buff=0, color=look().accent, stroke_width=3, tip_length=0.1,
                             max_tip_length_to_length_ratio=0.35).move_to(box).shift(RIGHT * size * 0.18))
    return VGroup(box, arrows)


@draw("orbital_diagram")
def draw_orbital_diagram(p):
    from .atoms import boxes, configuration, core, notation, subshell, unpaired
    charge = p.get("charge", 0)
    config = configuration(p["element"], charge)
    show = p.get("show", "both")
    sign = "" if not charge else f"{abs(charge) if abs(charge) > 1 else ''}{'+' if charge > 0 else '−'}"
    items = [rich([(p["element"], "base")] + ([(sign, "sup")] if sign else []), 44, look().accent)]
    parts = []
    if show in ("notation", "both"):
        items.append(rich(notation(config), 32))
    if show in ("boxes", "both"):
        _, outer = core(config)
        groups = []
        for n, l, count in outer:
            row = VGroup(*(_orbital_box(state) for state in boxes(l, count))).arrange(RIGHT, buff=0)
            piece = VGroup(row, text(subshell(n, l), 20, look().muted).next_to(row, DOWN, buff=0.12))
            groups.append(piece)
            parts.append((subshell(n, l), piece))
        lines, line, width = [], [], 0.0
        for piece in groups:
            if line and width + piece.width > 7.4:
                lines.append(line)
                line, width = [], 0.0
            line.append(piece)
            width += piece.width + 0.35
        if line:
            lines.append(line)
        items.append(VGroup(*(VGroup(*row).arrange(RIGHT, buff=0.35, aligned_edge=DOWN) for row in lines))
                     .arrange(DOWN, buff=0.35))
    count = unpaired(config)
    items.append(text(f"{count} unpaired electron{'s' if count != 1 else ''}", 24, look().muted))
    body = VGroup(*items).arrange(DOWN, buff=0.4)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


def species_label(value, size=24, color=None):
    """A label that is a formula or formulas joined by ' + ' is typeset as formulas; anything else is plain text."""
    from .chem import formula_segments, parse_formula
    color = color or look().ink
    pieces = [piece.strip() for piece in value.split(" + ")]
    try:
        for piece in pieces:
            parse_formula(piece)
    except ValueError:
        return text(value, size, color)
    segments = []
    for index, piece in enumerate(pieces):
        segments += ([(" + ", "base")] if index else []) + formula_segments(piece)
    return rich(segments, size, color)


def double_arrow(start, end, color, width=3):
    return VGroup(Arrow(start, end, buff=0, color=color, stroke_width=width, tip_length=0.14,
                        max_tip_length_to_length_ratio=0.3),
                  Arrow(end, start, buff=0, color=color, stroke_width=width, tip_length=0.14,
                        max_tip_length_to_length_ratio=0.3))


@draw("energy_diagram")
def draw_energy_diagram(p):
    from .physchem import energy_profile
    from .render_charts import chart_axes
    profile = energy_profile(p)
    unit = p.get("unit", "kJ/mol")
    react, prod = p["reactant"]["energy"], p["product"]["energy"]
    top = max(y for _, y in profile["points"])
    bottom = min(react, prod, *(y for _, y in profile["points"]))
    span = top - bottom
    x_axis = {"label": "reaction progress", "min": 0, "max": 1.08}
    y_axis = {"label": "energy", "unit": unit, "min": bottom - 0.18 * span, "max": top + 0.12 * span}
    group, point, axes = chart_axes(x_axis, y_axis, (6.2, 4.4), [], [])
    curve = VMobject(color=look().curves[0], stroke_width=5).set_points_as_corners([point(x, y) for x, y in profile["points"]])
    group.add(curve)
    parts = []
    if profile["catalysed"]:
        cat = VMobject(stroke_width=4).set_points_as_corners([point(x, y) for x, y in profile["catalysed"]])
        dashed = VGroup(*[seg for seg in _dash(cat, look().curves[1])])
        # Under the reactant level on the left, clear of the Ea arrow that runs through both peaks.
        tag = text("catalysed", 18, look().curves[1]).next_to(point(0.3, react), DOWN, buff=0.2)
        piece = VGroup(dashed, tag)
        group.add(piece)
        parts.append(("catalysed", piece))
    group.add(species_label(p["reactant"]["label"], 22).next_to(point(0.06, react), UP, buff=0.12))
    group.add(species_label(p["product"]["label"], 22).next_to(point(0.94, prod), UP, buff=0.12))
    for mid, (x, y) in zip(p.get("intermediates", []), profile["extrema"][2::2]):
        if mid.get("label"):
            group.add(text(mid["label"], 16, look().muted).next_to(point(x, y), DOWN, buff=0.12))
    # Ea: from the reactant level up to the first peak; ΔH: from the reactant level to the products, at the right.
    peak_x, peak_y = profile["extrema"][1]
    group.add(DashedLine(point(0, react), point(1.06, react), color=look().muted, stroke_width=2, dash_length=0.08))
    ea = VGroup(double_arrow(point(peak_x, react), point(peak_x, peak_y), look().ink))
    ea.add(text("Ea", 22, look().ink).next_to(ea, RIGHT, buff=0.1))
    group.add(ea)
    parts.append(("activation", ea))
    if abs(profile["dH"]) > 1e-9:
        dh = double_arrow(point(1.04, react), point(1.04, prod), look().accent)
        group.add(dh, text("ΔH", 22, look().accent).next_to(dh, RIGHT, buff=0.08))
    sign = fmt(profile["dH"]).replace("-", "−")
    kind = "exothermic" if profile["dH"] < 0 else "endothermic" if profile["dH"] > 0 else "thermoneutral"
    lines = [text(f"Ea = {fmt(p['ea'])} {unit}", 22, look().ink)]
    if "catalysedEa" in p:
        lines.append(text(f"catalysed Ea = {fmt(p['catalysedEa'])} {unit}", 22, look().curves[1]))
    lines.append(text(f"ΔH = {sign} {unit} ({kind})", 26, look().accent))
    body = VGroup(group, VGroup(*lines).arrange(DOWN, buff=0.15)).arrange(DOWN, buff=0.3)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


def _dash(path, color, dash=0.12):
    """A dashed copy of a polyline, as short line segments."""
    points = path.get_anchors()
    pieces, carry, on = [], 0.0, True
    for a, b in zip(points[:-1], points[1:]):
        length = float(np.linalg.norm(b - a))
        at = 0.0
        while at < length - 1e-9:
            step = min(dash - carry, length - at)
            if on:
                pieces.append(Line(a + (b - a) * at / length, a + (b - a) * (at + step) / length, color=color, stroke_width=4))
            at += step
            carry += step
            if carry >= dash - 1e-9:
                carry, on = 0.0, not on
    return pieces


@draw("titration_curve")
def draw_titration_curve(p):
    from .physchem import titration
    from .render_charts import chart_axes
    result = titration(p)
    veq, weak = result["veq"], p["acid"] == "weak"
    find = p.get("find", "equivalence_ph")
    group, point, _ = chart_axes({"label": "base added", "unit": "mL", "min": 0, "max": 2 * veq},
                                 {"label": "pH", "min": 0, "max": 14}, (6.2, 4.2),
                                 [0, veq, 2 * veq], [0, 7, 14])
    group.add(VMobject(color=look().curves[0], stroke_width=5).set_points_as_corners(
        [point(v, ph) for v, ph in result["curve"]]))
    color = look().accent if find != "half_equivalence_ph" else look().ink
    at = point(veq, result["ph_eq"])
    equivalence = VGroup(DashedLine(point(veq, 0), at, color=look().muted, stroke_width=2),
                         Dot(at, radius=0.09, color=color),
                         text(f"equivalence {fmt(veq)} mL, pH {result['ph_eq']:.2f}", 19, color)
                         .next_to(at, RIGHT, buff=0.2))
    group.add(equivalence)
    parts = [("equivalence", equivalence)]
    if weak:
        color = look().accent if find == "half_equivalence_ph" else look().ink
        at = point(veq / 2, result["ph_half"])
        half = VGroup(DashedLine(point(veq / 2, 0), at, color=look().muted, stroke_width=2),
                      Dot(at, radius=0.09, color=color),
                      text(f"pKa = {-math.log10(p['ka']):.2f}", 19, color).next_to(at, DOWN + RIGHT, buff=0.12))
        group.add(half)
        parts.append(("half", half))
    name = p.get("acidName") or f"{p['acid']} acid"
    title = text(f"{fmt(p['acidConc'])} M {name} + {fmt(p['baseConc'])} M base", 22, look().muted)
    body = VGroup(title, group).arrange(DOWN, buff=0.3)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body


def equation_segments(reactants, products, arrow="⇌"):
    from .chem import formula_segments
    segments = []
    for side_index, side in enumerate((reactants, products)):
        for index, item in enumerate(side):
            if index:
                segments.append((" + ", "base"))
            if item["coef"] != 1:
                segments.append((str(item["coef"]), "base"))
            segments += formula_segments(item["formula"])
        if side_index == 0:
            segments.append((f" {arrow} ", "base"))
    return segments


@draw("ice_table")
def draw_ice_table(p):
    from .physchem import solve_ice
    x, rows = solve_ice(p["reactants"], p["products"], p["k"])
    columns = len(rows)
    cell_w, head_w, cell_h = min(1.45, 6.0 / columns), 1.7, 0.62
    width = head_w + columns * cell_w
    left, top = -width / 2, 1.0
    grid = VGroup()
    for r in range(5):
        y = top - r * cell_h
        grid.add(Line([left, y, 0], [left + width, y, 0], color=look().muted, stroke_width=3 if r == 1 else 1.5))
    for c in range(columns + 2):
        xpos = left + (head_w + (c - 1) * cell_w if c else 0)
        grid.add(Line([xpos, top, 0], [xpos, top - 4 * cell_h, 0], color=look().muted, stroke_width=1.5))
    centre = lambda r, c: [left + head_w + (c + 0.5) * cell_w, top - (r + 0.5) * cell_h, 0]
    find = p.get("find")
    for c, (name, *_) in enumerate(rows):
        head = formula(name, 24, look().accent if name == find else look().ink).move_to(centre(0, c))
        if head.width > cell_w - 0.12:
            head.scale_to_fit_width(cell_w - 0.12)
        grid.add(head)
    parts = []
    for r, label in enumerate(("initial", "change", "equilibrium"), start=1):
        row = VGroup(text(label, 19, look().muted).move_to([left + head_w / 2, top - (r + 0.5) * cell_h, 0]))
        for c, (name, initial, change, final) in enumerate(rows):
            value = (initial, change, final)[r - 1]
            if value is None:
                shown, color = "—", look().muted
            else:
                shown = value if isinstance(value, str) else fmt(value)
                color = look().accent if r == 3 and name == find else look().ink
            row.add(text(shown, 21, color).move_to(centre(r, c)))
        grid.add(row)
        parts.append((label, row))
    equation = rich(equation_segments(p["reactants"], p["products"]), 28, look().ink)
    result = text(f"K = {fmt(p['k'])}    x = {fmt(x)} M", 26, look().accent)
    body = VGroup(equation, grid, result).arrange(DOWN, buff=0.4)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body
