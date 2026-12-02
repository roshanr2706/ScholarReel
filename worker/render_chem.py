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
