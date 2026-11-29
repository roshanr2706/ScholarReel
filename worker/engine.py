import json
import re
from pathlib import Path

SHARED = Path(__file__).resolve().parent.parent / "shared"
SAY_TABLE = json.loads((SHARED / "say-table.json").read_text(encoding="utf-8"))
FADE_SEC = 1.5
# Length is a style guide (aim 60-90 s, about 200 words); only lengths outside these bounds are rejected.
MIN_SEC, MAX_SEC, TARGET_WORDS = 30, 120, 200
GAP_SEC = 0.2
FPS = 30


def sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.?!])\s+", text) if part.strip()]


def _spell_formulas(text):
    """Read chemical formulas letter by letter for the voice: CO2 -> 'C O 2', MgCl2 -> 'M G C L 2'."""
    from .chem import looks_like_formula

    def spell(match):
        token = match[0]
        if not looks_like_formula(token):
            return token
        return " ".join(" ".join(piece.upper()) if piece.isalpha() else piece for piece in re.findall(r"[A-Z][a-z]?|\d+", token))
    return re.sub(r"\b[A-Za-z0-9]+\b", spell, text)


def apply_say_table(text):
    def hex_literal(match):
        value = match[1]
        return "hex " + (" ".join(value[i:i + 2] for i in range(0, len(value), 2))
                         if len(value) > 2 and len(value) % 2 == 0 else value)
    text = re.sub(r"0x([0-9a-fA-F]+)", hex_literal, text)
    text = re.sub(r"%([a-z0-9]+)", lambda m: "register " + " ".join(m[1].upper()), text)
    text = _spell_formulas(text)
    for table in (SAY_TABLE["instructions"], SAY_TABLE["words"]):
        for word, replacement in table.items():
            text = re.sub(r"\b" + re.escape(word) + r"\b", lambda _: replacement, text)
    return text


def _valid_pronunciation(entry):
    if not isinstance(entry, dict) or set(entry) - {"term", "ipa", "spell"} or ("ipa" in entry) == ("spell" in entry):
        return False
    limits = {"term": 40, "ipa": 80, "spell": 80}
    if "term" not in entry or not all(isinstance(v, str) and 0 < len(v.strip()) <= limits[k] for k, v in entry.items()):
        return False
    if not re.fullmatch(r"\w[\w .'+#-]*", entry["term"]):
        return False  # no brackets or slashes: they would break the [term](/phonemes/) markup
    if "spell" in entry:
        # A spelled form may only space out the term's own letters and digits ("htonl" -> "H to N L").
        squash = lambda text: re.sub(r"[\s-]", "", text).lower()
        return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]*", entry["spell"]) is not None and squash(entry["spell"]) == squash(entry["term"])
    return True


def validate_visual(visual):
    """One visual against the schema's visual definition, then its semantic check."""
    from jsonschema import Draft7Validator
    from .checks import check_visual
    schema = json.loads((SHARED / "scene-spec.schema.json").read_text(encoding="utf-8"))
    validator = Draft7Validator({"$ref": "#/definitions/visual", "definitions": schema["definitions"]})
    errors = list(validator.iter_errors(visual))
    if errors:
        best = max(errors, key=lambda e: len(e.path))
        raise ValueError(f"{visual.get('primitive', 'visual')}: {'/'.join(map(str, best.path))}: {best.message}")
    check_visual(visual)


