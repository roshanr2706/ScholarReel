"""Lewis structures and VSEPR shapes the primitives draw. Pure Python: no Manim."""
from .atoms import ELEMENTS, group_of, period_of


def valence_electrons(symbol):
    """Valence electrons of a main-group element (groups 1, 2 and 13-18); He has 2."""
    if symbol not in ELEMENTS:
        raise ValueError(f"{symbol} isn't an element")
    group = group_of(symbol)
    if symbol == "He":
        return 2
    if group in (1, 2):
        return group
    if group is not None and group >= 13:
        return group - 10
    raise ValueError(f"{symbol} isn't a main-group element")


def hill_formula(symbols):
    counts = {}
    for symbol in symbols:
        counts[symbol] = counts.get(symbol, 0) + 1
    first = [s for s in ("C", "H") if s in counts] if "C" in counts else []
    order = first + sorted(s for s in counts if s not in first)
    return "".join(s + (str(counts[s]) if counts[s] > 1 else "") for s in order)


def check_lewis(params):
    """{"total": valence electrons, "formal": [formal charge per atom]}. Raises ValueError on a drawing that can't be."""
    atoms, bonds, charge = params["atoms"], params["bonds"], params.get("charge", 0)
    symbols = [a["element"] for a in atoms]
    for symbol in symbols:
        try:
            valence_electrons(symbol)
        except ValueError as error:
            raise ValueError(f"lewis_structure: {error}") from None
    seen, bond_sum = set(), [0] * len(atoms)
    for index, bond in enumerate(bonds):
        a, b = bond["a"], bond["b"]
        for end in (a, b):
            if end >= len(atoms):
                raise ValueError(f"lewis_structure: bond {index} names atom {end}, but there are {len(atoms)} atoms")
        if a == b:
            raise ValueError(f"lewis_structure: bond {index} joins atom {a} to itself")
        key = (min(a, b), max(a, b))
        if key in seen:
            raise ValueError(f"lewis_structure: atoms {key[0]} and {key[1]} are bonded twice")
        seen.add(key)
        bond_sum[a] += bond["order"]
        bond_sum[b] += bond["order"]
    for index, total in enumerate(bond_sum):
        if total == 0:
            raise ValueError(f"lewis_structure: atom {index} isn't bonded to anything")
    for index, (atom, total) in enumerate(zip(atoms, bond_sum)):
        symbol, lone = atom["element"], atom.get("lonePairs", 0)
        if symbol == "H" and (total > 1 or lone > 0):
            raise ValueError("lewis_structure: H can make only one bond and has no lone pairs")
    expected = sum(valence_electrons(s) for s in symbols) - charge
    drawn = 2 * sum(b["order"] for b in bonds) + 2 * sum(a.get("lonePairs", 0) for a in atoms)
    if drawn != expected:
        raise ValueError(f"lewis_structure: {drawn} electrons drawn, but {hill_formula(symbols)} with charge "
                         f"{charge:+d} has {expected}".replace("charge +0", "charge 0"))
    for atom, total in zip(atoms, bond_sum):
        symbol = atom["element"]
        around = 2 * total + 2 * atom.get("lonePairs", 0)
        if symbol != "H" and period_of(symbol) == 2 and around > 8:
            raise ValueError(f"lewis_structure: {symbol} has {around} electrons around it; period-2 atoms hold at most 8")
    formal = [valence_electrons(a["element"]) - 2 * a.get("lonePairs", 0) - total for a, total in zip(atoms, bond_sum)]
    return {"total": expected, "formal": formal}


# VSEPR ---------------------------------------------------------------------------------------------------------

GEOMETRY = {2: "linear", 3: "trigonal planar", 4: "tetrahedral", 5: "trigonal bipyramidal", 6: "octahedral"}

# (bonding, lone) -> (shape, angle or None, bonding slots, lone slots). A slot is (screen direction in degrees,
# depth: "plane", "wedge" toward the viewer or "hash" away). The first two bonding slots are the pair the angle
# arc spans. Lone pairs sit in the top slot for 3 or 4 domains, equatorial for 5 and trans for 6.
SHAPES = {
    (2, 0): ("linear", 180, [(0, "plane"), (180, "plane")], []),
    (3, 0): ("trigonal planar", 120, [(90, "plane"), (210, "plane"), (330, "plane")], []),
    (2, 1): ("bent", None, [(210, "plane"), (330, "plane")], [90]),
    (4, 0): ("tetrahedral", 109.5, [(90, "plane"), (200, "plane"), (300, "wedge"), (345, "hash")], []),
    (3, 1): ("trigonal pyramidal", 107, [(200, "plane"), (300, "wedge"), (345, "hash")], [90]),
    (2, 2): ("bent", 104.5, [(218, "plane"), (322, "plane")], [50, 130]),
    (5, 0): ("trigonal bipyramidal", None, [(90, "plane"), (270, "plane"), (180, "plane"), (325, "wedge"),
                                            (35, "hash")], []),
    (4, 1): ("seesaw", None, [(90, "plane"), (270, "plane"), (325, "wedge"), (35, "hash")], [180]),
    (3, 2): ("T-shaped", 90, [(90, "plane"), (180, "plane"), (270, "plane")], [325, 35]),
    (2, 3): ("linear", 180, [(90, "plane"), (270, "plane")], [180, 325, 35]),
    (6, 0): ("octahedral", 90, [(90, "plane"), (180, "plane"), (270, "plane"), (0, "plane"), (225, "wedge"),
                                (45, "hash")], []),
    (5, 1): ("square pyramidal", None, [(90, "plane"), (180, "plane"), (0, "plane"), (225, "wedge"),
                                        (45, "hash")], [270]),
    (4, 2): ("square planar", 90, [(90, "plane"), (180, "plane"), (270, "plane"), (0, "plane")], [45, 225]),
    (3, 3): ("T-shaped", 90, [(90, "plane"), (180, "plane"), (270, "plane")], [0, 225, 45]),
}


def vsepr(bonding, lone):
    if (bonding, lone) not in SHAPES:
        raise ValueError(f"vsepr_shape: {bonding} bonding domains and {lone} lone pairs make "
                         f"{bonding + lone} domains; use 2 to 6")
    shape, angle, positions, lone_slots = SHAPES[(bonding, lone)]
    return {"geometry": GEOMETRY[bonding + lone], "shape": shape, "angle": angle, "positions": positions,
            "lone_slots": lone_slots}


def check_vsepr(params):
    result = vsepr(params["bonding"], params["lonePairs"])
    for symbol in (params["central"], params.get("ligand", "H")):
        if symbol not in ELEMENTS:
            raise ValueError(f"vsepr_shape: {symbol} isn't an element")
    if result["angle"] is None:
        return None
    return {"label": "bond angle", "value": result["angle"], "unit": "°",
            "inputs": [params["bonding"], params["lonePairs"], params["bonding"] + params["lonePairs"]]}
