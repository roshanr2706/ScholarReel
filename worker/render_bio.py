"""Drawing for the bio STEM primitives. Results are recomputed with the same pure modules the checks use."""
import math
import numpy as np
from manim import DOWN, LEFT, RIGHT, UP, Arrow, Circle, DashedLine, Dot, Line, Polygon, Rectangle, RoundedRectangle, Square, VGroup, VMobject
from .looks import look
from .numbers import fmt
from .render_spec import text
from .render_stem import draw, formula, rich


BRIGHT_BASES = {"A": "#34D399", "T": "#FB7185", "U": "#FB7185", "G": "#FBBF24", "C": "#60A5FA"}
INK_BASES = {"A": "#047857", "T": "#BE123C", "U": "#BE123C", "G": "#B45309", "C": "#1D4ED8"}
CELL = 0.3


def base_color(letter):
    return (INK_BASES if look().name == "paper" else BRIGHT_BASES).get(letter, look().muted)


def strand(residues, group=False, mark=None):
    """Letters in coloured boxes, with a gap after every codon when group is set; mark: a 0-based index to outline."""
    cells, x = VGroup(), 0.0
    for i, letter in enumerate(residues):
        color = base_color(letter)
        box = Rectangle(width=CELL, height=0.42, color=color, stroke_width=2).move_to([x, 0, 0])
        if i == mark:
            box.set_stroke(look().accent, 5)
        cells.add(VGroup(box, text(letter, 18, color, mono=True).move_to(box)))
        x += CELL + (0.14 if group and i % 3 == 2 else 0)
    return cells


def ends(row, left="5′", right="3′"):
    return VGroup(text(left, 16, look().muted).next_to(row, LEFT, buff=0.12), row,
                  text(right, 16, look().muted).next_to(row, RIGHT, buff=0.12))


def amino_row(row, names):
    """Amino-acid names centred under each codon of a grouped strand."""
    out = VGroup()
    for k, name in enumerate(names):
        codon = VGroup(*row[3 * k:3 * k + 3])
        out.add(text(name, 16, look().accent if name == "Stop" else look().ink).next_to(codon, DOWN, buff=0.15))
    return out


def captioned(caption, row):
    return VGroup(text(caption, 18, look().muted), row).arrange(DOWN, buff=0.12)


@draw("sequence")
def draw_sequence(p):
    from .molbio import complement, mutation_result, to_rna, transcribe, translate
    kind, residues, op = p["kind"], p["residues"], p.get("op", "none")
    strand_kind = p.get("strand", "coding")
    items = []
    if op == "none":
        row = strand(residues)
        name = {"dna": "DNA", "rna": "RNA", "protein": "protein"}[kind]
        items.append(captioned(name, ends(row, "N", "C") if kind == "protein" else ends(row)))
    elif op == "complement":
        top, bottom = strand(residues), strand(complement(residues))
        bottom.next_to(top, DOWN, buff=0.35)
        bonds = VGroup(*(Line(a.get_bottom(), b.get_top(), color=look().track, stroke_width=2) for a, b in zip(top, bottom)))
        items.append(VGroup(ends(top), bonds, ends(bottom, "3′", "5′")))
    elif op == "transcribe":
        items += [captioned(f"DNA ({strand_kind} strand)", ends(strand(residues))),
                  Arrow(UP * 0.35, DOWN * 0.35, buff=0, color=look().accent, stroke_width=4, tip_length=0.15),
                  captioned("mRNA", ends(strand(transcribe(residues, strand_kind))))]
    elif op == "translate":
        if kind == "dna":
            items.append(captioned(f"DNA ({strand_kind} strand)", strand(residues, group=True)))
        rna = to_rna(residues, kind, strand_kind)
        row = strand(rna, group=True)
        items.append(captioned("mRNA", VGroup(row, amino_row(row, translate(rna)))))
    else:
        before, after, kind_name = mutation_result(p)
        m = p["mutation"]
        old = strand(before, group=True, mark=m["position"] - 1 if m["kind"] != "insertion" else None)
        new = strand(after, group=True, mark=m["position"] - 1 if m["kind"] != "deletion" else None)
        items += [captioned("original mRNA", VGroup(old, amino_row(old, translate(before)))),
                  captioned(f"after the {m['kind']}", VGroup(new, amino_row(new, translate(after)))),
                  text(f"{kind_name} mutation", 30, look().accent)]
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().muted))
    return VGroup(*items).arrange(DOWN, buff=0.4)


@draw("gel")
def draw_gel(p):
    from .molbio import band_y
    ladder, lanes = p["ladder"], p["lanes"]
    lane_w, height = 0.9, 4.4
    count = len(lanes) + 1
    gel = Rectangle(width=count * lane_w + 0.3, height=height + 0.5, color=look().track, fill_color=look().panel,
                    fill_opacity=1, stroke_width=2)
    left, top = gel.get_left()[0] + 0.15, gel.get_top()[1] - 0.25
    group, parts = VGroup(gel), []

    def lane_x(i):
        return left + lane_w * (i + 0.5)

    def bands(i, sizes, color):
        out = VGroup()
        for size in sizes:
            y = top - 0.25 - band_y(size, ladder) * (height - 0.3)
            out.add(Rectangle(width=lane_w * 0.7, height=0.08, stroke_width=0, fill_color=color, fill_opacity=1)
                    .move_to([lane_x(i), y, 0]))
        return out

    for i in range(count):
        group.add(Rectangle(width=lane_w * 0.7, height=0.12, stroke_width=1.5, color=look().muted)
                  .move_to([lane_x(i), top, 0]))
    group.add(text("ladder", 16, look().muted).next_to([lane_x(0), gel.get_top()[1], 0], UP, buff=0.12))
    ladder_bands = bands(0, ladder, look().muted)
    group.add(ladder_bands)
    for band, size in zip(ladder_bands, ladder):
        label = text(f"{size:g}", 15, look().muted).move_to(band)
        group.add(label.shift(RIGHT * (gel.get_left()[0] - 0.12 - label.get_right()[0])))
    group.add(text("bp", 15, look().muted).next_to([gel.get_left()[0] - 0.12, gel.get_top()[1], 0], UP + LEFT, buff=0.05))
    for i, lane in enumerate(lanes, start=1):
        piece = VGroup(bands(i, lane["bands"], look().accent),
                       text(lane["label"], 16, look().ink).next_to([lane_x(i), gel.get_top()[1], 0], UP, buff=0.12))
        group.add(piece)
        parts.append((lane["label"], piece))
    items = [group]
    if p.get("label"):
        items.append(text(p["label"], 24, look().muted))
    body = VGroup(*items).arrange(DOWN, buff=0.35)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body