def validate_spec(spec, course_code=None, hook_style=None):
    from jsonschema import Draft7Validator
    schema = json.loads((SHARED / "scene-spec.schema.json").read_text(encoding="utf-8"))
    if isinstance(spec, dict):
        spec.pop("look", None)  # the look is ours to pick, never the model's
    # Pronunciation hints are best-effort: drop bad entries rather than failing the whole script.
    if isinstance(spec, dict) and "pronunciations" in spec:
        hints = spec.pop("pronunciations")
        kept = [e for e in hints if _valid_pronunciation(e)][:20] if isinstance(hints, list) else []
        if kept:
            spec["pronunciations"] = kept
    # A carry written inside the visual is unambiguous: move it to its beat rather than fail on a schema dump.
    if isinstance(spec, dict) and isinstance(spec.get("beats"), list):
        for beat in spec["beats"]:
            if isinstance(beat, dict) and isinstance(beat.get("visual"), dict) and "carry" in beat["visual"]:
                carry = beat["visual"].pop("carry")
                beat.setdefault("carry", carry)
    errors = sorted(Draft7Validator(schema).iter_errors(spec), key=lambda e: str(e.path))
    if errors:
        raise ValueError("; ".join(f"{'/'.join(map(str, e.path))}: {e.message}" for e in errors[:8]))
    if spec["episode"] > spec["total"]:
        raise ValueError("episode cannot exceed total")
    if hook_style and spec["hookStyle"] != hook_style:
        raise ValueError(f"hookStyle must be {hook_style}")
    segments = [beat["segment"] for beat in spec["beats"]]
    order = {name: i for i, name in enumerate(("hook", "concept", "walkthrough", "takeaway"))}
    if set(segments) != set(order) or segments != sorted(segments, key=order.get):
        raise ValueError("beats must contain hook, concept, walkthrough, takeaway in that order")
    # Course association belongs in metadata, never in any visible or spoken strings.
    content = json.dumps(spec, ensure_ascii=False)
    forbidden = re.compile(r"\b(?:[A-Z]{2,5}\s*\d{3}[A-Z]?|lecture\s*\d+|slide\s*\d+|exams?\b|midterm\w*|final\s+exam|professor\b)", re.I)
    match = forbidden.search(content)
    if match:
        raise ValueError(f"Generic-content rule violated: {match[0]}")
    if course_code and re.sub(r"\s+", "", course_code).lower() in re.sub(r"\s+", "", content).lower():
        raise ValueError("Course code must not appear in content")
    from .carry import chain
    from .checks import check_beat
    # Collect every beat and length problem, so one model retry can fix them all instead of one per retry.
    problems = []
    for index, beat in enumerate(spec["beats"]):
        # A result already said while its picture was on screen needn't be said again in every continued beat.
        others = [spec["beats"][j]["narration"] for j in chain(spec, index) if j != index]
        try:
            check_beat(index, beat, others)
        except ValueError as error:
            problems.append(str(error))
    from .carry import carry_problems
    problems += carry_problems(spec)
    words = sum(len(apply_say_table(beat["narration"]).split()) for beat in spec["beats"])
    clips = sum(len(sentences(beat["narration"])) for beat in spec["beats"])
    estimate = words / 2.5 + clips * GAP_SEC + FADE_SEC
    if not MIN_SEC <= estimate <= MAX_SEC:
        change = f"cut about {words - TARGET_WORDS} words" if estimate > MAX_SEC else f"add about {TARGET_WORDS - words} words"
        problems.append(f"Estimated duration {estimate:.1f}s is outside {MIN_SEC}–{MAX_SEC}s; the narration has {words} "
                        f"spoken words; {change} to reach about {TARGET_WORDS} (150–250)")
    if problems:
        raise ValueError("; ".join(problems))
    return spec


def check_sync(timings, rendered_sec=None):
    for row in timings:
        ratio = row["durationSec"] / row["audioDurationSec"]
        if not 0.9 <= ratio <= 1.4:
            raise ValueError(f"Audio pacing {ratio:.2f}x is outside 0.9–1.4x")
    expected = sum(row["durationSec"] for row in timings) + FADE_SEC
    if not MIN_SEC <= expected <= MAX_SEC:
        raise ValueError(f"Measured duration {expected:.2f}s is outside {MIN_SEC}–{MAX_SEC}s")
    if rendered_sec is not None and abs(expected - rendered_sec) > 0.2:
        raise ValueError(f"Animation/audio drift {abs(expected - rendered_sec):.3f}s exceeds 0.2s")
    return expected
