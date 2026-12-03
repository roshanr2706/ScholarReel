"""Read the numbers, units and ratios a narration states. Pure Python: no Manim."""
import math
import re

UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
FRACTIONS = {"half": 2, "halves": 2, "third": 3, "thirds": 3, "quarter": 4, "quarters": 4}
DIGIT_WORDS = {word: value for word, value in UNITS.items() if value < 10}
DETERMINERS = {"the", "this", "that", "a", "each", "every", "any", "some", "which", "what", "one"}

# canonical unit -> (case-sensitive symbols, case-insensitive spoken forms)
UNIT_FORMS = {
    "m/s^2": (["m/s^2", "m/s²"], ["meters per second squared", "metres per second squared", "meter per second squared",
                                   "metre per second squared"]),
    "m/s": (["m/s"], ["meters per second", "metres per second", "meter per second", "metre per second"]),
    "N": (["N"], ["newtons", "newton"]),
    "kg": (["kg"], ["kilograms", "kilogram"]),
    "s": (["s"], ["seconds", "second"]),
    "V": (["V"], ["volts", "volt"]),
    "A": (["A"], ["amperes", "ampere", "amps", "amp"]),
    "Ω": (["Ω"], ["ohms", "ohm"]),
    "J": (["J"], ["joules", "joule"]),
    "atm": (["atm"], ["atmospheres", "atmosphere"]),
    "L": (["L"], ["liters", "liter", "litres", "litre"]),
    "mol": (["mol"], ["moles", "mole"]),
    "K": (["K"], ["kelvin"]),
    "%": (["%"], ["percent", "per cent"]),
    "m": (["m"], ["meters", "metres", "meter", "metre"]),
    "cm": (["cm"], ["centimeters", "centimetres", "centimeter", "centimetre"]),
    "nm": (["nm"], ["nanometers", "nanometres", "nanometer", "nanometre"]),
    "km": (["km"], ["kilometers", "kilometres", "kilometer", "kilometre"]),
    "g": (["g"], ["grams", "gram"]),
    "g/mol": (["g/mol"], ["grams per mole", "gram per mole", "grams per mol"]),
    "mL": (["mL", "ml"], ["milliliters", "millilitres", "milliliter", "millilitre"]),
    "M": (["M"], ["molar"]),
    "Hz": (["Hz"], ["hertz"]),
    "kJ": (["kJ"], ["kilojoules", "kilojoule"]),
    "kJ/mol": (["kJ/mol"], ["kilojoules per mole", "kilojoule per mole"]),
    "eV": (["eV"], ["electron volts", "electronvolts", "electron volt"]),
    "°C": (["°C"], ["degrees celsius", "degree celsius"]),
    "°": (["°"], ["degrees", "degree"]),
    "bp": (["bp"], ["base pairs", "base pair"]),
}
_FORMS = sorted([(form, unit, False) for unit, (symbols, _) in UNIT_FORMS.items() for form in symbols]
                + [(form, unit, True) for unit, (_, words) in UNIT_FORMS.items() for form in words],
                key=lambda item: -len(item[0]))
_NUMBER = re.compile(r"(?<![\w.^/])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w])")


def _number_text(value):
    if isinstance(value, int) or float(value).is_integer():
        return str(int(value))
    return str(round(value, 4))


