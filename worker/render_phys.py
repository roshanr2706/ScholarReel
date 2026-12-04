"""Drawing for the phys STEM primitives. Results are recomputed with the same pure modules the checks use."""
import math
import numpy as np
from manim import DOWN, LEFT, RIGHT, UP, Arrow, Circle, DashedLine, Dot, Line, Polygon, Rectangle, RoundedRectangle, Square, VGroup, VMobject
from .looks import look
from .numbers import fmt
from .render_spec import text
from .render_stem import draw, formula, rich


def bracket(start, end, label, color, side=UP):
    """A dimension line with end ticks and a label beside it."""
    tick = 0.12
    normal = np.array([0.0, 1.0, 0.0]) if abs(end[1] - start[1]) < 1e-9 else np.array([1.0, 0.0, 0.0])
    lines = VGroup(Line(start, end, color=color, stroke_width=3),
                   Line(start - normal * tick, start + normal * tick, color=color, stroke_width=3),
                   Line(end - normal * tick, end + normal * tick, color=color, stroke_width=3))
    return VGroup(lines, text(label, 20, color).next_to(lines, side, buff=0.1))


@draw("wave")
def draw_wave(p):
    from .render_charts import chart_axes
    from .waves import check_wave, wave_samples
    data = wave_samples(p)
    peak = max(abs(y) for curve in data["curves"] for _, y in curve)
    top = 1.45 * peak
    group, point, axes = chart_axes({"label": "position", "unit": "m", "min": 0, "max": data["span"]},
                                    {"label": "displacement", "unit": "m", "min": -1.75 * peak, "max": top}, (6.4, 3.6),
                                    [0, data["span"]], [])
    group.add(DashedLine(point(0, 0), point(data["span"], 0), color=look().track, stroke_width=2, dash_length=0.1))
    mode, a = p["mode"], p["amplitude"]
    parts = []
    if mode == "superpose":
        for curve, color in zip(data["curves"][1:], look().curves[1:]):
            group.add(VMobject(color=color, stroke_width=3).set_points_as_corners([point(x, y) for x, y in curve]))
    styles = [(look().accent, 6)] if mode != "standing" else [(look().accent, 5), (look().muted, 3)]
    for curve, (color, width) in zip(data["curves"], styles):
        group.add(VMobject(color=color, stroke_width=width).set_points_as_corners([point(x, y) for x, y in curve]))
    wavelength = data["wavelength"]
    if mode == "standing":
        for x in data["nodes"]:
            group.add(Dot(point(x, 0), radius=0.07, color=look().ink))
            group.add(text("N", 18, look().ink).next_to(point(x, 0), DOWN, buff=0.12))
        for x in data["antinodes"]:
            group.add(text("A", 18, look().accent).next_to(point(x, a), UP, buff=0.1))
        if p["harmonic"] >= 2:
            span = bracket(point(0, -1.25 * peak), point(data["nodes"][2], -1.25 * peak),
                           f"λ = {fmt(wavelength)} m", look().ink, DOWN)
            group.add(span)
            parts.append(("wavelength", span))
    else:
        crest = wavelength / 4
        if crest + wavelength <= data["span"] + 1e-9:
            span = bracket(point(crest, 1.22 * peak), point(crest + wavelength, 1.22 * peak), f"λ = {fmt(wavelength)} m",
                           look().ink)
            group.add(span)
            parts.append(("wavelength", span))
        if mode == "traveling":  # a superposition's own amplitude is the summary line
            amp = VGroup(Arrow(point(crest, 0), point(crest, a), buff=0, color=look().ink, stroke_width=3,
                               tip_length=0.12, max_tip_length_to_length_ratio=0.3))
            amp.add(text("A", 20, look().ink).next_to(amp, RIGHT, buff=0.08).shift(DOWN * 0.15))
            group.add(amp)
            parts.append(("amplitude", amp))
    derived = check_wave(p)
    lines = []
    if mode == "standing":
        lines.append(text(f"harmonic {p['harmonic']}: λ = 2L/{p['harmonic']} = {fmt(wavelength)} m", 26, look().accent))
    else:
        if mode == "traveling":
            lines.append(text(f"A = {fmt(a)} m", 22, look().ink))
        if derived:
            what = "v = fλ" if mode == "traveling" else "resultant amplitude"
            lines.append(text(f"{what} = {fmt(derived['value'])} {derived['unit']}", 26, look().accent))
    body = VGroup(group, *lines).arrange(DOWN, buff=0.35)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


