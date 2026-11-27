"""When each part of a visual appears, from the narration's word timings. Pure Python: no Manim."""
import re
from .numbers import normalize_numbers


def _token(word):
    token = normalize_numbers(word).casefold()
    token = re.sub(r"[^\w.]", "", token).strip(".")
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def _first_word(label):
    words = re.findall(r"[\w.]+", label)
    return _token(words[0]) if words else ""


def reveal_times(labels, rows):
    """Seconds from the start of the beat at which each labelled part appears.

    A part appears at the first spoken word matching its label's first word, in any order. Parts nobody names are
    spread evenly through the first sentence in list order, and every part is visible once the first sentence ends.
    """
    if not labels or not rows:
        return [0.0] * len(labels)
    first_audio = rows[0].get("audioDurationSec") or rows[0]["durationSec"]
    spoken, offset = [], 0.0
    for row in rows:
        for word in row.get("words") or []:
            spoken.append((_token(word["word"]), offset + word["start"]))
        offset += row["durationSec"]
    times, used, last = [], set(), 0.0
    for index, label in enumerate(labels):
        want = _first_word(label)
        hit = next((k for k, (token, _) in enumerate(spoken) if k not in used and want and token == want), None)
        if hit is not None:
            # A named part appears on its own word, whatever its place in the list.
            used.add(hit)
            times.append(min(round(spoken[hit][1], 3), first_audio))
        else:
            # Unnamed parts keep list order, spread through the first sentence.
            last = max(last, min(round(index * first_audio / len(labels), 3), first_audio))
            times.append(last)
    return times


def active_word(words, t):
    """Index of the word being spoken at t seconds into its sentence (the last one once speech ends)."""
    current = None
    for index, word in enumerate(words or []):
        if t >= word["start"]:
            current = index
    return current