def normalize_numbers(text):
    """'four point five ohms' -> '4.5 ohms'. Hyphenated words like 'half-life' are left alone."""
    tens = "|".join(TENS)
    text = re.sub(rf"\b({tens})-({'|'.join(w for w in UNITS if 0 < UNITS[w] < 10)})\b", r"\1 \2", text, flags=re.I)
    words = list(re.finditer(r"[A-Za-z]+", text))

    def word(k):
        return words[k][0].lower() if k < len(words) else None

    def joined(k):  # words k and k+1 are separated only by spaces
        return k + 1 < len(words) and text[words[k].end():words[k + 1].start()].strip(" ") == ""

    def fraction_at(k):  # a fraction word not used as part of a compound like 'half-life'
        return word(k) in FRACTIONS and text[words[k].end():words[k].end() + 1] != "-"

    def parse(i):
        k, sign = i, 1
        # "minus" is a sign only where no number comes right before it ("fifty minus twenty" stays a sum).
        if (word(k) == "negative" or word(k) == "minus" and not re.search(r"\d\s*$", text[:words[k].start()])
                and (k == 0 or word(k - 1) not in {**UNITS, **TENS, **SCALES})) and joined(k):
            sign, k = -1, k + 1
        if word(k) == "a" and joined(k) and fraction_at(k + 1):
            return sign / FRACTIONS[word(k + 1)], k + 2
        if word(k) == "half" and joined(k) and word(k + 1) in ("a", "an") and fraction_at(k):
            return sign * 0.5, k + 2
        if (word(k) == "point" and joined(k) and word(k + 1) in DIGIT_WORDS
                and (k == 0 or word(k - 1) not in DETERMINERS)):
            digits, k = "", k + 1
            while word(k) in DIGIT_WORDS:
                digits += str(DIGIT_WORDS[word(k)])
                if not joined(k):
                    k += 1
                    break
                k += 1
            return sign * float(f"0.{digits}"), k
        total = current = 0
        used = False
        while word(k) is not None:
            w = word(k)
            if w in UNITS:
                current += UNITS[w]
            elif w in TENS:
                current += TENS[w]
            elif w in SCALES and used:
                if SCALES[w] == 100:
                    current *= 100
                else:
                    total, current = total + current * SCALES[w], 0
            elif w == "and" and used and joined(k) and word(k + 1) in {**UNITS, **TENS}:
                pass
            else:
                break
            used = True
            if not joined(k):
                k += 1
                break
            k += 1
        if not used:
            return None
        value = total + current
        if word(k) == "point" and k > i and joined(k - 1) and word(k + 1) in DIGIT_WORDS:
            digits, k = "", k + 1
            while word(k) in DIGIT_WORDS:
                digits += str(DIGIT_WORDS[word(k)])
                if not joined(k):
                    k += 1
                    break
                k += 1
            return sign * float(f"{value}.{digits}"), k
        # "one hundred four and a half degrees" is 104.5, not 104 and 0.5
        if (word(k) == "and" and k > i and joined(k - 1) and joined(k) and word(k + 1) == "a" and joined(k + 1)
                and fraction_at(k + 2)):
            return sign * (value + 1 / FRACTIONS[word(k + 2)]), k + 3
        if fraction_at(k) and k > i and joined(k - 1):
            return sign * value / FRACTIONS[word(k)], k + 1
        return sign * value, k

    out, last, i = [], 0, 0
    while i < len(words):
        parsed = parse(i)
        if parsed is None:
            i += 1
            continue
        value, j = parsed
        out.append(text[last:words[i].start()])
        out.append(_number_text(value))
        last, i = words[j - 1].end(), j
    out.append(text[last:])
    return "".join(out)


def canonical_unit(word):
    for form, unit, spoken in _FORMS:
        if (word.lower() == form) if spoken else (word == form):
            return unit
    return None


def _unit_at(text, i):
    rest = text[i:]
    lead = 1 if rest[:1] == "-" and rest[1:2].isalpha() else len(rest) - len(rest.lstrip(" "))
    rest = rest[lead:]
    for form, unit, spoken in _FORMS:
        candidate = rest[:len(form)]
        if (candidate.lower() == form if spoken else candidate == form) and not re.match(r"[A-Za-z0-9]", rest[len(form):len(form) + 1]):
            return unit, i + lead + len(form)
    return None, i


def quantities(text):
    """Every number in the narration with the canonical unit right after it, or None."""
    text = normalize_numbers(text)
    found, i = [], 0
    while True:
        match = _NUMBER.search(text, i)
        if not match:
            return found
        unit, end = _unit_at(text, match.end())
        found.append((float(match[0].replace(",", "")), unit))
        i = end


def ratios(text):
    """Integer ratios written '9:3:3:1' or 'three to one'."""
    text = normalize_numbers(text)
    sep = r"(?:\s+(?!to\b)[A-Za-z]+){0,2}\s*(?::|\bto\b)\s*"  # up to two words: "three purple to one white"
    pattern = re.compile(rf"(?<![\w.])\d+(?:{sep}\d+)+(?!\w|\.\d|:\d)")
    return [tuple(int(n) for n in re.findall(r"\d+", m[0])) for m in pattern.finditer(text)]


def _significant_figures(value):
    digits = f"{abs(value):.12g}".split("e")[0]
    if "." in digits:
        return len(digits.replace(".", "").lstrip("0")) or 1
    return len(digits.rstrip("0")) or 1


def matches(said, computed):
    """Within 2% (or 0.005), or the computed value rounded to the significant figures the narration states."""
    if abs(said - computed) <= max(0.02 * abs(computed), 0.005):
        return True
    if said == 0 or computed == 0:
        return False
    figures = _significant_figures(said)
    rounded = round(computed, figures - 1 - int(math.floor(math.log10(abs(computed)))))
    return math.isclose(rounded, said, rel_tol=1e-9)


def fmt(value):
    """Three significant figures with trailing zeros removed: 4.0 -> '4', 6.3246 -> '6.32'."""
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    digits = 3 - int(math.floor(math.log10(abs(value)))) - 1
    rounded = round(value, digits)
    if digits <= 0:
        return str(int(rounded))
    return f"{rounded:.{digits}f}".rstrip("0").rstrip(".")
