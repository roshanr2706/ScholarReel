"""Drawing for chart-like STEM primitives, and the axes helper every chart shares."""
import math
import numpy as np
from manim import DOWN, LEFT, ORIGIN, RIGHT, UP, Axes, Dot, VGroup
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


def _wrapped(label, size, color, width=10):
    import textwrap
    return text("\n".join(textwrap.wrap(label, width)) or label, size, color)


@draw("bar_chart")
def draw_bar_chart(p):
    from manim import Line, Rectangle
    from .charts import bar_range
    bars, highlight = p["bars"], p.get("highlight")
    ticks = bar_range(bars)
    count = len(bars)
    y_axis = {"label": p.get("yLabel") or "value", "unit": p.get("unit"), "min": ticks[0], "max": ticks[-1]}
    group, point, _ = chart_axes({"label": "", "min": 0, "max": count}, y_axis, (6.2, 4.0), [], ticks)
    group.remove(group[-2])  # no x title: the bar labels name the axis
    slot = point(1, 0)[0] - point(0, 0)[0]
    parts, values = [], []
    for index, bar in enumerate(bars):
        color = look().curves[0] if highlight is None or highlight == index else look().muted
        base, top = point(index + 0.5, 0), point(index + 0.5, bar["value"])
        rect = Rectangle(width=slot * 0.62, height=max(abs(top[1] - base[1]), 0.01), stroke_width=0, fill_color=color,
                         fill_opacity=1).move_to((base + top) / 2)
        piece = VGroup(rect)
        error = bar.get("error", 0)
        if error:
            low, high = point(index + 0.5, bar["value"] - error), point(index + 0.5, bar["value"] + error)
            piece.add(Line(low, high, color=look().ink, stroke_width=2.5),
                      Line(low + LEFT * 0.1, low + RIGHT * 0.1, color=look().ink, stroke_width=2.5),
                      Line(high + LEFT * 0.1, high + RIGHT * 0.1, color=look().ink, stroke_width=2.5))
        peak = max(top[1], point(index + 0.5, bar["value"] + error)[1]) if bar["value"] >= 0 else base[1]
        value_color = look().accent if highlight == index else look().ink
        if bar["value"] >= 0:
            value = text(fmt(bar["value"]), 17, value_color).move_to([top[0], peak + 0.2, 0])
        else:
            low = min(top[1], point(index + 0.5, bar["value"] - error)[1])
            value = text(fmt(bar["value"]).replace("-", "−"), 17, value_color).move_to([top[0], low - 0.2, 0])
        piece.add(value)
        values.append(value)
        label = _wrapped(bar["label"], 16, look().ink).next_to(point(index + 0.5, ticks[0]), DOWN, buff=0.15)
        piece.add(label)
        group.add(piece)
        parts.append((bar["label"], piece))
    if ticks[0] < 0:
        group.add(Line(point(0, 0), point(count, 0), color=look().muted, stroke_width=2))
    # The tallest bar's value sits above the plot, where the y title goes: lift the title clear of every value.
    # No rewording could fix this, and DeepSeek ran out of retries trying (live round, "ATP yield" over "30").
    clear = max((v.get_top()[1] for v in values), default=None)
    if clear is not None and group.y_title.get_bottom()[1] < clear + 0.15:
        group.y_title.shift(UP * (clear + 0.15 - group.y_title.get_bottom()[1]))
    items = [group]
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().ink))
    body = VGroup(*items).arrange(DOWN, buff=0.3)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body


def _hue_strip(x0, x1, y, height, slices=18):
    from manim import Rectangle, ManimColor
    import colorsys
    strip = VGroup()
    width = (x1 - x0) / slices
    for k in range(slices):
        r, g, b = colorsys.hsv_to_rgb(0.78 * (1 - k / (slices - 1)), 0.75, 0.95)
        strip.add(Rectangle(width=width * 1.02, height=height, stroke_width=0, fill_color=ManimColor((r, g, b)),
                            fill_opacity=1).move_to([x0 + width * (k + 0.5), y, 0]))
    return strip


