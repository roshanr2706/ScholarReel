"""Written notation as words Kokoro reads correctly. Captions keep the written text; only what is spoken changes.

Every rule here comes from a case Kokoro's phonemizer (misaki) got wrong: "m/s" was "em ess", "8/5" was "eight five",
"x^2" was "x two", "n-1" was "n one", "PP" and "Pp" were both "pee pee", and a capital A opening a clause ("9, A thru
E") was the article "uh". Pure Python, no Manim.
"""
import re

_NUM = r"(?<![\w.])(-?\d+(?:\.\d+)?)"

# symbol -> (singular, plural); longest symbols are tried first, so "m/s^2" wins over "m/s" and "m".
UNITS = {
    "m/s^2": ("meter per second squared", "meters per second squared"),
    "m/s": ("meter per second", "meters per second"), "km/h": ("kilometer per hour", "kilometers per hour"),
    "kJ/mol": ("kilojoule per mole", "kilojoules per mole"), "J/mol": ("joule per mole", "joules per mole"),
    "mol/L": ("mole per liter", "moles per liter"), "g/mol": ("gram per mole", "grams per mole"),
    "m^2": ("square meter", "square meters"), "cm^2": ("square centimeter", "square centimeters"),
    "m^3": ("cubic meter", "cubic meters"), "cm^3": ("cubic centimeter", "cubic centimeters"),
    "kg": ("kilogram", "kilograms"), "mg": ("milligram", "milligrams"), "g": ("gram", "grams"),
    "km": ("kilometer", "kilometers"), "cm": ("centimeter", "centimeters"), "mm": ("millimeter", "millimeters"),
    "nm": ("nanometer", "nanometers"), "m": ("meter", "meters"),
    "ms": ("millisecond", "milliseconds"), "ns": ("nanosecond", "nanoseconds"), "s": ("second", "seconds"),
    "mL": ("milliliter", "milliliters"), "L": ("liter", "liters"), "mol": ("mole", "moles"),
    "kJ": ("kilojoule", "kilojoules"), "J": ("joule", "joules"), "N": ("newton", "newtons"),
    "kPa": ("kilopascal", "kilopascals"), "Pa": ("pascal", "pascals"), "atm": ("atmosphere", "atmospheres"),
    "K": ("kelvin", "kelvin"), "V": ("volt", "volts"), "mA": ("milliamp", "milliamps"), "A": ("amp", "amps"),
    "Ω": ("ohm", "ohms"), "W": ("watt", "watts"), "kW": ("kilowatt", "kilowatts"), "Hz": ("hertz", "hertz"),
    "kHz": ("kilohertz", "kilohertz"), "MHz": ("megahertz", "megahertz"), "GHz": ("gigahertz", "gigahertz"),
    "KB": ("kilobyte", "kilobytes"), "MB": ("megabyte", "megabytes"), "GB": ("gigabyte", "gigabytes"),
}
_UNIT = re.compile(_NUM + r"\s?(" + "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
                   + r")(?![\w/^])")
GREEK = {"Δ": "delta", "δ": "delta", "λ": "lambda", "μ": "mu", "π": "pi", "θ": "theta", "σ": "sigma", "ω": "omega"}
SYMBOLS = {"≥": "greater than or equal to", "≤": "less than or equal to", "≠": "not equal to", "⇌": "reversibly gives",
           "→": "gives", "×": "times", "=": "equals", "+": "plus"}
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
SUPERSCRIPTS = {"²": "^2", "³": "^3"}
LETTER_A = "[A](/ˈA/)"
# Fixed sounds for every capital letter said on its own. Kokoro guessed at them: "R A X" lost its A to "uh" and a run
# like "F F F F F" came out as three F's. I is left out: the pronoun and the letter sound the same.
LETTER_PHONEMES = {
    "A": "ˈA", "B": "bˈi", "C": "sˈi", "D": "dˈi", "E": "ˈi", "F": "ˈɛf", "G": "ʤˈi", "H": "ˈAʧ", "J": "ʤˈA",
    "K": "kˈA", "L": "ˈɛl", "M": "ˈɛm", "N": "ˈɛn", "O": "ˈO", "P": "pˈi", "Q": "kjˈu", "R": "ˈɑɹ", "S": "ˈɛs",
    "T": "tˈi", "U": "jˈu", "V": "vˈi", "W": "dˈʌbəlju", "X": "ˈɛks", "Y": "wˈI", "Z": "zˈi"}
