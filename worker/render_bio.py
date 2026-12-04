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


@draw("pedigree")
def draw_pedigree(p):
    from .genetics import ROMAN, pedigree_layout
    people = p["people"]
    spots, couples, sibships = pedigree_layout(people)
    size = 0.5
    group, parts, symbols = VGroup(), [], {}
    for person in people:
        x, y = spots[person["id"]]
        shape = (Square(size) if person["sex"] == "male" else Circle(size / 2)).move_to([x, y, 0])
        shape.set_stroke(look().ink, 3)
        if person["affected"]:
            shape.set_fill(look().ink, 1)
        piece = VGroup(shape)
        if person.get("carrier"):
            piece.add(Dot([x, y, 0], radius=0.08, color=look().ink))
        piece.add(text(person["id"], 16, look().muted).next_to(shape, DOWN, buff=0.1))
        symbols[person["id"]] = shape
        group.add(piece)
        parts.append((person["id"], piece))
    lines = VGroup()
    half = size / 2
    for a, b in couples:
        (xa, ya), (xb, yb) = spots[a], spots[b]
        left, right = sorted([(xa, ya), (xb, yb)])
        lines.add(Line([left[0] + half, left[1], 0], [right[0] - half, right[1], 0], color=look().ink, stroke_width=3))
    for (a, b), children in sibships:
        mid_x = (spots[a][0] + spots[b][0]) / 2
        top_y = spots[a][1]
        bar_y = top_y - 0.85
        xs = [spots[c][0] for c in children]
        lines.add(Line([mid_x, top_y, 0], [mid_x, bar_y, 0], color=look().ink, stroke_width=3))
        lines.add(Line([min(xs + [mid_x]), bar_y, 0], [max(xs + [mid_x]), bar_y, 0], color=look().ink, stroke_width=3))
        for c in children:
            lines.add(Line([spots[c][0], bar_y, 0], [spots[c][0], spots[c][1] + half, 0], color=look().ink, stroke_width=3))
    group.add_to_back(lines)
    left_edge = min(x for x, _ in spots.values()) - 0.75
    for g in sorted({person["generation"] for person in people}):
        y = next(spots[q["id"]][1] for q in people if q["generation"] == g)
        group.add(text(ROMAN[g - 1], 22, look().muted).move_to([left_edge, y, 0]))
    key = [VGroup(Square(0.26).set_fill(look().ink, 1).set_stroke(look().ink, 2), text("affected", 18, look().muted))
           .arrange(RIGHT, buff=0.12)]
    if any(q.get("carrier") for q in people):
        key.append(VGroup(VGroup(Square(0.26).set_stroke(look().ink, 2), Dot(radius=0.05, color=look().ink)),
                          text("carrier", 18, look().muted)).arrange(RIGHT, buff=0.12))
    items = [group, VGroup(*key).arrange(RIGHT, buff=0.5)]
    if p.get("mode"):
        items.append(text(p["mode"].replace("_", " "), 24, look().accent))
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().muted))
    body = VGroup(*items).arrange(DOWN, buff=0.4)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