def zigzag(start, end, color, teeth=6, width=0.14):
    start, end = np.array(start, dtype=float), np.array(end, dtype=float)
    direction = end - start
    length = float(np.linalg.norm(direction))
    unit = direction / length
    normal = np.array([-unit[1], unit[0], 0.0])
    lead = 0.15 * length
    points = [start, start + unit * lead]
    for k in range(teeth):
        points.append(start + unit * (lead + (length - 2 * lead) * (k + 0.5) / teeth) + normal * width * (1 if k % 2 == 0 else -1))
    points += [end - unit * lead, end]
    return VMobject(color=color, stroke_width=4).set_points_as_corners(points)


def battery(centre, color):
    """Long (+) and short (-) plates across a vertical wire at centre."""
    x, y = centre[0], centre[1]
    return VGroup(Line([x - 0.3, y + 0.08, 0], [x + 0.3, y + 0.08, 0], color=color, stroke_width=4),
                  Line([x - 0.16, y - 0.08, 0], [x + 0.16, y - 0.08, 0], color=color, stroke_width=6))


@draw("circuit")
def draw_circuit(p):
    from .electric import solve_circuit
    result = solve_circuit(p)
    wire, ink, muted = look().muted, look().ink, look().muted
    left, right, top, bottom = -2.8, 2.8, 1.6, -1.6
    group, parts = VGroup(), []
    group.add(Line([left, top, 0], [left, 0.08, 0], color=wire, stroke_width=3),
              Line([left, -0.08, 0], [left, bottom, 0], color=wire, stroke_width=3),
              battery([left, 0, 0], ink),
              text(f"{fmt(p['voltage'])} V", 22, ink).next_to([left - 0.3, 0, 0], LEFT, buff=0.1))
    resistors = p["resistors"]

    def label(i):
        r = resistors[i]
        current, volts = result["each"][i]
        return VGroup(text(f"{r['label']} {fmt(r['ohms'])} Ω", 20, ink),
                      text(f"{fmt(current)} A · {fmt(volts)} V", 16, muted)).arrange(DOWN, buff=0.06)

    def horizontal(i, x0, x1, below=False):
        piece = VGroup(zigzag([x0, top, 0], [x1, top, 0], look().accent))
        piece.add(label(i).next_to(piece, DOWN if below else UP, buff=0.12))
        return piece

    def branches(indexes, x0, x1):
        """Vertical resistors between the top and bottom rails, spread from x0 to x1."""
        out = VGroup()
        xs = [x0 + (x1 - x0) * k / max(1, len(indexes) - 1) for k in range(len(indexes))] if len(indexes) > 1 else [x1]
        for i, x in zip(indexes, xs):
            piece = VGroup(Line([x, top, 0], [x, 0.6, 0], color=wire, stroke_width=3),
                           zigzag([x, 0.6, 0], [x, -0.6, 0], look().accent),
                           Line([x, -0.6, 0], [x, bottom, 0], color=wire, stroke_width=3))
            piece.add(label(i).next_to([x + 0.18, 0, 0], RIGHT, buff=0.08))
            out.add(piece)
            parts.append((resistors[i]["label"], piece))
        return out, xs

    topology = p["topology"]
    if topology == "series":
        count = len(resistors)
        slot = (right - left - 0.4) / count
        x = left + 0.2
        for i in range(count):
            a, b = x + 0.15 * slot, x + 0.85 * slot
            group.add(Line([x, top, 0], [a, top, 0], color=wire, stroke_width=3), Line([b, top, 0], [x + slot, top, 0], color=wire, stroke_width=3))
            piece = horizontal(i, a, b, below=count > 2 and i % 2 == 1)  # alternate sides so labels don't meet
            group.add(piece)
            parts.append((resistors[i]["label"], piece))
            x += slot
        group.add(Line([left, top, 0], [left + 0.2, top, 0], color=wire, stroke_width=3),
                  Line([x, top, 0], [right, top, 0], color=wire, stroke_width=3),
                  Line([right, top, 0], [right, bottom, 0], color=wire, stroke_width=3),
                  Line([right, bottom, 0], [left, bottom, 0], color=wire, stroke_width=3))
    else:
        first = 0 if topology == "parallel" else 1
        start = -2.0 if topology == "parallel" else -1.1
        if topology == "series_parallel":
            piece = horizontal(0, -2.6, -1.6)
            group.add(Line([left, top, 0], [-2.6, top, 0], color=wire, stroke_width=3), piece,
                      Line([-1.6, top, 0], [start, top, 0], color=wire, stroke_width=3))
            parts.append((resistors[0]["label"], piece))
        else:
            group.add(Line([left, top, 0], [start, top, 0], color=wire, stroke_width=3))
        rails, xs = branches(list(range(first, len(resistors))), start, right)
        group.add(rails, Line([start, top, 0], [xs[-1], top, 0], color=wire, stroke_width=3),
                  Line([xs[-1], bottom, 0], [left, bottom, 0], color=wire, stroke_width=3))
    summary = text(f"Req = {fmt(result['req'])} Ω    I = {fmt(result['current'])} A", 28, look().accent)
    body = VGroup(group, summary).arrange(DOWN, buff=0.45)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