# Words after which a capital A is a name ("A and B", "A thru E", "A gives B"), never the article.
_AFTER_LETTER = {"and", "or", "to", "thru", "through", "is", "was", "has", "are", "versus", "vs", "wins", "loses",
                 "gives", "becomes", "plus", "minus", "times", "over", "equals", "then"}
# A lower-case a is the maths variable only before these ("a is two to the fifth"); "a plus sign" stays the article.
_AFTER_VARIABLE = {"and", "or", "is", "was", "equals", "squared", "cubed", "becomes", "versus", "vs"}
_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
# A four-digit number is a year only in a year's company: "in 1988," or "from 1965 to 1975".
_YEAR_END = (r"(?=\s*(?:[.,;:!?)]|$|\s+(?:the|when|it|he|she|they|we|a|an)\b"
             r"|\s+(?:and|to|through|thru)\b(?!\s+\d)))")  # "from 1200 to 1300 joules" is no year
_YEAR = re.compile(r"\b(in|since|until|till|from|before|after|around|circa|year)\s+(1[1-9]\d\d)" + _YEAR_END, re.I)
_YEARS = re.compile(r"\b(from|between)\s+(1[1-9]\d\d)\s+(to|and|through|thru)\s+(1[1-9]\d\d)" + _YEAR_END, re.I)
_GENETICS = re.compile(r"\b(?:alleles?|dominant|recessive|genotypes?|gametes?|heterozygous|homozygous)\b", re.I)


def _ordinal(n):
    n = int(n)
    suffix = "th" if 10 <= abs(n) % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(abs(n) % 10, "th")
    return f"{'negative ' if n < 0 else ''}{abs(n)}{suffix}"


def _power(base, exponent):
    if exponent == "2":
        return f"{base} squared"
    if exponent == "3":
        return f"{base} cubed"
    # No backslash inside the f-string braces: production runs Python 3.11, which rejects it.
    power = _ordinal(exponent) if re.fullmatch(r"-?\d+", exponent) else exponent
    return f"{base} to the {power}"


def _units(text):
    def say(match):
        singular, plural = UNITS[match[2]]
        return f"{match[1]} {singular if match[1] == '1' else plural}"
    return _UNIT.sub(say, text)


def _maths(text):
    text = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)e(-?\d+)\b", r"\1 × 10^\2", text)  # 6.02e23
    text = re.sub(r"\bO\(([^()]*)\)", r"big O of \1", text)
    text = re.sub(r"(\w)\^\(?(-?\w+)\)?", lambda m: _power(m[1], m[2]), text)
    text = re.sub(r"(?<![\w./])(\d+)/(\d+)(?![\w/.])", r"\1 over \2", text)
    text = re.sub(r"(?<![\w.:])\d+(?::\d+)+(?![\w:])", lambda m: m[0].replace(":", " to "), text)
    text = re.sub(r"\b([a-z])\+\+", r"\1 plus plus", text)
    text = re.sub(r"\b([a-z])([-+])(\d+)\b", lambda m: f"{m[1]} {'minus' if m[2] == '-' else 'plus'} {m[3]}", text)
    text = re.sub("(" + "|".join(GREEK) + r")(?=[A-Za-z])", lambda m: GREEK[m[1]] + " ", text)
    for symbol, words in SYMBOLS.items():
        text = re.sub(rf"\s*{re.escape(symbol)}\s+" if symbol in "=+" else rf"\s*{re.escape(symbol)}\s*",
                      f" {words} ", text)
    return text


def _say_letter(letter):
    size = "big" if letter.isupper() else "little"
    return f"{size} {LETTER_A if letter.lower() == 'a' else letter}"


def _is_genotype(token):
    pairs = [token[i:i + 2] for i in range(0, len(token), 2)]
    return token not in ("II", "pH") and all(p[0].lower() == p[1].lower() for p in pairs)


def _two_digits(n):
    return _ONES[n] if n < 20 else _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def _year(n):
    """1988 -> "nineteen eighty-eight"; Kokoro said "nineteen hundred eighty-eight"."""
    high, low = divmod(n, 100)
    tail = "hundred" if low == 0 else f"oh {_ONES[low]}" if low < 10 else _two_digits(low)
    return f"{_two_digits(high)} {tail}"


