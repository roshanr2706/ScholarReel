"""Drawing for chart-like STEM primitives, and the axes helper every chart shares."""
import math
from manim import DOWN, LEFT, UP, Axes, VGroup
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
