"""Drawing for the STEM primitives. Science results are recomputed with the same pure modules the checks use."""
from html import escape
import re
from manim import DOWN, LEFT, RIGHT, UP, Line, MarkupText, VGroup, WHITE
from .chem import formula_segments
from .numbers import fmt
from .render_spec import ACCENT, MUTED, SERIF, text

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


def symbol_segments(symbol):
    """'v0' -> v with a subscript 0; other symbols stay as they are."""
    match = re.fullmatch(r"([A-Za-z]+?)(\d+)", symbol)
    return [(match[1], "base"), (match[2], "sub")] if match else [(symbol, "base")]


def quantity_line(symbol, value, unit, size=30, color=WHITE):
    return rich(symbol_segments(symbol) + [(f" = {fmt(value)} ", "base")] + unit_segments(unit), size, color)


@draw("term_card")
def draw_term_card(p):
    items = [text(p["term"], 48, ACCENT), text(p["definition"], 30)]
    if p.get("example"):
        items.append(text(f"e.g. {p['example']}", 26, MUTED))
    return VGroup(*items).arrange(DOWN, buff=0.45)


@draw("compare")
def draw_compare(p):
    count = len(p["columns"])
    width = 7.6 / count
    def row(cells, size, color):
        group = VGroup(*(text(cell, size, color, width=width - 0.25) for cell in cells))
        for index, cell in enumerate(group):
            cell.move_to(RIGHT * (index - (count - 1) / 2) * width)
        return group
    rows = [row([c["heading"] for c in p["columns"]], 30, ACCENT)]
    rows += [row(r["cells"], 24, WHITE) for r in p["rows"]]
    table = VGroup(*rows).arrange(DOWN, buff=0.45)
    for r in rows:  # keep columns aligned after arrange() recentres each row
        for index, cell in enumerate(r):
            cell.set_x((index - (count - 1) / 2) * width)
    rule = Line(LEFT * 3.8, RIGHT * 3.8, color=MUTED, stroke_width=2).next_to(rows[0], DOWN, buff=0.2)
    dividers = VGroup(*(Line(UP * table.height / 2, DOWN * table.height / 2, color="#334155", stroke_width=2)
                        .move_to(table).set_x((index + 1 - count / 2) * width) for index in range(count - 1)))
    return VGroup(table, rule, dividers)


def draw_equation(p):
    from .formulas import FORMULAS, solve
    symbol, value, unit = solve(p["formula"], p["given"])
    items = [text(FORMULAS[p["formula"]]["display"], 40)]
    if p.get("label"):
        items.append(text(p["label"], 24, MUTED))
    items += [quantity_line(g["symbol"], g["value"], g["unit"], 28, MUTED) for g in p["given"]]
    items += [text(step, 26, WHITE) for step in p.get("steps", [])]
    items.append(quantity_line(symbol, value, unit, 40, ACCENT))
    return VGroup(*items).arrange(DOWN, buff=0.35)
