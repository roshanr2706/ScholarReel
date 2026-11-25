"""Correct pronunciation of hard terms for Kokoro.

Kokoro's text-to-phoneme step (misaki) honours inline overrides written as
``[term](/phonemes/)``. This module finds terms worth checking, picks a
pronunciation, converts IPA into misaki's phoneme notation, and rewrites the
spoken sentence. On-screen text never changes.
"""
import re
from typing import Optional, TypedDict


class Pron(TypedDict):
    phonemes: Optional[str]
    spell: Optional[str]
    source: str


_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*|[0-9]+[A-Za-z][A-Za-z0-9]*")


def _is_risky(word: str) -> bool:
    letters = [c for c in word if c.isalpha()]
    if len(letters) >= 2 and all(c.isupper() for c in letters) and word.isalpha():
        return True  # acronyms: MESI, CPU
    if any(c.isdigit() for c in word) and letters:
        return True  # IPv4, x86
    return any(c.isupper() for c in word[1:]) and any(c.islower() for c in word)  # camelCase, IPv


def risky_terms(text: str) -> list[str]:
    """Whole words that look risky to a speech engine, unique, in order of appearance."""
    seen, out = set(), []
    for word in _WORD.findall(text):
        if _is_risky(word) and word not in seen:
            seen.add(word)
            out.append(word)
    return out


# Characters misaki emits for American English (seen in Kokoro-FastAPI /dev/phonemize output).
MISAKI_CHARS = set("bdfhjklmnpstvwzɡŋɹʃʒðθʤʧɾʔəiuɑɔɛɜɪʊʌæAIOWYᵊˈˌ ")

# Multi-character IPA first, so diphthongs and affricates map before their parts.
_IPA_TO_MISAKI = [
    ("eɪ", "A"), ("aɪ", "I"), ("oʊ", "O"), ("əʊ", "O"), ("aʊ", "W"), ("ɔɪ", "Y"),
    ("tʃ", "ʧ"), ("dʒ", "ʤ"), ("t͡ʃ", "ʧ"), ("d͡ʒ", "ʤ"),
    ("ɝ", "ɜɹ"), ("ɚ", "əɹ"), ("r", "ɹ"), ("g", "ɡ"), ("ɫ", "l"), ("ʍ", "w"),
    ("ɒ", "ɑ"), ("ɐ", "ə"), ("ɨ", "ɪ"), ("ᵻ", "ɪ"), ("e", "ɛ"), ("o", "O"), ("a", "æ"),
]


def ipa_to_misaki(ipa: str) -> Optional[str]:
    """Convert one IPA transcription to misaki phonemes, or None if it can't be represented."""
    text = ipa.split(",")[0]
    text = re.sub(r"\([^)]*\)", "", text)  # optional sounds, e.g. (h)
    text = re.sub(r"[/\[\].ːˑ̩̯͡‿]", "", text).strip()
    if not text:
        return None
    for src, dst in _IPA_TO_MISAKI:
        text = text.replace(src, dst)
    text = re.sub(r"\s+", " ", text)
    return text if set(text) <= MISAKI_CHARS else None


def rewrite(sentence: str, chosen: dict[str, Pron]) -> str:
    """Replace whole-word occurrences with phoneme overrides or spelled forms, longest first, in one pass."""
    table = {term.lower(): pron for term, pron in chosen.items() if pron.get("phonemes") or pron.get("spell")}
    if not table:
        return sentence
    terms = sorted(table, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w])(" + "|".join(re.escape(t) for t in terms) + r")(?![\w])", re.IGNORECASE)

    def replace(match: re.Match) -> str:
        original = match[1]
        pron = table[original.lower()]
        return pron["spell"] if pron.get("spell") else f"[{original}](/{pron['phonemes']}/)"

    return pattern.sub(replace, sentence)