def _backed(mob):
    """Text on a patch of background, so a leader line passing behind it doesn't strike it through."""
    from manim import Rectangle
    return VGroup(Rectangle(width=mob.width + 0.08, height=mob.height + 0.04, stroke_width=0, fill_color=look().bg,
                            fill_opacity=1).move_to(mob), mob)


@draw("scale_bar")
def draw_scale_bar(p):
    from manim import Line, Rectangle
    from .charts import format_si, scale_for, scale_position
    scale = scale_for(p)
    width, height = 6.8, 0.36
    x0 = -width / 2
    at = lambda value: x0 + width * scale_position(scale, value)
    group = VGroup()
    if p["kind"] == "custom_log":
        group.add(Rectangle(width=width, height=height, stroke_width=0, fill_color=look().curves[0], fill_opacity=0.55))
    for low, high, name, color in scale["bands"]:
        a, b = at(low), at(high)
        if color is None:
            group.add(_hue_strip(a, b, 0, height))
        else:
            group.add(Rectangle(width=b - a, height=height, stroke_width=0, fill_color=color, fill_opacity=1)
                      .move_to([(a + b) / 2, 0, 0]))
        if name and p["kind"] != "ph":
            label = text(name, 13, "#ffffff")
            if label.width < (b - a) - 0.08:
                group.add(label.move_to([(a + b) / 2, 0, 0]))
    group.add(Rectangle(width=width, height=height, stroke_width=1.5, color=look().muted, fill_opacity=0))
    if p["kind"] == "ph":
        for value in (0, 7, 14):
            group.add(_backed(text(str(value), 15, look().muted).move_to([at(value), -height / 2 - 0.2, 0])))
        for value, name in ((1.5, "acidic"), (7, "neutral"), (12.5, "basic")):
            group.add(_backed(text(name, 15, look().muted).move_to([at(value), -height / 2 - 0.5, 0])))
    else:
        low, high = math.log10(scale["min"]), math.log10(scale["max"])
        step = max(1, round((high - low) / 5))
        for power in range(math.ceil(low), math.floor(high) + 1):
            if power % step == 0:
                group.add(_backed(text(format_si(10 ** power, scale["unit"]), 13, look().muted)
                                  .move_to([at(10 ** power), -height / 2 - 0.22, 0])))
    parts = []
    levels = {1: [], -1: []}
    markers = sorted(p["markers"], key=lambda m: m["value"])
    for index, marker in enumerate(markers):
        side = 1 if index % 2 == 0 else -1
        x = at(marker["value"])
        shown = fmt(marker["value"]) if p["kind"] == "ph" else format_si(marker["value"], scale["unit"])
        label = VGroup(text(marker["label"], 17, look().ink), text(shown, 15, look().accent)).arrange(DOWN, buff=0.05)
        level = 0
        while any(abs(x - other_x) < (label.width + other_w) / 2 + 0.1 and other_level == level
                  for other_x, other_w, other_level in levels[side]):
            level += 1
        levels[side].append((x, label.width, level))
        reach = 0.55 + 0.65 * level + (0.5 if side < 0 else 0)
        end = np.array([x, side * (height / 2 + reach), 0.0])
        line = Line([x, side * height / 2, 0], end, color=look().ink, stroke_width=2)
        label.next_to(end, UP if side > 0 else DOWN, buff=0.06)
        piece = VGroup(line, Dot([x, side * height / 2, 0], radius=0.05, color=look().ink), label)
        group.add_to_back(piece)
        parts.append((marker["label"], piece))
    title = p.get("label") or (scale["title"] + (f" ({scale['unit']})" if scale["unit"] else ""))
    body = VGroup(text(title, 24, look().ink), group).arrange(DOWN, buff=0.35)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body