@draw("hardy_weinberg")
def draw_hardy_weinberg(p):
    from .genetics import hardy_weinberg
    values = hardy_weinberg(p["given"], p["value"])
    find = p.get("find", "2pq")
    head = VGroup(text(f"p = {fmt(values['p'])}", 30), text(f"q = {fmt(values['q'])}", 30)).arrange(RIGHT, buff=0.8)
    rule = rich([("p", "base"), ("2", "sup"), (" + 2pq + q", "base"), ("2", "sup"), (" = 1", "base")], 26, look().muted)
    bars, parts = VGroup(), []
    for k, (key, genotype, segments) in enumerate((("p2", "AA", [("p", "base"), ("2", "sup")]),
                                                   ("2pq", "Aa", [("2pq", "base")]),
                                                   ("q2", "aa", [("q", "base"), ("2", "sup")]))):
        value = values[key]
        color = look().accent if key == find else look().muted
        bar = Rectangle(width=1.3, height=max(0.02, 3.2 * value), stroke_width=0, fill_color=color, fill_opacity=1)
        bar.move_to([k * 2.1, 0, 0], aligned_edge=DOWN)
        lines = [text(fmt(value), 24, color)]
        if p.get("population"):
            lines.append(text(f"({fmt(round(value * p['population']))} of {fmt(p['population'])})", 16, look().muted))
        piece = VGroup(bar, VGroup(*lines).arrange(DOWN, buff=0.06).next_to(bar, UP, buff=0.12),
                       VGroup(rich(segments, 24), text(genotype, 20, look().muted)).arrange(DOWN, buff=0.08)
                       .next_to([k * 2.1, 0, 0], DOWN, buff=0.15))
        bars.add(piece)
        parts.append((genotype, piece))
    bars.add(Line([-1.0, 0, 0], [5.2, 0, 0], color=look().muted, stroke_width=2))
    body = VGroup(head, rule, bars).arrange(DOWN, buff=0.45)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


@draw("tree")
def draw_tree(p):
    from manim import Line
    from .biology import leaves, trait_paths, tree_layout
    nodes, edges = tree_layout(p["tree"])
    names = leaves(p["tree"])
    depth = max(x for x, _ in nodes.values()) or 1
    sx = 4.6 / depth
    sy = min(0.7, 4.2 / max(1, len(names) - 1))
    at = lambda x, y: np.array([x * sx - 3.0, y * sy, 0.0])
    group = VGroup()
    color = look().ink
    for parent, child in edges:
        (px, py), (cx, cy) = nodes[parent], nodes[child]
        group.add(Line(at(px, py), at(px, cy), color=color, stroke_width=3),
                  Line(at(px, cy), at(cx, cy), color=color, stroke_width=3))
    root_x, root_y = nodes[()]
    group.add(Line(at(root_x, root_y) + LEFT * 0.35, at(root_x, root_y), color=color, stroke_width=3))
    parts = []
    leaf_paths = sorted((path for path in nodes if path not in {e[0] for e in edges}), key=lambda q: -nodes[q][1])
    for name, path in zip(names, leaf_paths):
        label = text(name, 22, look().ink).next_to(at(*nodes[path]), RIGHT, buff=0.15)
        group.add(label)
        parts.append((name, label))
    for path, labels in trait_paths(p).items():
        (cx, cy) = nodes[path]
        px = nodes[path[:-1]][0]
        middle = at((px + cx) / 2, cy)
        tick = Line(middle + UP * 0.16, middle + DOWN * 0.16, color=look().accent, stroke_width=5)
        words = VGroup(*(text(label, 16, look().accent) for label in labels)).arrange(UP, buff=0.04)
        words.next_to(middle, UP, buff=0.18)
        backing = Rectangle(width=words.width + 0.12, height=words.height + 0.08, stroke_width=0, fill_color=look().bg,
                            fill_opacity=1).move_to(words)
        piece = VGroup(tick, backing, words)
        group.add(piece)
        parts.append((labels[0], piece))
    items = [group]
    if p.get("label"):
        items.insert(0, text(p["label"], 24, look().muted))
    body = VGroup(*items).arrange(DOWN, buff=0.4)
    body.parts = [(name, piece, body) for name, piece in parts]
    return body


def _jitter(count, x0, x1, y0, y1, seed, avoid=0.6):
    """count positions on a fixed jittered grid (6 x 2 slots), the same every render, clear of the centre column."""
    slots = []
    xs = [x for x in np.linspace(x0, x1, 7) if abs(x) > avoid][:6]
    for row, y in enumerate((y0, y1)):
        for col, x in enumerate(xs):
            slots.append((x, y, row, col))
    state = seed
    out = []
    order = sorted(range(len(slots)), key=lambda i: ((i * 7 + seed) % len(slots)))
    for i in order[:count]:
        x, y, row, col = slots[i]
        state = (state * 1103515245 + 12345) % 2 ** 31
        dx = (state % 1000 / 1000 - 0.5) * 0.3
        state = (state * 1103515245 + 12345) % 2 ** 31
        dy = (state % 1000 / 1000 - 0.5) * 0.25
        out.append(np.array([x + dx, y + dy, 0.0]))
    return out


