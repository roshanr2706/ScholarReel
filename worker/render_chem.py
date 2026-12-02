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
