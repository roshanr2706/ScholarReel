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


# Pedigrees ---------------------------------------------------------------------------------------------------------

ROMAN = ["I", "II", "III", "IV"]
RULES_OUT = "which rules out"


def check_pedigree(params):
    people = params["people"]
    by_id = {}
    for person in people:
        if person["id"] in by_id:
            raise ValueError(f"pedigree: duplicate id '{person['id']}'")
        by_id[person["id"]] = person
    for person in people:
        if person.get("carrier") and person["affected"]:
            raise ValueError(f"pedigree: '{person['id']}' is marked both affected and carrier")
        parents = person.get("parents")
        if not parents:
            continue
        for parent in parents:
            if parent not in by_id:
                raise ValueError(f"pedigree: '{person['id']}' names unknown parent '{parent}'")
            if parent == person["id"]:
                raise ValueError(f"pedigree: '{person['id']}' can't be their own parent")
        if sorted(by_id[p]["sex"] for p in parents) != ["female", "male"]:
            raise ValueError(f"pedigree: the parents of '{person['id']}' must be one male and one female")
        for parent in parents:
            if by_id[parent]["generation"] != person["generation"] - 1:
                raise ValueError(f"pedigree: '{person['id']}' is in generation {person['generation']}, so its parents "
                                 f"must be in generation {person['generation'] - 1}")
    mode = params.get("mode")
    if mode:
        _check_mode(people, by_id, mode)


def _check_mode(people, by_id, mode):
    name = mode.replace("_", " ")
    for person in people:
        if mode.startswith("x_linked") and person["sex"] == "male" and person.get("carrier"):
            raise ValueError(f"pedigree: '{person['id']}' is a male carrier, {RULES_OUT} {name} (males have one X)")
        if not person.get("parents"):
            continue
        mother, father = sorted((by_id[p] for p in person["parents"]), key=lambda p: p["sex"])
        sick = person["affected"]
        if mode in ("autosomal_dominant", "x_linked_dominant") and sick and not (mother["affected"] or father["affected"]):
            raise ValueError(f"pedigree: '{person['id']}' is affected but neither parent is, {RULES_OUT} {name}")
        if mode == "autosomal_recessive" and not sick and mother["affected"] and father["affected"]:
            raise ValueError(f"pedigree: '{person['id']}' is unaffected but both parents are affected, {RULES_OUT} {name}")
        if mode == "x_linked_recessive":
            if sick and person["sex"] == "female" and not father["affected"]:
                raise ValueError(f"pedigree: '{person['id']}' is an affected daughter of an unaffected father, "
                                 f"{RULES_OUT} {name}")
            if not sick and person["sex"] == "male" and mother["affected"]:
                raise ValueError(f"pedigree: '{person['id']}' is an unaffected son of an affected mother, "
                                 f"{RULES_OUT} {name}")
        if mode == "x_linked_dominant" and not sick and person["sex"] == "female" and father["affected"]:
            raise ValueError(f"pedigree: '{person['id']}' is an unaffected daughter of an affected father, "
                             f"{RULES_OUT} {name}")


def pedigree_layout(people, width=7.0, row=1.6):
    """{id: (x, y)}, the couples and the sibships. One row per generation, top down. Children are ordered by their
    parents' midpoint and partners who married in sit right after their partner."""
    by_id = {p["id"]: p for p in people}
    partner = {}
    for person in people:
        if person.get("parents"):
            a, b = person["parents"]
            partner.setdefault(a, b)
            partner.setdefault(b, a)
    gens = sorted({p["generation"] for p in people})
    spots = {}
    for g in gens:
        members = [p["id"] for p in people if p["generation"] == g]
        with_parents = [i for i in members if by_id[i].get("parents") and all(q in spots for q in by_id[i]["parents"])]
        with_parents.sort(key=lambda i: sum(spots[q][0] for q in by_id[i]["parents"]) / 2)
        order = []
        for i in with_parents + [i for i in members if i not in with_parents]:
            if i in order:
                continue
            order.append(i)
            mate = partner.get(i)
            if mate in members and mate not in order and mate not in with_parents:
                order.append(mate)
        step = min(1.3, width / max(1, len(order) - 1))
        for k, i in enumerate(order):
            spots[i] = ((k - (len(order) - 1) / 2) * step, -(g - gens[0]) * row)
    couples = sorted({tuple(sorted(p["parents"])) for p in people if p.get("parents")})
    sibships = [(pair, [p["id"] for p in people if p.get("parents") and tuple(sorted(p["parents"])) == pair])
                for pair in couples]
    return spots, couples, sibships


# Hardy-Weinberg ----------------------------------------------------------------------------------------------------

HW_LABELS = {"p": "p", "q": "q", "p2": "p²", "2pq": "2pq", "q2": "q²"}


def hardy_weinberg(given, value):
    q = {"q": value, "q2": value ** 0.5, "p": 1 - value}[given]
    p = 1 - q
    return {"p": p, "q": q, "p2": p * p, "2pq": 2 * p * q, "q2": q * q}


def check_hardy_weinberg(params):
    values = hardy_weinberg(params["given"], params["value"])
    find = params.get("find", "2pq")
    return {"label": HW_LABELS[find], "value": values[find], "unit": None,
            "inputs": [v for k, v in values.items() if k != find] + [params["value"]]}
