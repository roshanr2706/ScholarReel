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
