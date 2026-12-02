"""Whitelisted formulas the equation primitive can solve. One explicit solver per symbol; nothing is parsed or evaluated."""
import math

R_GAS = 0.08206  # L·atm/(mol·K)

FORMULAS = {
    "ohms_law": {
        "display": "V = I·R",
        "symbols": {"V": "V", "I": "A", "R": "Ω"},
        "solve": {"V": lambda s: s["I"] * s["R"], "I": lambda s: s["V"] / s["R"], "R": lambda s: s["V"] / s["I"]},
    },
    "newton_second": {
        "display": "F = m·a",
        "symbols": {"F": "N", "m": "kg", "a": "m/s^2"},
        "solve": {"F": lambda s: s["m"] * s["a"], "m": lambda s: s["F"] / s["a"], "a": lambda s: s["F"] / s["m"]},
    },
    "kinematics_v": {
        "display": "v = v₀ + a·t",
        "symbols": {"v": "m/s", "v0": "m/s", "a": "m/s^2", "t": "s"},
        "solve": {"v": lambda s: s["v0"] + s["a"] * s["t"], "v0": lambda s: s["v"] - s["a"] * s["t"],
                  "a": lambda s: (s["v"] - s["v0"]) / s["t"], "t": lambda s: _non_negative((s["v"] - s["v0"]) / s["a"])},
    },
    "kinetic_energy": {
        "display": "KE = ½·m·v²",
        "symbols": {"KE": "J", "m": "kg", "v": "m/s"},
        "solve": {"KE": lambda s: 0.5 * s["m"] * s["v"] ** 2, "m": lambda s: 2 * s["KE"] / s["v"] ** 2,
                  "v": lambda s: math.sqrt(2 * s["KE"] / s["m"])},
    },
    "ideal_gas": {
        "display": "P·V = n·R·T   (R = 0.08206 L·atm/(mol·K))",
        "symbols": {"P": "atm", "V": "L", "n": "mol", "T": "K"},
        "solve": {"P": lambda s: s["n"] * R_GAS * s["T"] / s["V"], "V": lambda s: s["n"] * R_GAS * s["T"] / s["P"],
                  "n": lambda s: s["P"] * s["V"] / (R_GAS * s["T"]), "T": lambda s: s["P"] * s["V"] / (s["n"] * R_GAS)},
    },
}


def _non_negative(value):
    if value < 0:
        raise ValueError("negative")
    return value


def _other(formula_id):
    return (f" ({formula_id} is only {FORMULAS[formula_id]['display']}; for any other calculation drop formula and "
            "given and write the working as expression and steps)")


def solve(formula_id, given):
    """given: [{symbol, value, unit}] for all but one symbol. Returns (symbol, value, unit) for the missing one."""
    if formula_id not in FORMULAS:
        raise ValueError(f"equation: unknown formula '{formula_id}'")
    formula = FORMULAS[formula_id]
    symbols = formula["symbols"]
    values = {}
    for item in given:
        symbol = item["symbol"]
        if symbol not in symbols:
            raise ValueError(f"equation: {formula_id} has no symbol {symbol}{_other(formula_id)}")
        if str(item["unit"]).replace("²", "^2").replace("³", "^3") != symbols[symbol]:
            raise ValueError(f"equation: {symbol} must be in {symbols[symbol]}, got {item['unit']}{_other(formula_id)}")
        values[symbol] = float(item["value"])
    missing = [symbol for symbol in symbols if symbol not in values]
    if len(missing) != 1 or len(values) != len(given):
        raise ValueError(f"equation: {formula_id} needs all but one of {', '.join(symbols)}{_other(formula_id)}")
    unknown = missing[0]
    try:
        value = formula["solve"][unknown](values)
    except ZeroDivisionError:
        raise ValueError(f"equation: {unknown} would divide by zero") from None
    except ValueError:
        raise ValueError(f"equation: no real {unknown} solves this") from None
    except ArithmeticError:
        raise ValueError(f"equation: {unknown} is too large to compute") from None
    if not math.isfinite(value):
        raise ValueError(f"equation: {unknown} is too large to compute")
    return unknown, value, symbols[unknown]