@draw("field_lines")
def draw_field_lines(p):
    from .electric import BOX, field, field_lines
    warm, cool = ("#BE123C", "#1D4ED8") if look().name == "paper" else ("#FB7185", "#60A5FA")
    group = VGroup()
    if p.get("style") == "arrows":
        for i in range(-7, 8):
            for j in range(-5, 6):
                x, y = i * 0.5, j * 0.5
                if any(math.hypot(x - c["x"], y - c["y"]) < 0.45 for c in p["charges"]):
                    continue
                ex, ey = field(p["charges"], x, y)
                norm = math.hypot(ex, ey)
                if norm < 1e-9:
                    continue
                length = 0.18 + 0.22 * min(1.0, math.log10(1 + 4 * norm) / 1.2)
                d = np.array([ex / norm, ey / norm, 0.0]) * length
                group.add(Arrow([x, y, 0] - d / 2, [x, y, 0] + d / 2, buff=0, color=look().muted, stroke_width=3,
                                tip_length=0.1, max_tip_length_to_length_ratio=0.45))
    else:
        for line in field_lines(p["charges"]):
            if len(line) < 8:
                continue
            points = [np.array([x, y, 0.0]) for x, y in line]
            group.add(VMobject(color=look().muted, stroke_width=2.5).set_points_as_corners(points))
            k = len(points) // 2
            group.add(Arrow(points[k - 3], points[k + 3], buff=0, color=look().muted, stroke_width=2.5, tip_length=0.14,
                            max_tip_length_to_length_ratio=1.0))
    for c in p["charges"]:
        color = warm if c["sign"] == "+" else cool
        radius = 0.2 + 0.04 * c["magnitude"]
        group.add(Circle(radius, color=color, fill_color=color, fill_opacity=1).move_to([c["x"], c["y"], 0]),
                  text(("+" if c["sign"] == "+" else "−") + (str(c["magnitude"]) if c["magnitude"] > 1 else ""), 22,
                       look().bg).move_to([c["x"], c["y"], 0]))
    frame = Rectangle(width=2 * BOX[0], height=2 * BOX[1], stroke_width=0)
    items = [VGroup(frame, group)]
    if p.get("label"):
        items.append(text(p["label"], 24, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.3)


def _arrow(start, end, color, width=5, tip=0.2):
    return Arrow(start, end, buff=0, color=color, stroke_width=width, tip_length=tip, max_tip_length_to_length_ratio=0.35)


def _dashed_arrow(start, end, color):
    line = DashedLine(start, end, color=color, stroke_width=5, dash_length=0.12)
    line.add_tip(tip_length=0.2)
    return line


@draw("vector_add")
def draw_vector_add(p):
    from .mechanics import resultant
    unit = p["unit"]
    tips, x, y = [np.zeros(3)], 0.0, 0.0
    for v in p["vectors"]:
        x += v["magnitude"] * math.cos(math.radians(v["angleDeg"]))
        y += v["magnitude"] * math.sin(math.radians(v["angleDeg"]))
        tips.append(np.array([x, y, 0.0]))
    xs, ys = [t[0] for t in tips], [t[1] for t in tips]
    scale = min(6.0 / max(1e-9, max(xs) - min(xs)), 4.2 / max(1e-9, max(ys) - min(ys)))
    points = [t * scale for t in tips]
    centre = sum(points) / len(points)
    group, parts = VGroup(), []
    for index, (v, a, b) in enumerate(zip(p["vectors"], points[:-1], points[1:])):
        color = look().curves[index]
        direction = (b - a) / max(1e-9, np.linalg.norm(b - a))
        normal = np.array([-direction[1], direction[0], 0.0])
        middle = (a + b) / 2
        if np.dot(normal, middle - centre) < 0:
            normal = -normal
        piece = VGroup(_arrow(a, b, color), text(f"{v['label']} {fmt(v['magnitude'])} {unit}", 20, color)
                       .next_to(middle, normal, buff=0.12))
        group.add(piece)
        parts.append((v["label"], piece))
    magnitude, angle = resultant(p["vectors"])
    end = points[-1]
    if magnitude > 1e-9:
        rx, ry = end[0], end[1]
        if p.get("showComponents"):
            group.add(DashedLine(points[0], [rx, 0, 0], color=look().muted, stroke_width=2),
                      DashedLine([rx, 0, 0], end, color=look().muted, stroke_width=2))
        net = _dashed_arrow(points[0], end, look().accent)
        piece = VGroup(net)
        group.add(piece)
        parts.append(("resultant", piece))
    group.add(Dot(points[0], radius=0.06, color=look().ink))
    # The resultant goes by the name the reel uses for it (v0, F_net). Without one it is spelled out, never a bare
    # letter like R that the same reel may use for something else (range, resistance, the gas constant).
    name = p.get("resultantLabel")
    lines = [text(f"{name} = {fmt(magnitude)} {unit} at {fmt(angle)}°" if name
                  else f"Resultant {fmt(magnitude)} {unit} at {fmt(angle)}°", 28, look().accent)]
    if p.get("showComponents"):
        rx, ry = sum(v["magnitude"] * math.cos(math.radians(v["angleDeg"])) for v in p["vectors"]), \
            sum(v["magnitude"] * math.sin(math.radians(v["angleDeg"])) for v in p["vectors"])
        lines.append(text(f"x part {fmt(rx)} {unit}    y part {fmt(ry)} {unit}", 22, look().muted))
    body = VGroup(group, *lines).arrange(DOWN, buff=0.35)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


@draw("projectile")
def draw_projectile(p):
    from .mechanics import trajectory
    height, g = p.get("height", 0), p.get("g", 9.81)
    path = trajectory(p["v0"], p["angleDeg"], height, g)
    span_x, span_y = max(path["range"], 1e-6), max(path["max_height"], 1e-6)
    sx, sy = 6.2 / span_x, 3.4 / span_y
    origin = np.array([-3.1, -1.7, 0.0])
    at = lambda x, y: origin + np.array([x * sx, y * sy, 0.0])
    group, parts = VGroup(), []
    group.add(Line(at(-0.04 * span_x, 0), at(1.04 * span_x, 0), color=look().muted, stroke_width=3))
    if height > 0:
        group.add(Rectangle(width=0.5, height=height * sy, stroke_width=2, color=look().muted, fill_color=look().panel,
                            fill_opacity=1).move_to(at(0, height / 2)).shift(LEFT * 0.25))
    group.add(VMobject(color=look().curves[0], stroke_width=5).set_points_as_corners([at(x, y) for x, y in path["points"]]))
    theta = math.radians(p["angleDeg"])
    direction = np.array([math.cos(theta) * sx, math.sin(theta) * sy, 0.0])
    direction /= np.linalg.norm(direction)
    start = at(0, height)
    launch = VGroup(_arrow(start, start + direction * 1.1, look().ink),
                    text(f"v0 = {fmt(p['v0'])} m/s at {fmt(p['angleDeg'])}°", 20, look().ink))
    launch[1].next_to(at(0, 0), DOWN, buff=0.15).align_to(at(0, 0), LEFT)
    group.add(launch)
    find = p.get("find", "range")
    color = lambda key: look().accent if key == find else look().ink
    if path["max_height"] > height + 1e-9:
        apex = at(path["apex_x"], path["max_height"])
        piece = VGroup(DashedLine(apex, at(path["apex_x"], 0), color=look().muted, stroke_width=2),
                       Dot(apex, radius=0.08, color=color("max_height")),
                       text(f"max height {fmt(path['max_height'])} m", 20, color("max_height")).next_to(apex, UP, buff=0.12))
        group.add(piece)
        parts.append(("height", piece))
    land = at(path["range"], 0)
    piece = VGroup(Dot(land, radius=0.08, color=color("range")),
                   text(f"range {fmt(path['range'])} m", 20, color("range")).next_to(land, DOWN, buff=0.15))
    group.add(piece)
    parts.append(("range", piece))
    time = text(f"flight time {fmt(path['flight_time'])} s", 24, color("flight_time"))
    body = VGroup(group, time).arrange(DOWN, buff=0.35)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


def _cart(label, mass, width, color):
    box = Rectangle(width=width, height=0.6, color=color, fill_color=look().panel, fill_opacity=1, stroke_width=3)
    return VGroup(box, text(f"{fmt(mass)} kg", 16, look().ink).move_to(box),
                  text(label, 18, look().muted).next_to(box, UP, buff=0.1))


def _velocity(cart, v, biggest, color):
    """An arrow from the cart's leading face and its speed under the track, below the arrow."""
    below = -0.28
    if abs(v) < 1e-9:
        return text("at rest", 17, look().muted).move_to([cart[0].get_center()[0], below, 0])
    length = max(0.3, 0.85 * abs(v) / biggest)
    side = RIGHT if v > 0 else LEFT
    start = cart[0].get_edge_center(side)
    arrow = _arrow(start, start + side * length, color, 4, 0.16)
    return VGroup(arrow, text(f"{fmt(abs(v))} m/s", 17, color).move_to([arrow.get_center()[0], below, 0]))


@draw("collision")
def draw_collision(p):
    from .mechanics import collide
    (a, b), kind = p["bodies"], p["type"]
    v1, v2, lost = collide(a["mass"], a["velocity"], b["mass"], b["velocity"], kind)
    heaviest = max(a["mass"], b["mass"])
    width = lambda m: 0.95 + 0.45 * (m / heaviest) ** (1 / 3)
    biggest = max(abs(a["velocity"]), abs(b["velocity"]), abs(v1), abs(v2), 1e-9)

    def panel(title, carts, speeds):
        track = Line(LEFT * 3.5, RIGHT * 3.5, color=look().muted, stroke_width=2)
        row = VGroup()
        for cart, x in zip(carts, (-1.75, 1.75) if len(carts) == 2 else (0,)):
            cart.shift(np.array([x - cart[0].get_center()[0], 0.02 - cart[0].get_bottom()[1], 0.0]))
            row.add(cart)
        arrows = VGroup(*(_velocity(cart, v, biggest, look().accent) for cart, v in zip(carts, speeds)))
        return VGroup(text(title, 22, look().muted).move_to([-3.2, 1.3, 0], aligned_edge=LEFT), track, row, arrows)

    before = panel("before", [_cart(a["label"], a["mass"], width(a["mass"]), look().curves[0]),
                              _cart(b["label"], b["mass"], width(b["mass"]), look().curves[1])],
                   [a["velocity"], b["velocity"]])
    if kind == "perfectly_inelastic":
        after = panel("after", [_cart(f"{a['label']} + {b['label']}", a["mass"] + b["mass"],
                                      width(a["mass"]) + width(b["mass"]), look().curves[2])], [v1])
    else:
        after = panel("after", [_cart(a["label"], a["mass"], width(a["mass"]), look().curves[0]),
                                _cart(b["label"], b["mass"], width(b["mass"]), look().curves[1])], [v1, v2])
    momentum = a["mass"] * a["velocity"] + b["mass"] * b["velocity"]
    lines = [text(f"p = {fmt(momentum)} kg·m/s before and after", 24, look().accent)]
    lines.append(text(f"KE lost {fmt(lost)} J" if kind == "perfectly_inelastic" else "kinetic energy conserved", 22,
                      look().muted))
    return VGroup(before, after, *lines).arrange(DOWN, buff=0.45)


@draw("energy_bars")
def draw_energy_bars(p):
    from .mechanics import ENERGY_KINDS, energy_total
    snapshots = p["snapshots"]
    kinds = [k for k in ENERGY_KINDS if any(s.get(k, 0) > 0 for s in snapshots)] or ["KE"]
    names = {"KE": "kinetic", "PEg": "gravitational", "PEs": "spring", "thermal": "thermal"}
    colors = dict(zip(ENERGY_KINDS, (*look().curves, look().muted)))
    largest = max(max(s.get(k, 0) for k in kinds) for s in snapshots) or 1
    bar, gap, group_gap = 0.42, 0.06, 0.6
    group, parts = VGroup(), []
    x = 0.0
    for snapshot in snapshots:
        cluster = VGroup()
        for k in kinds:
            value = snapshot.get(k, 0)
            rect = Rectangle(width=bar, height=max(0.02, 3.0 * value / largest), stroke_width=0, fill_color=colors[k],
                             fill_opacity=1).move_to([x + bar / 2, 0, 0], aligned_edge=DOWN)
            cluster.add(rect, text(fmt(value), 15, look().ink).next_to(rect, UP, buff=0.06))
            x += bar + gap
        width = len(kinds) * (bar + gap) - gap
        cluster.add(text(snapshot["label"], 20, look().ink).move_to([x - gap - width / 2, -0.3, 0]),
                    text(f"total {fmt(energy_total(snapshot))} J", 15, look().muted).move_to([x - gap - width / 2, -0.62, 0]))
        group.add(cluster)
        parts.append((snapshot["label"], cluster))
        x += group_gap - gap
    group.add(Line([-0.2, 0, 0], [x - group_gap + 0.2, 0, 0], color=look().muted, stroke_width=2))
    legend = VGroup(*(VGroup(Square(0.22, stroke_width=0, fill_color=colors[k], fill_opacity=1),
                             text(names[k], 18, look().muted)).arrange(RIGHT, buff=0.1) for k in kinds)).arrange(RIGHT, buff=0.35)
    body = VGroup(legend, group, text("energy in J", 18, look().muted)).arrange(DOWN, buff=0.4)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


@draw("oscillator")
def draw_oscillator(p):
    from .mechanics import oscillator_state
    state = oscillator_state(p["phase"])
    group = VGroup()
    v_color, a_color = look().accent, look().curves[1]

    def arrows(origin, direction_v, direction_a):
        out = VGroup()
        for sign, direction, color, name in ((state["v"], direction_v, v_color, "v"), (state["a"], direction_a, a_color, "a")):
            if sign == 0:
                continue
            end = origin + direction * sign * 1.1
            out.add(_arrow(origin, end, color, 5, 0.18), text(name, 22, color).next_to(end, UP, buff=0.08))
            origin = origin + DOWN * 0.45
        return out

    if p["kind"] == "spring":
        amp = 2.0
        floor = -0.4
        group.add(Rectangle(width=0.25, height=1.4, stroke_width=0, fill_color=look().muted, fill_opacity=1)
                  .move_to([-3.4, floor + 0.7, 0]),
                  Line([-3.5, floor, 0], [3.4, floor, 0], color=look().muted, stroke_width=3))
        x = state["x"] * amp
        block = Square(0.8, color=look().accent, fill_color=look().panel, fill_opacity=1).move_to([x, floor + 0.4, 0])
        group.add(zigzag([-3.27, floor + 0.4, 0], [x - 0.4, floor + 0.4, 0], look().ink, teeth=10, width=0.18), block)
        for mark, name in ((-amp, "−A"), (0, "0"), (amp, "+A")):
            group.add(DashedLine([mark, floor - 0.1, 0], [mark, floor + 1.6, 0], color=look().track, stroke_width=2),
                      text(name, 20, look().muted).next_to([mark, floor - 0.1, 0], DOWN, buff=0.1))
        group.add(arrows(np.array([x, floor + 1.25, 0.0]), RIGHT, RIGHT))
    else:
        pivot, length = np.array([0.0, 2.2, 0.0]), 3.4
        amp = math.radians(p.get("amplitudeDeg", 20))
        theta = state["x"] * amp
        bob = pivot + length * np.array([math.sin(theta), -math.cos(theta), 0.0])
        swing = VMobject(color=look().track, stroke_width=2).set_points_as_corners(
            [pivot + length * np.array([math.sin(t), -math.cos(t), 0.0]) for t in np.linspace(-amp, amp, 40)])
        group.add(Line(pivot + LEFT * 0.6, pivot + RIGHT * 0.6, color=look().muted, stroke_width=4),
                  DashedLine(pivot, pivot + DOWN * length, color=look().track, stroke_width=2), swing,
                  Line(pivot, bob, color=look().ink, stroke_width=3),
                  Circle(0.28, color=look().accent, fill_color=look().panel, fill_opacity=1).move_to(bob))
        tangent = np.array([math.cos(theta), math.sin(theta), 0.0])
        group.add(arrows(bob + UP * 0.0 + tangent * 0.0 + np.array([0, 0.75, 0]), tangent, tangent))
    notes = {"0": "+A: at rest, all potential energy", "quarter": "at 0: fastest, all kinetic energy",
             "half": "−A: at rest, all potential energy", "three_quarter": "at 0: fastest, all kinetic energy"}
    zero = [f"{name} = 0" for name in ("v", "a") if state[name] == 0]
    lines = [text(notes[p["phase"]], 21, look().ink), text(", ".join(zero), 20, look().muted)]
    items = [group, *lines]
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.35)


