"""Drawing for the STEM primitives. Science results are recomputed with the same pure modules the checks use."""
from html import escape
import re
import math
import numpy as np
from manim import (DOWN, LEFT, RIGHT, UP, Arrow, Axes, Circle, RoundedRectangle, Square, DashedLine, Dot, Line, MarkupText, Polygon, VGroup, VMobject)
from .chem import formula_segments
from .numbers import fmt
from .looks import look
from .render_spec import text

STEM_DRAW = {}


def draw(name):
    def wrap(fn):
        STEM_DRAW[name] = fn
        return fn
    return wrap


def rich(segments, size=32, color=None):
    color = color or look().ink
    """Pango markup handles sub/superscripts on a shared baseline; every piece of text is escaped."""
    tags = {"base": "{}", "sub": "<sub>{}</sub>", "sup": "<sup>{}</sup>"}
    markup = "".join(tags[kind].format(escape(text, quote=False)) for text, kind in segments)
    return MarkupText(markup, font=look().body_font, font_size=size, color=color, weight=look().weight)


def formula(text, size=32, color=None):
    color = color or look().ink
    return rich(formula_segments(text), size, color)


def unit_segments(unit):
    head, _, power = unit.partition("^")
    return [(head, "base")] + ([(power, "sup")] if power else [])


def unit_text(unit, size=26, color=None):
    color = color or look().muted
    return rich(unit_segments(unit), size, color)


def symbol_segments(symbol):
    """'v0' -> v with a subscript 0; other symbols stay as they are."""
    match = re.fullmatch(r"([A-Za-z]+?)(\d+)", symbol)
    return [(match[1], "base"), (match[2], "sub")] if match else [(symbol, "base")]


def quantity_line(symbol, value, unit, size=30, color=None):
    color = color or look().ink
    return rich(symbol_segments(symbol) + [(f" = {fmt(value)} ", "base")] + unit_segments(unit), size, color)


