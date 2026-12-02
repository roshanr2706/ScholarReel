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