def years(text):
    text = _YEARS.sub(lambda m: f"{m[1]} {_year(int(m[2]))} {m[3]} {_year(int(m[4]))}", text)
    return _YEAR.sub(lambda m: f"{m[1]} {_year(int(m[2]))}", text)


def _is_article(text, start, end):
    """A capital or lower-case a that opens a clause and comes before an ordinary word or number is the article."""
    opens = start == 0 or re.search(r"[.!?:;,\"(]\s*$", text[:start])
    after = re.match(r"\s+(\w+)", text[end:])
    if text[start] == "a":
        return bool(after) and after[1].lower() not in _AFTER_LETTER
    return bool(opens and after and after[1].lower() not in _AFTER_LETTER)


def _genotypes(text):
    """Genotypes say each allele's case: PP, Pp and pp all sounded like "pee pee"."""
    found = [m[0] for m in re.finditer(r"\b(?:[A-Za-z]{2}){1,2}\b", text) if _is_genotype(m[0])]
    letters = {c.lower() for token in found for c in token}
    if _GENETICS.search(text):
        lone = set(re.findall(r"\b[A-Za-z]\b", text))
        letters |= {c.lower() for c in lone if c.swapcase() in lone}
    letters.discard("i")
    if not letters:
        return text

    def say(match):
        token = match[0]
        if len(token) > 1:
            return " ".join(map(_say_letter, token)) if _is_genotype(token) else token
        if token.lower() not in letters or (token in "aA" and _is_article(text, match.start(), match.end())):
            return token
        if re.search(r"\b(?:capital|upper-?case|lower-?case|big|little|small)\s+$", text[:match.start()], re.I):
            return token  # the narration already says its case
        return _say_letter(token)
    return re.sub(r"\b(?:[A-Za-z]{2}){1,2}\b|(?<![\w\[/])[A-Za-z](?![\w\]'/(-])", say, text)


def letter_a(text):
    """Kokoro reads a capital A that opens a clause as the article ("9, A thru E" -> "9, uh thru E"). Mark every
    capital A that isn't an article with the letter's phonemes. A lower-case a is marked only where it is plainly the
    maths variable ("a is two to the fifth" was "uh is")."""
    def say(match):
        if match[0] == "a":
            after = text[match.end():]
            word = re.match(r"\s+(\w+)", after)
            variable = (word[1].lower() in _AFTER_VARIABLE) if word else re.match(r"\s*(?:[.,;:!?]|$)", after)
            return "[a](/ˈA/)" if variable else "a"
        return "A" if _is_article(text, match.start(), match.end()) else LETTER_A
    return re.sub(r"(?<![\w\[/-])[Aa](?![\w\]'’/-])", say, text)


def letters(text):
    """Every capital letter said on its own gets fixed phonemes ("R A X", "F F F F F"); A follows letter_a's rules."""
    text = letter_a(text)
    return re.sub(r"(?<![\w\[/-])([B-HJ-Z])(?![\w\]'’/-])", lambda m: f"[{m[1]}](/{LETTER_PHONEMES[m[1]]}/)", text)


def hex_digits(text):
    """After "hex", each digit on its own, in fours from the right: Kokoro read "hex 00 40 3A 7C" as "hex forty three
    A seven C" and "hex 00403" as "four hundred three". Groups after the first need a digit, so a following "a" or
    "be" stays a word."""
    def say(match):
        digits = re.sub(r"[\s,]", "", match[1])
        groups = [digits[max(0, end - 4):end] for end in range(len(digits), 0, -4)][::-1]
        return "hex " + ", ".join(" ".join(LETTER_A if c in "aA" else c.upper() for c in group) for group in groups)
    return re.sub(r"\bhex((?:\s+[0-9A-Fa-f]+\b)(?:,?\s+(?=[0-9A-F]*\d)[0-9A-F]+\b)*)", say, text)


def speakable(text):
    text = hex_digits(re.sub(r"0x([0-9a-fA-F]+)", r"hex \1", text))  # before units read 3A as amps
    text = years(text)
    text = text.translate(SUBSCRIPTS)
    text = re.sub(r"(?<=[A-Za-z])_(?=[A-Za-z0-9])", " ", text)  # F_net, mu_k, v_0
    for mark, caret in SUPERSCRIPTS.items():
        text = text.replace(mark, caret)
    text = _units(text)
    text = _maths(text)
    text = _genotypes(text)
    return letter_a(re.sub(r"  +", " ", text))
