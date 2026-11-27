"""Drawing for the STEM primitives. Science results are recomputed with the same pure modules the checks use."""
from html import escape
from manim import MarkupText, WHITE
from .chem import formula_segments
from .render_spec import MUTED, SERIF

STEM_DRAW = {}


def draw(name):
    def wrap(fn):
        STEM_DRAW[name] = fn
        return fn
    return wrap


def rich(segments, size=32, color=WHITE):
    """Pango markup handles sub/superscripts on a shared baseline; every piece of text is escaped."""
    tags = {"base": "{}", "sub": "<sub>{}</sub>", "sup": "<sup>{}</sup>"}
    markup = "".join(tags[kind].format(escape(text, quote=False)) for text, kind in segments)
    return MarkupText(markup, font=SERIF, font_size=size, color=color)


def formula(text, size=32, color=WHITE):
    return rich(formula_segments(text), size, color)


def unit_segments(unit):
    head, _, power = unit.partition("^")
    return [(head, "base")] + ([(power, "sup")] if power else [])


def unit_text(unit, size=26, color=MUTED):
    return rich(unit_segments(unit), size, color)
