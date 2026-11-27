"""Punnett crosses. Pure Python: no Manim."""
import itertools
import math
import re
from functools import reduce
from typing import NamedTuple


class Cross(NamedTuple):
    rows: list
    cols: list
    grid: list
    ratio: tuple
    labels: list


def _pair(a, b):
    """Canonical allele pair: uppercase (dominant) first."""
    return "".join(sorted(a + b, key=lambda allele: (allele.islower(), allele)))


def _genes(genotype):
    if not re.fullmatch(r"(?:[A-Za-z]{2}){1,2}", genotype or ""):
        raise ValueError(f"punnett: '{genotype}' isn't a genotype like Aa or AaBb")
    pairs = [genotype[i:i + 2] for i in range(0, len(genotype), 2)]
    if any(p[0].upper() != p[1].upper() for p in pairs) or len({p[0].upper() for p in pairs}) != len(pairs):
        raise ValueError(f"punnett: '{genotype}' isn't a genotype like Aa or AaBb")
    return [_pair(p[0], p[1]) for p in pairs]


def _reduce(counts, labels):
    kept = [(c, l) for c, l in zip(counts, labels) if c]
    divisor = reduce(math.gcd, (c for c, _ in kept))
    return tuple(c // divisor for c, _ in kept), [l for _, l in kept]


def _x_linked(parent1, parent2):
    female = re.fullmatch(r"X([A-Za-z])X([A-Za-z])", parent1 or "")
    male = re.fullmatch(r"X([A-Za-z])Y", parent2 or "")
    if not female or not male or len({female[1].upper(), female[2].upper(), male[1].upper()}) != 1:
        raise ValueError("punnett: for X-linked crosses parent1 is female like XAXa and parent2 male like XAY")
    mother = sorted([female[1], female[2]], key=lambda allele: (allele.islower(), allele))
    rows, cols = [f"X{a}" for a in mother], [f"X{male[1]}", "Y"]
    grid, counts = [], [0, 0, 0, 0]
    for egg in rows:
        line = []
        for sperm in cols:
            if sperm == "Y":
                line.append(f"{egg}Y")
                counts[2 if egg[1].isupper() else 3] += 1
            else:
                first, second = sorted([egg[1], sperm[1]], key=lambda allele: (allele.islower(), allele))
                line.append(f"X{first}X{second}")
                counts[0 if first.isupper() else 1] += 1
        grid.append(line)
    ratio, labels = _reduce(counts, ["female dominant", "female recessive", "male dominant", "male recessive"])
    return Cross(rows, cols, grid, ratio, labels)


def cross(parent1, parent2, dominance="complete", x_linked=False):
    if x_linked:
        return _x_linked(parent1, parent2)
    genes1, genes2 = _genes(parent1), _genes(parent2)
    if [g[0].upper() for g in genes1] != [g[0].upper() for g in genes2]:
        raise ValueError("punnett: parents must carry the same genes")
    rows = ["".join(c) for c in itertools.product(*genes1)]
    cols = ["".join(c) for c in itertools.product(*genes2)]
    grid = [["".join(_pair(r[i], c[i]) for i in range(len(genes1))) for c in cols] for r in rows]
    cells = [cell for line in grid for cell in line]
    letters = [g[0].upper() for g in genes1]
    split = lambda cell: [cell[i:i + 2] for i in range(0, len(cell), 2)]
    if dominance == "complete":
        if len(letters) == 1:
            classes = ["dominant", "recessive"]
            key = lambda cell: "dominant" if cell[0].isupper() else "recessive"
        else:
            a, b = letters
            classes = [f"{a}_{b}_", f"{a}_{b.lower()}{b.lower()}", f"{a.lower()}{a.lower()}{b}_", f"{a.lower() * 2}{b.lower() * 2}"]
            def key(cell):
                first, second = split(cell)
                return ((f"{a}_" if first[0].isupper() else a.lower() * 2)
                        + (f"{b}_" if second[0].isupper() else b.lower() * 2))
    else:  # incomplete or codominant: every genotype shows
        per_gene = [[l + l, l + l.lower(), l.lower() * 2] for l in letters]
        classes = ["".join(c) for c in itertools.product(*per_gene)]
        key = lambda cell: cell
    counts = [sum(1 for cell in cells if key(cell) == label) for label in classes]
    ratio, labels = _reduce(counts, classes)
    return Cross(rows, cols, grid, ratio, labels)


def dominant_look(cell):
    """True when every gene in the cell carries a dominant allele (X-linked and autosomal)."""
    alleles = re.sub(r"[XY]", "", cell) if cell.startswith("X") else cell
    pairs = [alleles[i:i + 2] for i in range(0, len(alleles), 2)] if not cell.startswith("X") else [alleles]
    return all(any(ch.isupper() for ch in pair) for pair in pairs)