@draw("membrane_transport")
def draw_membrane_transport(p):
    from manim import Line
    from .biology import MODE_NAMES, net_direction
    mode = p["mode"]
    net = net_direction(mode, p["outside"], p["inside"], p.get("direction"))
    width, gap = 7.0, (0.55 if mode in ("facilitated", "active") else 0.0)
    group = VGroup()
    head_color, tail_color = look().curves[1], look().muted
    for x in np.arange(-width / 2 + 0.12, width / 2, 0.26):
        if gap and abs(x) < gap:
            continue
        for y, sign in ((0.36, -1), (-0.36, 1)):
            group.add(Line([x, y, 0], [x, y + sign * 0.26, 0], color=tail_color, stroke_width=2),
                      Circle(0.1, stroke_width=0, fill_color=head_color, fill_opacity=1).move_to([x, y, 0]))
    if mode == "facilitated":
        for side in (-1, 1):
            group.add(RoundedRectangle(corner_radius=0.12, width=0.32, height=1.1, stroke_width=2, color=look().ink,
                                       fill_color=look().panel, fill_opacity=1).move_to([side * 0.33, 0, 0]))
    if mode == "active":
        pump = RoundedRectangle(corner_radius=0.18, width=0.9, height=1.2, stroke_width=2, color=look().ink,
                                fill_color=look().panel, fill_opacity=1)
        group.add(pump, text("ATP", 18, look().accent).next_to(pump, DOWN + RIGHT, buff=0.08))
    particle = look().curves[0]
    for count, (y0, y1), seed in ((p["outside"], (1.05, 1.65), 3), (p["inside"], (-1.05, -1.65), 11)):
        for point in _jitter(int(round(count)), -width / 2 + 0.4, width / 2 - 0.4, y0, y1, seed):
            group.add(Circle(0.11, stroke_width=0, fill_color=particle, fill_opacity=1).move_to(point))
    # Named sides: a membrane isn't always a cell's (protons pumped into a mitochondrion's intermembrane space).
    sides = p.get("sides")
    outer, inner = (sides["outside"], sides["inside"]) if sides else ("outside", "inside")
    group.add(text(outer, 18, look().muted).next_to([-width / 2 + 0.05, 2.1, 0], RIGHT, buff=0),
              text(inner, 18, look().muted).next_to([-width / 2 + 0.05, -2.1, 0], RIGHT, buff=0))
    parts = []
    if net:
        sign = -1 if net == "in" else 1
        arrow = Arrow([0, -sign * 1.2, 0], [0, sign * 1.2, 0], buff=0, color=look().accent, stroke_width=7,
                      tip_length=0.25, max_tip_length_to_length_ratio=0.3)
        if mode == "osmosis":
            arrow.add(text("H₂O", 18, look().accent).next_to(arrow.get_start(), RIGHT, buff=0.15))
        group.add(arrow)
        parts.append(("net", arrow))
    name = MODE_NAMES[mode] + ("" if mode == "osmosis" else f" of {p['particle']}")
    if mode == "osmosis":
        caption = {"in": f"water moves into the {inner}" if sides else "water moves into the cell",
                   "out": f"water moves into the {outer}" if sides else "water moves out of the cell",
                   None: "no net movement of water"}[net]
        key = text(f"dots: {p['particle']} (solute)", 18, look().muted)
    else:
        caption = {"in": f"net movement: into the {inner}" if sides else "net movement: into the cell",
                   "out": f"net movement: into the {outer}" if sides else "net movement: out of the cell",
                   None: "no net movement"}[net]
        key = None
    items = [text(p.get("label") or name, 24, look().ink), group, text(caption, 24, look().accent)]
    if key is not None:
        items.append(key)
    body = VGroup(*items).arrange(DOWN, buff=0.35)
    body.parts = [(word, piece, body) for word, piece in parts]
    return body