def _element_shape(element, half, color):
    if element.endswith("lens"):
        out = element == "converging_lens"
        group = VGroup(Line([0, -half, 0], [0, half, 0], color=color, stroke_width=4))
        for sign in (1, -1):
            tip = np.array([0, sign * half, 0])
            back = tip - sign * np.array([0, 0.22, 0]) if out else tip + sign * np.array([0, 0.22, 0])
            group.add(Line(tip if out else back, (back if out else tip) + np.array([0.16, 0, 0]), color=color,
                           stroke_width=4),
                      Line(tip if out else back, (back if out else tip) + np.array([-0.16, 0, 0]), color=color,
                           stroke_width=4))
        return group
    bulge = -0.18 if element == "concave_mirror" else 0.18
    points = [np.array([bulge * (y / half) ** 2, y, 0]) for y in np.linspace(-half, half, 30)]
    surface = VMobject(color=color, stroke_width=5).set_points_smoothly(points)
    hatch = VGroup(*(Line(pt, pt + np.array([0.16, -0.12, 0]), color=look().muted, stroke_width=2)
                     for pt in points[::3]))
    return VGroup(surface, hatch)


def _arrow_up(x, height, color, dashed=False):
    start, end = np.array([x, 0.0, 0.0]), np.array([x, height, 0.0])
    if dashed:
        line = DashedLine(start, end, color=color, stroke_width=5, dash_length=0.1)
        line.add_tip(tip_length=0.18)
        return line
    return Arrow(start, end, buff=0, color=color, stroke_width=5, tip_length=0.18, max_tip_length_to_length_ratio=0.3)


