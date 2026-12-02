"""Where elements sit in the periodic table, and their electron configurations. Pure Python: no Manim."""
from .chem import ELEMENTS

BY_Z = {data["z"]: symbol for symbol, data in ELEMENTS.items()}
NOBLE = [2, 10, 18, 36, 54, 86]
L_NAMES = "spdf"
MAX_Z = 86

# Rows 1-7 are the main table; the lanthanides (La-Lu) and actinides (Ac-Lr) sit in rows 8 and 9, columns 3-17.
F_ROWS = {57: 8, 89: 9}

# Ground states that break the Madelung order, as the subshell counts that differ from it.
EXCEPTIONS = {
    "Cr": {(4, 0): 1, (3, 2): 5}, "Cu": {(4, 0): 1, (3, 2): 10},
    "Nb": {(5, 0): 1, (4, 2): 4}, "Mo": {(5, 0): 1, (4, 2): 5}, "Ru": {(5, 0): 1, (4, 2): 7},
    "Rh": {(5, 0): 1, (4, 2): 8}, "Pd": {(5, 0): 0, (4, 2): 10}, "Ag": {(5, 0): 1, (4, 2): 10},
    "Pt": {(6, 0): 1, (5, 2): 9}, "Au": {(6, 0): 1, (5, 2): 10},
    "La": {(4, 3): 0, (5, 2): 1}, "Ce": {(4, 3): 1, (5, 2): 1}, "Gd": {(4, 3): 7, (5, 2): 1},
}

# The direction each trend increases: (across a period, down a group).
TRENDS = {"atomic_radius": ("left", "down"), "electronegativity": ("right", "up"), "ionization_energy": ("right", "up")}


def element(symbol, primitive):
    if symbol not in ELEMENTS:
        raise ValueError(f"{primitive}: '{symbol}' isn't an element")
    return ELEMENTS[symbol]["z"]


def position(symbol):
    """(row, column, block). Rows and columns count from 1; f-block rows are 8 and 9."""
    z = ELEMENTS[symbol]["z"]
    period = next(i + 1 for i, end in enumerate(NOBLE + [118]) if z <= end)
    start = ([0] + NOBLE)[period - 1]
    index = z - start  # 1-based place within the period
    if period == 1:
        return 1, 1 if z == 1 else 18, "s"
    if period <= 3:
        column = index if index <= 2 else index + 10
        return period, column, "s" if column <= 2 else "p"
    if period <= 5:
        column = index
    else:
        if 3 <= index <= 17:  # La-Lu / Ac-Lr
            return F_ROWS[start + 3], index, "f"
        column = index if index <= 2 else index - 14
    block = "s" if column <= 2 else "d" if column <= 12 else "p"
    return period, column, block


def group_of(symbol):
    row, column, block = position(symbol)
    return None if block == "f" else column


def period_of(symbol):
    row, _, _ = position(symbol)
    return {8: 6, 9: 7}.get(row, row)


def madelung():
    order = [(n, l) for n in range(1, 8) for l in range(min(n, 4))]
    return sorted(order, key=lambda s: (s[0] + s[1], s[0]))


def capacity(l):
    return 2 * (2 * l + 1)


def _aufbau(electrons):
    counts = {}
    for n, l in madelung():
        if electrons <= 0:
            break
        counts[(n, l)] = min(capacity(l), electrons)
        electrons -= counts[(n, l)]
    return counts


def configuration(symbol, charge=0):
    """[(n, l, count)] sorted by n then l, for the neutral atom (with the known exceptions) less `charge` electrons.

    Cations lose electrons from the highest n first (4s before 3d), within an n from the highest l; anions gain
    them in Madelung order."""
    z = element(symbol, "orbital_diagram")
    if z > MAX_Z:
        raise ValueError(f"orbital_diagram: elements past Rn ({MAX_Z}) aren't drawn")
    if z - charge <= 0:
        raise ValueError(f"orbital_diagram: {symbol} with charge {charge} has no electrons left")
    counts = _aufbau(z)
    counts.update(EXCEPTIONS.get(symbol, {}))
    for _ in range(charge):
        n, l = max((s for s, c in counts.items() if c), key=lambda s: (s[0], s[1]))
        counts[(n, l)] -= 1
    for _ in range(-charge):
        n, l = next(s for s in madelung() if counts.get(s, 0) < capacity(s[1]))
        counts[(n, l)] = counts.get((n, l), 0) + 1
    return [(n, l, c) for (n, l), c in sorted(counts.items()) if c]


def core(config):
    """The noble gas whose configuration is the full inner part of config, and the subshells outside it. Ten or fewer
    electrons, or exactly a noble gas's count, keep every subshell."""
    electrons = sum(c for *_, c in config)
    for size in reversed(NOBLE):
        if size >= electrons or size < 10 and electrons <= 10:
            continue
        inner = {(n, l): c for n, l, c in (configuration(BY_Z[size]))}
        have = {(n, l): c for n, l, c in config}
        if all(have.get(s, 0) == c for s, c in inner.items()):
            return BY_Z[size], [(n, l, c) for n, l, c in config if (n, l) not in inner]
    return None, list(config)


def subshell(n, l):
    return f"{n}{L_NAMES[l]}"


def notation(config):
    """[(text, kind)] segments like [Ar] 3d5 4s1, with counts as superscripts."""
    gas, outer = core(config)
    segments = [(f"[{gas}]", "base")] if gas else []
    for n, l, c in outer:
        segments += [(f" {subshell(n, l)}" if segments else subshell(n, l), "base"), (str(c), "sup")]
    return segments


def boxes(l, count):
    """Orbital boxes filled by Hund's rule: 'ud', 'u' or '' per orbital."""
    orbitals = 2 * l + 1
    up = min(count, orbitals)
    down = count - up
    return ["ud" if i < down else "u" if i < up else "" for i in range(orbitals)]


def unpaired(config):
    return sum(box == "u" for _, l, c in config for box in boxes(l, c))


def check_periodic_table(params):
    for symbol in params.get("highlight", []):
        element(symbol, "periodic_table")
    if not any(key in params for key in ("highlight", "group", "period", "block", "trend")):
        raise ValueError("periodic_table: give highlight, group, period, block or trend")


def check_orbital_diagram(params):
    config = configuration(params["element"], params.get("charge", 0))
    return {"label": "unpaired electrons", "value": float(unpaired(config)), "unit": None, "inputs": []}
