"""Drawing for chart-like STEM primitives, and the axes helper every chart shares."""
import math
from manim import DOWN, LEFT, RIGHT, UP, Axes, VGroup
from .looks import look
from .numbers import fmt
from .render_spec import text
from .render_stem import draw


def axis_title(axis):
    return f"{axis['label']} ({axis['unit']})" if axis.get("unit") else axis["label"]


def chart_axes(x, y, size=(6.4, 4.4), ticks_x=None, ticks_y=None, tick_size=18):
    """Axes without numbers (no LaTeX), with text tick labels. x and y are {label, unit?, min, max, scale?}.

    ticks_*: None for min/mid/max, [] for none, or a list of values or (value, text) pairs.
    Returns (group, point(vx, vy) -> scene point, axes); group.y_title is the y title, placed above the axes."""
    log_x, log_y = x.get("scale") == "log", y.get("scale") == "log"
    fx = math.log10 if log_x else (lambda v: v)
    fy = math.log10 if log_y else (lambda v: v)
    x0, x1, y0, y1 = fx(x["min"]), fx(x["max"]), fy(y["min"]), fy(y["max"])
    # Ranges start at 0 so the axes always meet at the bottom-left corner, never at a zero inside the range.
    axes = Axes(x_range=[0, x1 - x0, (x1 - x0) / 4], y_range=[0, y1 - y0, (y1 - y0) / 4], x_length=size[0],
                y_length=size[1], tips=False,
                axis_config={"include_numbers": False, "include_ticks": False, "color": look().muted, "stroke_width": 2})

    def point(vx, vy):
        return axes.c2p(fx(vx) - x0, fy(vy) - y0)

    def mid(a, log):
        return math.sqrt(a["min"] * a["max"]) if log else (a["min"] + a["max"]) / 2

    def pairs(ticks, axis, log):
        values = [axis["min"], mid(axis, log), axis["max"]] if ticks is None else ticks
        return [(t, fmt(t)) if not isinstance(t, (tuple, list)) else tuple(t) for t in values]

    group = VGroup(axes)
    for value, label in pairs(ticks_x, x, log_x):
        group.add(text(label, tick_size, look().muted).next_to(point(value, y["min"]), DOWN, buff=0.15))
    for value, label in pairs(ticks_y, y, log_y):
        group.add(text(label, tick_size, look().muted).next_to(point(x["min"], value), LEFT, buff=0.15))
    x_title = text(axis_title(x), 22, look().muted).next_to(group, DOWN, buff=0.25)
    y_title = text(axis_title(y), 22, look().muted).next_to(axes, UP, buff=0.25).align_to(axes, LEFT)
    group.add(x_title, y_title)
    group.y_title = y_title
    return group, point, axes


def number_segments(value, digits=3):
    """digits significant figures, or a × 10ⁿ form for very large and very small numbers."""
    if value != 0 and (abs(value) >= 1e5 or abs(value) < 1e-3):
        exponent = int(math.floor(math.log10(abs(value))))
        mantissa = value / 10 ** exponent
        if abs(round(mantissa, 2)) >= 10:
            mantissa, exponent = mantissa / 10, exponent + 1
        return [(f"{fmt(mantissa)} × 10".replace("-", "−"), "base"), (str(exponent).replace("-", "−"), "sup")]
    shown = fmt(value) if digits == 3 else f"{value:.{digits}g}"
    return [(shown.replace("-", "−"), "base")]


@draw("dimensional_analysis")
def draw_dimensional_analysis(p):
    from manim import Line
    from .render_stem import rich
    from .units import convert, terms
    value, _, struck = convert(p)
    size = 28

    def term_segments(term):
        _, power, name, qualifier = term
        segments = [(name, "base")]
        if qualifier:
            segments += [(" ", "base")] + _qualifier(qualifier)
        if abs(power) != 1:
            segments.append((str(abs(power)), "sup"))
        return segments

    def quantity(amount, unit_terms, where, color=None, digits=3):
        """One line of text (so subscripts share the baseline), with a slash drawn through each cancelled unit."""
        color = color or look().ink
        segments, spans = list(number_segments(amount, digits)), []
        last_sign = 1
        for index, term in enumerate(unit_terms):
            segments.append((" / " if term[1] < 0 and last_sign > 0 else " ", "base"))
            last_sign = 1 if term[1] > 0 else -1
            first = sum(len(t.replace(" ", "")) for t, _ in segments)
            segments += term_segments(term)
            spans.append((index, first, sum(len(t.replace(" ", "")) for t, _ in segments)))
        line = rich(segments, size, color)
        marks = VGroup()
        for index, first, last in spans:
            if where is not None and (where, index) in struck:
                glyphs = VGroup(*line[first:last])
                marks.add(Line(glyphs.get_corner(DOWN + LEFT), glyphs.get_corner(UP + RIGHT), color=look().curves[1],
                               stroke_width=3))
        return VGroup(line, marks)

    row = [quantity(p["start"]["value"], terms(p["start"]["unit"]), "start", digits=4)]
    for index, factor in enumerate(p["factors"]):
        top = quantity(factor["num"]["value"], terms(factor["num"]["unit"]), (index, "num"), digits=4)
        bottom = quantity(factor["den"]["value"], terms(factor["den"]["unit"]), (index, "den"), digits=4)
        bar = Line(LEFT, RIGHT, color=look().ink, stroke_width=2)
        bar.set_width(max(top.width, bottom.width) + 0.2)
        row += [text("×", size), VGroup(top, bar, bottom).arrange(DOWN, buff=0.12)]
    result = VGroup(text("=", size), quantity(value, terms(p["target"]), None, look().accent)).arrange(RIGHT, buff=0.2)
    line = VGroup(*row).arrange(RIGHT, buff=0.2)
    if line.width + result.width + 0.2 <= 7.6:
        body = VGroup(*row, result).arrange(RIGHT, buff=0.2)
    else:
        body = VGroup(line, result).arrange(DOWN, buff=0.4)
    items = [body]
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.45)


def _qualifier(word):
    from .chem import formula_segments, parse_formula
    try:
        parse_formula(word)
        return formula_segments(word)
    except ValueError:
        return [(word, "base")]