@draw("ray_diagram")
def draw_ray_diagram(p):
    from .optics import MIRRORS, describe, image, image_x, signed_focal
    element, unit = p["element"], p.get("unit", "cm")
    f = signed_focal(element, p["focal"])
    do, ho = p["objectDistance"], p["objectHeight"]
    result = image(element, f, do, ho)
    di, hi = result["di"], result["hi"]
    mirror = element in MIRRORS
    xi = image_x(element, di)
    marks = [-do, xi, -abs(f), abs(f)] + ([-2 * abs(f), 2 * abs(f)] if not mirror else [-2 * f])
    left, right = min(marks + [0]) * 1.12, max(marks + [0]) * 1.12
    if mirror:
        right = max(right, 0.25 * (right - left))
    else:
        right = max(right, 0.3 * (right - left))
    sx = 7.0 / (right - left)
    sy = 1.35 / max(ho, abs(hi))
    shift = -(left + right) / 2 * sx
    at = lambda x, y: np.array([x * sx + shift, y * sy, 0.0])
    half = 1.35 + 0.35
    group = VGroup(Line(at(left, 0), at(right, 0), color=look().muted, stroke_width=2))
    focal_points = [(-f, "F"), (-2 * f, "C")] if mirror else [(-abs(f), "F"), (abs(f), "F′")]
    for x, name in focal_points:
        group.add(Dot(at(x, 0), radius=0.05, color=look().muted),
                  text(name, 18, look().muted).next_to(at(x, 0), DOWN, buff=0.12))
    group.add(_element_shape(element, half, look().ink).shift(at(0, 0)))
    group.add(_arrow_up(at(-do, 0)[0], ho * sy, look().ink),
              text("object", 17, look().ink).next_to(at(-do, 0), DOWN, buff=0.12))
    image_piece = VGroup(_arrow_up(at(xi, 0)[0], hi * sy, look().accent, dashed=not result["real"]),
                         text("image", 17, look().accent).next_to(at(xi, hi), UP if hi > 0 else DOWN, buff=0.1))
    group.add(image_piece)
    tip = np.array([-do, ho])
    image_tip = np.array([di, hi])  # unfolded: a mirror's rays are worked as a lens's, then reflected
    edge = left if mirror else right
    rays = VGroup()
    for index, y in enumerate((ho, 0.0, hi)):
        color = look().curves[index]
        hit = np.array([0.0, y])
        incoming = Line(at(*tip), at(*hit), color=color, stroke_width=3)
        direction = image_tip - hit if result["real"] else hit - image_tip
        if abs(direction[0]) < 1e-12:
            continue
        direction = direction / abs(direction[0])
        reach = abs(edge) if not result["real"] else max(abs(edge), abs(di) * 1.08)
        end = hit + direction * reach
        limit = (half + 0.25) / sy  # keep rays inside the band the element spans
        if abs(end[1]) > limit and abs(direction[1]) > 1e-12:
            end = hit + direction * max(0.0, (limit * (1 if direction[1] > 0 else -1) - hit[1]) / direction[1])
        if mirror:
            end = np.array([-end[0], end[1]])
        outgoing = Line(at(*hit), at(*end), color=color, stroke_width=3)
        rays.add(incoming, outgoing)
        if not result["real"]:
            back = np.array([xi, hi])
            rays.add(DashedLine(at(*hit), at(*back), color=color, stroke_width=2, dash_length=0.08))
    group.add(rays)
    summary = rich([(f"image: {describe(result, unit)}", "base")], 22, look().accent)
    given = text(f"f = {fmt(p['focal'])} {unit}, object at {fmt(do)} {unit}", 20, look().muted)
    body = VGroup(group, given, summary).arrange(DOWN, buff=0.35)
    body.parts = [("image", image_piece, body), ("rays", rays, body)]
    return body