@draw("term_card")
def draw_term_card(p):
    items = [text(p["term"], 48, look().accent), text(p["definition"], 30)]
    if p.get("example"):
        items.append(text(f"e.g. {p['example']}", 26, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.45)


@draw("compare")
def draw_compare(p):
    count = len(p["columns"])
    width = 7.6 / count
    def row(cells, size, color):
        # Wrap at word boundaries first: a long cell shrank to ~12 px on one line (live reel, "Krebs cycle and ...").
        group = VGroup(*(text(cell, size, color, width=width - 0.25, wrap_to=width - 0.25) for cell in cells))
        for index, cell in enumerate(group):
            cell.move_to(RIGHT * (index - (count - 1) / 2) * width)
        return group
    rows = [row([c["heading"] for c in p["columns"]], 30, look().accent)]
    rows += [row(r["cells"], 24, look().ink) for r in p["rows"]]
    table = VGroup(*rows).arrange(DOWN, buff=0.45)
    for r in rows:  # keep columns aligned after arrange() recentres each row
        for index, cell in enumerate(r):
            cell.set_x((index - (count - 1) / 2) * width)
    rule = Line(LEFT * 3.8, RIGHT * 3.8, color=look().muted, stroke_width=2).next_to(rows[0], DOWN, buff=0.2)
    dividers = VGroup(*(Line(UP * table.height / 2, DOWN * table.height / 2, color=look().track, stroke_width=2)
                        .move_to(table).set_x((index + 1 - count / 2) * width) for index in range(count - 1)))
    body = VGroup(table, rule, dividers)
    body.parts = [(r["cells"][0], rows[i + 1], table) for i, r in enumerate(p["rows"])]
    return body


def draw_equation(p):
    from .formulas import FORMULAS, solve
    symbol, value, unit = solve(p["formula"], p["given"])
    items = [text(FORMULAS[p["formula"]]["display"], 40)]
    if p.get("label"):
        items.append(text(p["label"], 24, look().muted))
    lines = [(f"given:{g['symbol']}", quantity_line(g["symbol"], g["value"], g["unit"], 28, look().muted))
             for g in p["given"]]
    lines += [(f"step:{step}", text(step, 26, look().ink)) for step in p.get("steps", [])]
    lines.append((f"result:{symbol}", quantity_line(symbol, value, unit, 40, look().accent)))
    body = VGroup(*items, *(line for _, line in lines)).arrange(DOWN, buff=0.35)
    for key, line in lines:
        line.key = key
    # No word label: the lines build up evenly in order (a symbol like "a" must never fire on the spoken article).
    body.parts = [("", line, body) for _, line in lines]
    return body


def _axis_label(axis):
    return f"{axis['label']} ({axis['unit']})" if axis.get("unit") else axis["label"]


@draw("plot")
def draw_plot(p):
    from .curves import sample, value_at, visible_runs
    x, y = p["x"], p["y"]
    log_x, log_y = x.get("scale") == "log", y.get("scale") == "log"
    fx = (lambda v: math.log10(v)) if log_x else (lambda v: v)
    fy = (lambda v: math.log10(v)) if log_y else (lambda v: v)
    x0, x1, y0, y1 = fx(x["min"]), fx(x["max"]), fy(y["min"]), fy(y["max"])
    axes = Axes(x_range=[x0, x1, (x1 - x0) / 4], y_range=[y0, y1, (y1 - y0) / 4], x_length=6.4, y_length=4.4, tips=False,
                axis_config={"include_numbers": False, "color": look().muted, "stroke_width": 2})
    point = lambda vx, vy: axes.c2p(fx(vx), fy(vy))
    inside_y = lambda v: y["min"] <= v <= y["max"] and (not log_y or v > 0)
    group = VGroup(axes)
    mid = lambda a: math.sqrt(a["min"] * a["max"]) if a.get("scale") == "log" else (a["min"] + a["max"]) / 2
    for value in (x["min"], mid(x), x["max"]):
        group.add(text(fmt(value), 18, look().muted).next_to(point(value, y["min"]), DOWN, buff=0.15))
    for value in (y["min"], mid(y), y["max"]):
        group.add(text(fmt(value), 18, look().muted).next_to(point(x["min"], value), LEFT, buff=0.15))
    group.add(text(_axis_label(x), 22, look().muted).next_to(axes, DOWN, buff=0.6))
    y_title = text(_axis_label(y), 22, look().muted)
    group.add(y_title)
    parts, labels = [], []

    def add(pieces, label, key):
        """A labelled curve or marker is one part (drawing + label), so it can appear on its word and carry over."""
        piece = VGroup(*pieces)
        group.add(piece)
        if label:
            labels.append(pieces[-1])
            piece.key = key
            parts.append((label, piece, group))

    for index, curve in enumerate(p["curves"]):
        color = look().curves[index]
        pieces = []
        if curve["family"] == "points":
            pieces += [Dot(point(px, py), radius=0.06, color=color) for px, py in curve["points"]]
            if curve.get("fit"):
                curve = {**curve, "fit": True}
        last = None
        if curve["family"] != "points" or curve.get("fit"):
            for run in visible_runs(curve, x, y, 240):
                if len(run) > 1:
                    corners = [point(vx, vy) for vx, vy in run]
                    pieces.append(VMobject(color=color, stroke_width=5).set_points_as_corners(corners))
                    last = corners[-1]
        label = curve.get("label") if last is not None else None
        if label:
            pieces.append(text(label, 20, color).next_to(last, UP + LEFT, buff=0.1))
        if pieces:
            add(pieces, label, f"curve:{label}")
    for marker in p.get("markers", []):
        kind, label = marker["kind"], marker.get("label")
        pieces = []
        if kind in ("vline", "hline"):
            start, end = ((point(marker["x"], y["min"]), point(marker["x"], y["max"])) if kind == "vline"
                          else (point(x["min"], marker["y"]), point(x["max"], marker["y"])))
            pieces.append(DashedLine(start, end, color=look().ink, stroke_width=2))
            if label:
                pieces.append(text(label, 18, look().ink).next_to(end, UP if kind == "vline" else DOWN + LEFT, buff=0.1))
        elif kind == "point":
            curve = p["curves"][marker.get("curve", 0)]
            vy = value_at(curve, marker["x"])
            if math.isfinite(vy) and inside_y(vy):
                pieces.append(Dot(point(marker["x"], vy), radius=0.09, color=look().ink))
                if label:
                    pieces.append(text(label, 18, look().ink).next_to(point(marker["x"], vy), UP + RIGHT, buff=0.1))
        elif kind == "area":
            curve = p["curves"][marker.get("curve", 0)]
            base = min(max(0, y["min"]), y["max"]) if not log_y else y["min"]
            span = [q for q in sample(curve, marker["from"], marker["to"], 80, log_x) if math.isfinite(q[1])]
            tops = [point(vx, min(max(vy, y["min"]), y["max"])) for vx, vy in span]
            if len(tops) > 1:
                outline = [point(span[0][0], base)] + tops + [point(span[-1][0], base)]
                pieces.append(Polygon(*outline, stroke_width=0, fill_color=look().curves[marker.get("curve", 0)],
                                      fill_opacity=0.3))
                if label:
                    pieces.append(text(label, 18, look().ink).move_to(Polygon(*outline).get_center()))
        if pieces:
            add(pieces, label if len(pieces) > 1 else None, f"marker:{label}")
    # The y title goes above every label drawn over the top of the axes (marker and curve labels).
    above = [m for m in labels if m.get_bottom()[1] >= axes.get_top()[1] - 1e-6]
    y_title.next_to(VGroup(axes, *above), UP, buff=0.2).align_to(axes, LEFT)
    group.parts = parts
    return group


def _flow_label(label, width, height, room=None):
    """The label as one line or two balanced lines, whichever stays bigger once fitted into width × height. In a wide
    font one line shrinks a lot ("Virtual page number" in bold), while a short label is bigger on one line. room: the
    tallest the box may grow to, so two lines needn't squeeze into a one-line box ("Net 2 ATP + 2 NADH")."""
    def fitted(value, tall):
        piece = text(value, 22, look().ink, width=width)
        if piece.height > tall:
            piece.scale_to_fit_height(tall)
        return piece
    words = label.split()
    options = [fitted(label, height)]
    if len(words) > 1:
        cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
        options.append(fitted(" ".join(words[:cut]) + "\n" + " ".join(words[cut:]), max(height, room or height)))
    return max(options, key=lambda piece: piece.font_size)


def _side_room(spots, width, height):
    """How tall a box may grow: nodes stacked in one column keep at least 0.45 between boxes for the arrow."""
    gaps = [abs(a[1] - b[1]) for a in spots.values() for b in spots.values()
            if a != b and abs(a[0] - b[0]) < width + 0.1]
    return max(height, min([0.98] + [gap - 0.45 for gap in gaps]))


def _rect_gap(centre, half, point):
    """Distance from point to the rectangle centre ± half (0 inside)."""
    dx = max(abs(point[0] - centre[0]) - half[0], 0)
    dy = max(abs(point[1] - centre[1]) - half[1], 0)
    return (dx * dx + dy * dy) ** 0.5


def _edge_label_spot(piece, a, b, outward, boxes, taken, segments):
    """Put an edge label next to its own arrow, clear of every node box, placed label and arrow: of the clear spots on
    a grid around the arrow, the one nearest it (the outside of the diagram and the middle of the arrow win ties). A
    live Krebs cycle put "acetyl-CoA in" on its arrow, then, once kept clear, far from it: spots straight out from the
    arrow missed the free corner beside it. Returns (piece, score); inf when nothing was clear."""
    half = (piece.width / 2, piece.height / 2)
    def samples(p, q, n=24):
        return [p + (q - p) * k / n for k in range(n + 1)]
    lines = [samples(p, q) for p, q in segments]
    own = samples(a, b)
    middle = (a + b) / 2
    def overlap(centre):
        lo = (centre[0] - half[0] - 0.06, centre[1] - half[1] - 0.06)
        hi = (centre[0] + half[0] + 0.06, centre[1] + half[1] + 0.06)
        area = 0.0
        for other in boxes + taken:
            dx = min(hi[0], other.get_right()[0]) - max(lo[0], other.get_left()[0])
            dy = min(hi[1], other.get_top()[1]) - max(lo[1], other.get_bottom()[1])
            area += max(dx, 0) * max(dy, 0)
        crossed = sum(1 for line in lines for point in line if _rect_gap(centre, half, point) < 0.06)
        return area + 0.01 * crossed
    def score(centre):
        gap = min(_rect_gap(centre, half, point) for point in own)
        inward = 0.25 if (centre - middle) @ outward < 0 else 0.0
        return gap + inward + 0.05 * float(np.linalg.norm(centre - middle)), gap
    reach_x = abs(b[0] - a[0]) / 2 + half[0] + 1.0
    reach_y = abs(b[1] - a[1]) / 2 + half[1] + 1.0
    spots = [middle + np.array([dx, dy, 0.0]) for dx in np.arange(-reach_x, reach_x + 1e-9, 0.08)
             for dy in np.arange(-reach_y, reach_y + 1e-9, 0.08)]
    ranked = sorted(((score(centre), centre) for centre in spots), key=lambda item: item[0][0])
    for (total, gap), centre in ranked:
        if gap >= 0.08 and overlap(centre) == 0:  # off its own line too, by more than a hairline
            return piece.move_to(centre), total
    return piece.move_to(min(spots, key=overlap)), float("inf")


@draw("flow")
def draw_flow(p):
    from .flowgraph import layout
    spots = layout(p)
    count = len(p["nodes"])
    width = 2.4 if p["layout"] in ("chain", "cycle") else min(2.4, 6.6 / max(
        sum(1 for q in spots.values() if abs(q[1] - y) < 1e-9) for _, y in spots.values()))
    height = 0.5 if p["layout"] == "chain" and count > 6 else 0.62
    if p["layout"] == "cycle":  # the bottom pair of an odd cycle sits close (7 nodes: 2.17 apart), so boxes narrow to fit
        width = min([width] + [abs(a[0] - b[0]) - 0.2 for a in spots.values() for b in spots.values()
                               if a != b and abs(a[1] - b[1]) < height + 0.1])
    room = _side_room(spots, width, height)
    boxes, pieces = {}, {}
    order = {node["id"]: i for i, node in enumerate(p["nodes"])}
    group = VGroup()
    for node in p["nodes"]:
        x, y = spots[node["id"]]
        label = _flow_label(node["label"], width - 0.2, height - 0.12, room - 0.16)
        box = RoundedRectangle(width=width, height=max(height, label.height + 0.16), corner_radius=0.12,
                               color=look().accent, stroke_width=3)
        box.move_to([x, y, 0])
        label.move_to(box)
        boxes[node["id"]] = box
        pieces[node["id"]] = VGroup(box, label)
        group.add(pieces[node["id"]])
    edge_labels, segments, pending = [], [], []
    for edge in p["edges"]:
        start, end = boxes[edge["from"]], boxes[edge["to"]]
        # Trim the arrow to the box edges along its direction.
        direction = end.get_center() - start.get_center()
        length = (direction[0] ** 2 + direction[1] ** 2) ** 0.5
        if length < 1e-6:
            continue
        unit = direction / length
        def exit(box, sign):
            half_w, half_h = box.width / 2, box.height / 2
            tx = half_w / abs(unit[0]) if abs(unit[0]) > 1e-9 else float("inf")
            ty = half_h / abs(unit[1]) if abs(unit[1]) > 1e-9 else float("inf")
            return box.get_center() + sign * unit * (min(tx, ty) + 0.06)
        a, b = exit(start, 1), exit(end, -1)
        if ((b - a) @ unit) <= 0.15:
            continue
        arrow = Arrow(a, b, buff=0, color=look().muted, stroke_width=3, tip_length=0.18, max_tip_length_to_length_ratio=0.3)
        # An arrow appears with whichever of its two nodes appears later.
        owner = pieces[max(edge["from"], edge["to"], key=order.get)]
        owner.add(arrow)
        segments.append((a, b))
        if edge.get("label"):
            normal = np.array([-unit[1], unit[0], 0.0])
            middle = (a + b) / 2
            if normal[0] * middle[0] + normal[1] * middle[1] < 0:  # put the label on the outside of the diagram
                normal = -normal
            pending.append((edge["label"], a, b, normal, owner))
    for label, a, b, normal, owner in pending:  # after every arrow exists, so a label avoids all of them
        # One line, or two when that's narrower: a short arrow between two boxes leaves a narrow corner.
        words = label.split()
        shapes = [label] + ([" ".join(words[:len(words) // 2]) + "\n" + " ".join(words[len(words) // 2:])]
                            if len(words) > 1 else [])
        others = [segment for segment in segments if segment[0] is not a]
        found = [_edge_label_spot(text(shape, 18, look().muted), a, b, normal, list(boxes.values()), edge_labels, others)
                 for shape in shapes]
        placed = min(zip(found, (0.0, 0.1)), key=lambda item: item[0][1] + item[1])[0][0]  # one line wins near-ties
        edge_labels.append(placed)
        owner.add(placed)
    group.parts = [(node["label"], pieces[node["id"]], group) for node in p["nodes"]]
    return group


def _species(item, size):
    parts = []
    if item["coef"] != 1:
        parts.append((str(item["coef"]), "base"))
    parts += formula_segments(item["formula"])
    piece = rich(parts, size)
    if item.get("state"):
        return VGroup(piece, rich([(f"({item['state']})", "base")], int(size * 0.7), look().muted)).arrange(RIGHT, buff=0.05, aligned_edge=DOWN)
    return piece


def _side(items, size):
    group = VGroup()
    for index, item in enumerate(items):
        if index:
            group.add(text("+", size))
        group.add(_species(item, size))
    return group.arrange(RIGHT, buff=0.22)


def _reaction_arrow(kind, conditions):
    if kind == "equilibrium":
        top = Arrow(LEFT * 0.7, RIGHT * 0.7, buff=0, color=look().ink, stroke_width=3, tip_length=0.16).shift(UP * 0.09)
        bottom = Arrow(RIGHT * 0.7, LEFT * 0.7, buff=0, color=look().ink, stroke_width=3, tip_length=0.16).shift(DOWN * 0.09)
        arrow = VGroup(top, bottom)
    else:
        arrow = VGroup(Arrow(LEFT * 0.7, RIGHT * 0.7, buff=0, color=look().ink, stroke_width=3, tip_length=0.2))
    if conditions:
        arrow.add(text(conditions, 18, look().muted).next_to(arrow, UP, buff=0.12))
    return arrow


@draw("reaction")
def draw_reaction(p):
    size = 36
    left, right = _side(p["reactants"], size), _side(p["products"], size)
    arrow = _reaction_arrow(p.get("arrow", "forward"), p.get("conditions"))
    row = VGroup(left, arrow, right).arrange(RIGHT, buff=0.3)
    if row.width > 7.6:  # wrap the products under the arrow rather than shrinking the text
        top = VGroup(left, arrow).arrange(RIGHT, buff=0.3)
        right.next_to(top, DOWN, buff=0.45).align_to(arrow, LEFT)
        row = VGroup(top, right)
    items = [row]
    if p.get("deltaH"):
        value = fmt(p["deltaH"]["value"]).replace("-", "−")
        items.append(text(f"ΔH = {value} {p['deltaH']['unit']}", 26, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.5)


MIN_ARROW = 0.8  # long enough to clear the block; labels carry the exact magnitude
BRIGHT_FORCES = {"gravity": "#FB7185", "normal": "#34D399", "friction": "#FBBF24", "tension": "#C084FC",
                 "drag": "#FBBF24", "spring": "#C084FC"}
INK_FORCES = {"gravity": "#BE123C", "normal": "#047857", "friction": "#B45309", "tension": "#7C3AED",
              "drag": "#B45309", "spring": "#7C3AED"}


def force_color(kind):
    """Each force kind keeps its colour across looks; the light look uses darker inks of the same hues."""
    if kind == "applied":
        return look().ink
    return (INK_FORCES if look().name == "paper" else BRIGHT_FORCES)[kind]


def _direction(degrees):
    radians = math.radians(degrees)
    return np.array([math.cos(radians), math.sin(radians), 0.0])


@draw("free_body")
def draw_free_body(p, biggest=None):
    from .mechanics import net_force
    group = VGroup()
    if p["object"] == "block_on_incline":
        theta = math.radians(p["inclineDeg"])
        run, rise = 5.6 * math.cos(theta), 5.6 * math.sin(theta)
        bottom = np.array([-run / 2, -rise / 2, 0.0])
        ramp = Polygon(bottom, bottom + [run, 0, 0], bottom + [run, rise, 0], color=look().muted, fill_color=look().panel,
                       fill_opacity=1, stroke_width=3)
        along, normal = _direction(p["inclineDeg"]), _direction(90 + p["inclineDeg"])
        centre = bottom + along * 2.8 + normal * 0.45
        body = Square(0.9, color=look().accent, fill_color=look().panel, fill_opacity=1).rotate(theta).move_to(centre)
        group.add(ramp, body)
    else:
        centre = np.array([0.0, 0.0, 0.0])
        body = (Circle(0.5, color=look().accent, fill_color=look().panel, fill_opacity=1) if p["object"] == "ball"
                else Square(1.0, color=look().accent, fill_color=look().panel, fill_opacity=1))
        group.add(Line(LEFT * 2.8 + DOWN * 0.5, RIGHT * 2.8 + DOWN * 0.5, color=look().muted, stroke_width=3), body)
    group.add(Dot(centre, radius=0.06, color=look().ink))
    biggest = biggest or max(force["magnitude"] for force in p["forces"])
    parts = []
    for force in p["forces"]:
        unit = _direction(force["angleDeg"])
        length = max(MIN_ARROW, 2.6 * force["magnitude"] / biggest)
        color = force_color(force["name"])
        tip = centre + unit * length
        piece = VGroup(Arrow(centre, tip, buff=0, color=color, stroke_width=5, tip_length=0.2, max_tip_length_to_length_ratio=0.4),
                       text(f"{force['name']} {fmt(force['magnitude'])} N", 20, color).next_to(tip, unit, buff=0.12))
        group.add(piece)
        parts.append((force["name"], piece, group))
    if p.get("showNet"):
        magnitude, angle = net_force(p["forces"])
        if magnitude < 1e-6:
            group.add(text("net force = 0 (balanced)", 24, look().accent).next_to(group, DOWN, buff=0.4))
        else:
            unit = _direction(angle)
            tip = centre + unit * max(MIN_ARROW, 2.6 * magnitude / biggest)
            net = DashedLine(centre, tip, color=look().accent, stroke_width=5, dash_length=0.12)
            net.add_tip(tip_length=0.2)
            # A net force along another force (only gravity on a ball in flight) would print its label over that
            # force's label: put it beside the tip instead, and name the force when the two are the same.
            along = [f for f in p["forces"] if abs((f["angleDeg"] - angle + 180) % 360 - 180) < 15]
            same = [f for f in along if abs(f["magnitude"] - magnitude) <= 0.02 * magnitude]
            label = text(f"net = {same[0]['name']}" if same else f"net {fmt(magnitude)} N", 22, look().accent)
            side = np.array([-unit[1], unit[0], 0.0])
            label.next_to(tip, side if along else unit, buff=0.25 if along else 0.12)
            piece = VGroup(net, label)
            group.add(piece)
            parts.append(("net", piece, group))
    group.parts = parts
    return group


def _allele_segments(label):
    """'XAXa' -> X with superscript A, X with superscript a; autosomal labels stay plain."""
    if not label.startswith("X"):
        return [(label, "base")]
    segments = []
    for match in re.finditer(r"X([A-Za-z])|Y", label):
        segments += [("X", "base"), (match[1], "sup")] if match[1] else [("Y", "base")]
    return segments


def _phenotype_names(p, labels):
    traits = p.get("traits") or {}
    names = {"dominant": traits.get("dominant"), "recessive": traits.get("recessive")}
    if p.get("dominance", "complete") != "complete" and len(labels) == 3 and traits:
        names = dict(zip(labels, [traits.get("dominant"), traits.get("blend"), traits.get("recessive")]))
    return [names.get(label) or label for label in labels]


@draw("punnett")
def draw_punnett(p):
    from .genetics import cross, dominant_look
    result = cross(p["parent1"], p["parent2"], p.get("dominance", "complete"), p.get("xLinked", False))
    size = 1.45 if len(result.cols) == 2 else 1.25
    font = 34 if len(result.cols) == 2 else 24
    group, parts = VGroup(), []
    for i, row in enumerate(result.grid):
        for j, cell in enumerate(row):
            box = Square(size, color=look().accent if dominant_look(cell) else look().track, stroke_width=4 if dominant_look(cell) else 2)
            box.move_to([j * size, -i * size, 0])
            piece = VGroup(box, rich(_allele_segments(cell), font).move_to(box))
            group.add(piece)
            parts.append((cell, piece, group))
    for j, gamete in enumerate(result.cols):
        group.add(rich(_allele_segments(gamete), font, look().muted).move_to([j * size, size * 0.85, 0]))
    for i, gamete in enumerate(result.rows):
        group.add(rich(_allele_segments(gamete), font, look().muted).move_to([-size * 0.9, -i * size, 0]))
    parents = rich(_allele_segments(p["parent1"]) + [("  ×  ", "base")] + _allele_segments(p["parent2"]), 30, look().ink)
    ratio = " : ".join(map(str, result.ratio))
    names = " : ".join(_phenotype_names(p, result.labels))
    summary = VGroup(text(ratio, 34, look().accent), text(names, 22, look().muted)).arrange(DOWN, buff=0.15)
    body = VGroup(parents, group, summary).arrange(DOWN, buff=0.45)
    body.parts = parts
    return body


# The other STEM renderers register themselves with draw() on import.
from . import render_charts, render_chem, render_phys, render_bio  # noqa: E402,F401