def _dense(points, step=0.04):
    """Points along a polyline no more than step apart, so a steep stretch still blocks a label."""
    out = []
    for a, b in zip(points, points[1:]):
        count = max(1, int(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * k / count for k in range(count)]
    return out + points[-1:]


def _place_clear(label, anchor, avoid, box, gap=0.12):
    """Move label to the clear spot inside box nearest anchor: no point in avoid within gap of its outline."""
    (x0, y0), (x1, y1) = box
    w, h = label.width / 2 + gap, label.height / 2 + gap
    best = None
    for cx in np.arange(x0 + w, x1 - w + 1e-9, 0.1):
        for cy in np.arange(y0 + h, y1 - h + 1e-9, 0.1):
            distance = (cx - anchor[0]) ** 2 + (cy - anchor[1]) ** 2
            if best is not None and distance >= best[0]:
                continue
            if not any(abs(q[0] - cx) <= w and abs(q[1] - cy) <= h for q in avoid):
                best = (distance, cx, cy)
    if best is None:
        return label.next_to(anchor, UP, buff=gap)
    return label.move_to([best[1], best[2], 0])


@draw("preset_graph")
def draw_preset_graph(p):
    from manim import DashedLine, Line, Rectangle, VMobject
    from .charts import PRESETS
    preset = PRESETS[p["kind"]]
    phase = p.get("highlight")
    x_axis, y_axis = preset["x"], preset["y"]
    group, point, _ = chart_axes(x_axis, y_axis, (6.0, 4.0), preset["ticks_x"], preset["ticks_y"])
    single = len(preset["curves"]) == 1
    avoid = []
    for index, curve in enumerate(preset["curves"]):
        color = (look().muted if phase else look().curves[0]) if single else look().curves[index]
        points = [point(x, y) for x, y in curve]
        avoid += _dense(points)
        group.add(VMobject(color=color, stroke_width=5).set_points_as_corners(points))
    box = (point(x_axis["min"], y_axis["min"])[:2], point(x_axis["max"], y_axis["max"])[:2])
    parts = []
    if phase:
        spec, accent = preset["phases"][phase], look().accent
        words = text(spec.get("text") or phase.replace("_", " "), 20, accent)
        piece = VGroup()
        if spec["kind"] == "span":
            lo, hi = spec["x"]
            for curve in preset["curves"]:
                seg = [point(x, y) for x, y in curve if lo - 1e-9 <= x <= hi + 1e-9]
                if len(seg) > 1:
                    piece.add(VMobject(color=accent, stroke_width=9).set_points_as_corners(seg))
            middle = [q for q in preset["curves"][0] if lo <= q[0] <= hi]
            piece.add(_place_clear(words, point(*middle[len(middle) // 2]), avoid, box))
        elif spec["kind"] == "line":
            a, b = point(x_axis["min"], spec["y"]), point(x_axis["max"], spec["y"])
            piece.add(DashedLine(a, b, color=accent, stroke_width=3), words.next_to(b, UP, buff=0.1).align_to(b, RIGHT))
        elif spec["kind"] == "vline":
            a, b = point(spec["x"], y_axis["min"]), point(spec["x"], y_axis["max"])
            piece.add(DashedLine(a, b, color=accent, stroke_width=3), words.next_to(b, RIGHT, buff=0.1))
        elif spec["kind"] == "band":
            lo, hi = spec["x"]
            a, b = point(lo, y_axis["min"]), point(hi, y_axis["max"])
            piece.add(Rectangle(width=b[0] - a[0], height=b[1] - a[1], stroke_width=0, fill_color=accent,
                                fill_opacity=0.18).move_to((a + b) / 2),
                      words.next_to(point((lo + hi) / 2, y_axis["min"]), DOWN, buff=0.15))
        else:
            for x, y in spec["at"]:
                piece.add(Dot(point(x, y), radius=0.09, color=accent))
            piece.add(_place_clear(words, point(*spec["at"][0]), avoid, box))
        group.add(piece)
        parts.append((phase.split("_")[0], piece))
    items = [text(p.get("label") or p["kind"].replace("_", " "), 24, look().ink)]
    if not single:
        items.append(VGroup(*(VGroup(Line(ORIGIN, RIGHT * 0.4, color=look().curves[i], stroke_width=5),
                                     text(name, 17, look().curves[i])).arrange(RIGHT, buff=0.1)
                              for i, name in enumerate(preset["names"]))).arrange(RIGHT, buff=0.4))
    items.append(group)
    body = VGroup(*items).arrange(DOWN, buff=0.3)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body
