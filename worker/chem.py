"""Chemical formula parsing and balance checks. Pure Python: no Manim."""
import json
import re
from collections import Counter
from typing import NamedTuple
from .engine import SHARED

ELEMENTS = json.loads((SHARED / "elements.json").read_text(encoding="utf-8"))
STATES = ("s", "l", "g", "aq")
ELECTRON = ("e-", "e^-")


class Species(NamedTuple):
    atoms: Counter
    charge: int
    state: str | None


def _caret_charge(text):
    """Charges as chemists type them, rewritten with ^ (a live script wrote 'H+'): 'H+' -> 'H^+', 'NH4+' -> 'NH4^+',
    'Ca2+' -> 'Ca^2+' (one element: the digit is its charge). 'SO42-' could be SO4^2- or SO42^-, so it must use ^."""
    if "^" in text or text in ELECTRON:
        return text
    match = re.fullmatch(r"(.*?)(\d*)([+-])(\([a-z]+\))?", text)
    if not match or not match[1] or not re.search(r"[A-Za-z)\]]$", match[1]):
        return text
    body, digits, sign, state = match[1], match[2], match[3], match[4] or ""
    if not digits:
        return f"{body}^{sign}{state}"
    if re.fullmatch(r"[A-Z][a-z]?", body):
        return f"{body}^{digits}{sign}{state}"
    if len(digits) == 1:
        return f"{body}{digits}^{sign}{state}"
    raise ValueError(f"Write the charge in '{text}' with ^, like 'SO4^2-' or 'Ca^2+'")


def _split_suffixes(text):
    """Strip the state and charge from the end of a formula: (body, charge, state)."""
    state = None
    match = re.search(r"\(([a-z]+)\)$", text)
    if match:
        if match[1] not in STATES:
            raise ValueError(f"Unknown state '({match[1]})' in '{text}'; use (s), (l), (g) or (aq)")
        state, text = match[1], text[:match.start()]
    charge = 0
    match = re.search(r"\^(\d*)([+-])$", text)
    if match:
        size = int(match[1] or 1)
        if size == 0:
            raise ValueError(f"Charge can't be 0 in '{text}'")
        charge, text = size if match[2] == "+" else -size, text[:match.start()]
    return text, charge, state


def _count(text, i):
    match = re.compile(r"\d+").match(text, i)
    if not match:
        return 1, i
    if int(match[0]) == 0:
        raise ValueError(f"A count can't be 0 in '{text}'")
    return int(match[0]), match.end()


def _groups(text, i, nested):
    atoms = Counter()
    while i < len(text) and text[i] != ")":
        if text[i] == "(":
            inner, i = _groups(text, i + 1, True)
            if i >= len(text) or text[i] != ")":
                raise ValueError(f"Unclosed bracket in '{text}'")
            n, i = _count(text, i + 1)
            for element, k in inner.items():
                atoms[element] += k * n
            continue
        match = re.compile(r"[A-Z][a-z]?").match(text, i)
        if not match:
            raise ValueError(f"Can't read '{text}' at '{text[i:]}'")
        if match[0] not in ELEMENTS:
            raise ValueError(f"Unknown element '{match[0]}' in '{text}'")
        n, i = _count(text, match.end())
        atoms[match[0]] += n
    if not atoms:
        raise ValueError(f"Empty group in '{text}'")
    if i < len(text) and not nested:
        raise ValueError(f"Unmatched ')' in '{text}'")
    return atoms, i


def parse_formula(text):
    """'Ca(OH)2(aq)' -> Species(atoms={'Ca':1,'O':2,'H':2}, charge=0, state='aq'). Raises ValueError."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("A formula can't be empty")
    text = text.strip()
    if text in ELECTRON:
        return Species(Counter(), -1, None)
    body, charge, state = _split_suffixes(_caret_charge(text))
    atoms = Counter()
    for part in re.split(r"[·*]", body):
        n, i = _count(part, 0)
        if not part:
            raise ValueError(f"Empty part in '{text}'")
        inner, _ = _groups(part, i, False)
        for element, k in inner.items():
            atoms[element] += k * n
    return Species(atoms, charge, state)


def check_balance(left, right):
    """left/right: [(coefficient, formula)]. Raises ValueError naming the first element or charge that differs."""
    def totals(side):
        atoms, charge = Counter(), 0
        for coef, formula in side:
            species = parse_formula(formula)
            for element, n in species.atoms.items():
                atoms[element] += coef * n
            charge += coef * species.charge
        return atoms, charge
    (la, lc), (ra, rc) = totals(left), totals(right)
    for element in sorted(set(la) | set(ra)):
        if la[element] != ra[element]:
            raise ValueError(f"{element} is {la[element]} on the left and {ra[element]} on the right")
    if lc != rc:
        raise ValueError(f"charge is {lc} on the left and {rc} on the right")


def formula_segments(text):
    """Split a formula into display pieces: [(text, 'base'|'sub'|'sup')]. Counts after an element or ')' are subscripts."""
    text = _caret_charge(text)
    body, state_text = text, ""
    match = re.search(r"\([a-z]+\)$", text)
    if match:
        body, state_text = text[:match.start()], match[0]
    charge = ""
    match = re.search(r"\^(\d*[+-])$", body)
    if match:
        body, charge = body[:match.start()], match[1]
    pieces = []
    for token in re.finditer(r"\d+|[^\d]", body):
        value = token[0]
        previous = body[token.start() - 1] if token.start() else ""
        kind = "sub" if value.isdigit() and (previous.isalpha() or previous == ")") else "base"
        pieces.append((value, kind))
    if charge:
        pieces.append((charge, "sup"))
    if state_text:
        pieces.append((state_text, "base"))
    merged = []
    for value, kind in pieces:
        if merged and merged[-1][1] == kind:
            merged[-1] = (merged[-1][0] + value, kind)
        else:
            merged.append((value, kind))
    return merged


def looks_like_formula(token):
    """True for tokens like H2O or C6H12O6 that narration should say in words."""
    if not re.fullmatch(r"(?:[A-Z][a-z]?\d*){2,}", token) or not re.search(r"\d", token):
        return False
    return all(symbol in ELEMENTS for symbol in re.findall(r"[A-Z][a-z]?", token))
