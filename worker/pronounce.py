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
MISAKI_CHARS = set("bdfhjklmnpstvwzɡŋɹʃʒðθʤʧɾʔəiuɑɔɛɜɪʊʌæAIOWYᵊᵻˈˌ ")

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


# ---------------------------------------------------------------------------
# Layered lookup: shared list -> saved lookups -> Wiktionary -> DeepSeek -> default

import json
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

_SHARED = json.loads((Path(__file__).resolve().parent.parent / "shared" / "say-table.json").read_text(encoding="utf-8"))
WIKTIONARY_INTERVAL_SEC = 1.0
WIKTIONARY_TIMEOUT_SEC = 5
MISS_TTL_MS = 7 * 86400 * 1000
_USER_AGENT = "ScholarReel/0.1 (pronunciation lookup)"
_gate_lock = threading.Lock()
_last_request = 0.0

_DDL = """CREATE TABLE IF NOT EXISTS pronunciations (
  term TEXT PRIMARY KEY,
  phonemes TEXT,
  spell TEXT,
  source TEXT NOT NULL CHECK (source IN ('wiktionary','deepseek','miss')),
  updated_at INTEGER NOT NULL
)"""


_FIX_DDL = """CREATE TABLE IF NOT EXISTS pronunciation_fixes (
  term TEXT PRIMARY KEY,
  say TEXT NOT NULL,
  created_by TEXT NOT NULL,
  updated_at INTEGER NOT NULL
)"""


def ensure_table(conn) -> None:
    conn.execute(_DDL)
    conn.execute(_FIX_DDL)


def _http_get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=WIKTIONARY_TIMEOUT_SEC) as response:
        return response.read().decode("utf-8")


def _throttle() -> None:
    global _last_request
    with _gate_lock:
        wait = _last_request + WIKTIONARY_INTERVAL_SEC - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def wiktionary_ipa(term: str, fetch=_http_get) -> Optional[str]:
    """English IPA for a term from Wiktionary, preferring US/General American. None on any failure."""
    url = "https://en.wiktionary.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "page": term, "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1})
    try:
        _throttle()
        wikitext = json.loads(fetch(url)).get("parse", {}).get("wikitext", "")
    except Exception:
        return None
    section = re.search(r"^==English==\n(.*?)(?=^==[^=]|\Z)", wikitext, re.S | re.M)
    if not section:
        return None
    found = []
    for line in section[1].splitlines():
        for args in re.findall(r"\{\{IPA\|en\|([^}]*)\}\}", line):
            value = next((a for a in args.split("|") if a.startswith(("/", "["))), None)
            if value:
                us = bool(re.search(r"\b(US|GA|GenAm)\b", line))
                found.append((not us, value))
    return min(found, key=lambda f: f[0])[1] if found else None


def _from_entry(entry: dict, source: str) -> Optional[Pron]:
    if entry.get("spell"):
        return {"phonemes": None, "spell": entry["spell"], "source": source}
    phonemes = ipa_to_misaki(entry.get("ipa", "")) if entry.get("ipa") else entry.get("phonemes")
    return {"phonemes": phonemes, "spell": None, "source": source} if phonemes else None


def _dictionary_worthy(term: str) -> bool:
    """Acronyms and words with digits aren't dictionary words; skip the network for them."""
    return any(c.islower() for c in term) and not any(c.isdigit() for c in term)


def choose(terms: list[str], suggestions: dict[str, Pron], conn, fetch=_http_get) -> dict[str, Pron]:
    """Pick a pronunciation for each term. Never raises for network problems; saves what it learns."""
    shared = {k.lower(): v for k, v in _SHARED.get("pronunciations", {}).items()}
    hints = {k.lower(): v for k, v in suggestions.items()}
    now = int(time.time() * 1000)
    chosen: dict[str, Pron] = {}
    seen: set[str] = set()
    for term in terms:
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        # The admin's fixes come first and are trusted as written.
        fix = conn.execute("SELECT say FROM pronunciation_fixes WHERE term=?", (key,)).fetchone()
        if fix:
            chosen[term] = {"phonemes": None, "spell": fix[0], "source": "admin"}
            continue
        if key in shared and (pron := _from_entry(shared[key], "list")):
            chosen[term] = pron
            continue
        row = conn.execute("SELECT phonemes, spell, source, updated_at FROM pronunciations WHERE term=?", (key,)).fetchone()
        if row and row[2] != "miss":
            chosen[term] = {"phonemes": row[0], "spell": row[1], "source": row[2]}
            continue
        fresh_miss = row is not None and now - row[3] < MISS_TTL_MS
        pron = None
        if not fresh_miss and _dictionary_worthy(term):
            # Wiktionary titles are case-sensitive: try the dictionary form, then the term as written (names).
            ipa = wiktionary_ipa(key, fetch) or (wiktionary_ipa(term, fetch) if term != key else None)
            pron = _from_entry({"ipa": ipa}, "wiktionary") if ipa else None
        if pron is None and key in hints:
            pron = _from_entry(hints[key], "deepseek")
        if pron:
            chosen[term] = pron
            conn.execute("INSERT OR REPLACE INTO pronunciations VALUES (?,?,?,?,?)",
                         (key, pron["phonemes"], pron["spell"], pron["source"], now))
        elif not fresh_miss:
            conn.execute("INSERT OR REPLACE INTO pronunciations VALUES (?,?,?,?,?)", (key, None, None, "miss", now))
    return chosen


def listed_terms(text: str) -> list[str]:
    """Shared-list terms that appear as whole words in the text, as written there."""
    found = []
    for term in _SHARED.get("pronunciations", {}):
        match = re.search(r"(?<![\w])" + re.escape(term) + r"(?![\w])", text, re.IGNORECASE)
        if match:
            found.append(match[0])
    return found


def for_spec(spec: dict, conn) -> dict[str, Pron]:
    """Resolve pronunciations for a whole spec once. Best-effort: any failure means no overrides."""
    try:
        text = " ".join(beat["narration"] for beat in spec["beats"])
        suggestions: dict[str, Pron] = {}
        for entry in spec.get("pronunciations", []):
            pron = _from_entry(entry, "deepseek")  # IPA that misaki can't represent is dropped here
            if pron:
                suggestions[entry["term"]] = pron
        terms = risky_terms(text) + listed_terms(text) + [t for t in suggestions if re.search(
            r"(?<![\w])" + re.escape(t) + r"(?![\w])", text, re.IGNORECASE)]
        ensure_table(conn)
        return choose(terms, suggestions, conn)
    except Exception:
        return {}
