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
    from .speech import speakable
    text = speakable(text)
    text = re.sub(r"%([a-z0-9]+)", lambda m: "register " + " ".join(m[1].upper()), text)
    text = _spell_formulas(text)
    for table in (SAY_TABLE["instructions"], SAY_TABLE["words"]):
        for word, replacement in table.items():
            text = re.sub(r"\b" + re.escape(word) + r"\b", lambda _: replacement, text)
    from .speech import letters
    return letters(text)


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


SEGMENTS = ("hook", "concept", "walkthrough", "takeaway")
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _order_segments(beats):
    """Segments aren't drawn; they only mark the explainer's order. Put them in order instead of failing: the first
    beat is the hook, the last the takeaway, and the middle runs concept then walkthrough."""
    rank = {name: i for i, name in enumerate(SEGMENTS)}
    middle, at = [], 1
    for beat in beats[1:-1]:
        at = max(at, min(2, max(1, rank[beat["segment"]])))
        middle.append(SEGMENTS[at])
    if "walkthrough" not in middle:
        middle[-1] = "walkthrough"
    if "concept" not in middle:
        middle[0] = "concept"
    for beat, segment in zip(beats, ["hook", *middle, "takeaway"]):
        beat["segment"] = segment


def _explain(error, schema):
    """One schema error as a fix the model can act on. A visual that matches no primitive gets the errors of the
    primitive it names, instead of a dump of the whole visual."""
    path = "/".join(map(str, error.path))
    visual = error.instance
    if error.validator == "oneOf" and isinstance(visual, dict) and "primitive" in visual:
        from jsonschema import Draft7Validator
        branches = schema["definitions"]["visual"]["oneOf"]
        branch = next((b for b in branches if b["properties"]["primitive"].get("const") == visual["primitive"]), None)
        if branch is None:
            names = ", ".join(b["properties"]["primitive"]["const"] for b in branches)
            return f'{path}: unknown primitive "{visual["primitive"]}"; use one of {names}'
        inner = sorted(Draft7Validator(branch).iter_errors(visual), key=lambda e: str(e.path))
        return "; ".join(f"{'/'.join(map(str, [*error.path, *e.path]))}: {_message(e)}" for e in inner)
    return f"{path}: {_message(error)}"


def _message(error):
    """jsonschema's message, with the limit: "'unaffected parents, affected daughter' is too long" alone sent the
    model back with another label that was still too long."""
    if error.validator == "maxLength" and isinstance(error.instance, str):
        return f"{error.message} ({len(error.instance)} characters; at most {error.validator_value})"
    if error.validator == "maxItems" and isinstance(error.instance, list):
        return f"is too long ({len(error.instance)} items; at most {error.validator_value})"
    return error.message


def _repair(spec, known):
    """Mend what the model gets wrong but the worker can settle without guessing, so retries go to real mistakes:
    a "claimed" on a visual that computes nothing (nothing on screen can contradict it), a claim that differs from
    the computed result when the narration already says that result, a right claim on a beat whose narration doesn't
    say it and says nothing against it (as if the claim were left out), and a continue onto a different visual type
    (it can only start fresh)."""
    from .carry import chain
    from .checks import _parse_claim, _said, _same, check_visual
    from .numbers import matches
    beats = spec["beats"]
    from .flowgraph import check_flow, dag_tiers
    for index, beat in enumerate(beats):
        if index and beat.get("carry") == "continue" and beats[index - 1]["visual"]["primitive"] != beat["visual"]["primitive"]:
            beat["carry"] = "fresh"
        # A chain or branch can't give a node two parents ("E and M both forward to D"); levels can.
        params = beat["visual"]["params"]
        if beat["visual"]["primitive"] == "flow" and params["layout"] in ("chain", "branch"):
            try:
                check_flow(params)
            except ValueError:
                tree = dict(params, layout="branch")
                try:
                    check_flow(tree)  # one step feeding two ("the chain feeds the gradient and O2"): a tree
                    params["layout"] = "branch"
                    continue
                except ValueError:
                    pass
                tiers = dag_tiers(params)
                if tiers:
                    params["layout"] = "tiers"
                    for node in params["nodes"]:
                        node["tier"] = tiers[node["id"]]
    for index, beat in enumerate(beats):
        visual, params = beat["visual"], beat["visual"]["params"]
        worked = visual["primitive"] == "equation" and "formula" in params
        if "claimed" not in params and not worked:
            continue
        try:
            derived = check_visual(visual)
        except ValueError:
            continue  # check_beat reports the visual's own problem
        if derived is None:
            del params["claimed"]
            continue
        value = derived["value"]
        said = _said(beat["narration"], derived)
        heard = said + [n for j in chain(spec, index) if j != index for n in _said(beats[j]["narration"], derived)]
        if any(_same(n, value) for n in heard):
            if "claimed" in params and not isinstance(value, tuple):
                params["claimed"] = float(f"{value:.4g}")  # 14.500043 -> 14.5
            continue
        try:
            right = "claimed" not in params or _same(_parse_claim(params["claimed"], value), value)
        except ValueError:
            continue
        # The beat lists forces or gives another quantity and says the result later, if at all. Numbers that are the
        # visual's own inputs are working; any other value in the result's unit contradicts it and is left to fail.
        excused = [*derived.get("inputs", []), *known.get(derived["unit"], ())]
        contradicted = [n for n in said if isinstance(value, tuple) or not any(matches(n, other) for other in excused)]
        if contradicted:
            if worked:
                params.setdefault("claimed", float(f"{value:.4g}"))  # so check_beat reports the contradiction
            continue
        if not right:
            continue
        if worked and not any(_same(n, value) for n in (_said(beats[index + 1]["narration"], derived)
                                                        if index + 1 < len(beats) else [])):
            _show_working(params)
        else:
            params.pop("claimed", None)


def _misfit_formula(visual):
    """An equation forced into a formula it isn't (AMAT as v = v0 + a·t with cycles, a range claimed through it), when
    the model also wrote the real working as steps: the formula doesn't solve with its givens, or solves to something
    other than the claimed number while the steps reach that number."""
    from .formulas import solve
    from .numbers import matches, quantities
    params = visual.get("params") if isinstance(visual, dict) and visual.get("primitive") == "equation" else None
    if not isinstance(params, dict) or "formula" not in params:
        return False
    steps = params.get("steps")
    if not isinstance(steps, list) or not steps or not all(isinstance(s, str) and s for s in steps):
        return False
    try:
        _, value, _ = solve(params["formula"], params.get("given") or [])
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return True
    claimed = params.get("claimed")
    if isinstance(claimed, bool) or not isinstance(claimed, (int, float)) or matches(claimed, value):
        return False
    return any(matches(n, claimed) and matches(claimed, n) for step in steps for n, _ in quantities(step))


def _show_working(params):
    """A worked equation whose answer nobody says, now or in the next beat, drew a number the narration never reaches,
    often from invented inputs (v from a made-up t while the beat is about a). Show the model's own working, or the
    formula's symbolic form, instead."""
    from .formulas import FORMULAS
    steps = list(params.pop("steps", []))
    display = FORMULAS.get(params.pop("formula"), {}).get("display", "")
    for key in ("given", "claimed"):
        params.pop(key, None)
    label = params.pop("label", None)
    params["expression"] = steps.pop(0) if steps else display
    if steps:
        params["steps"] = steps
    if label:
        params["label"] = label


def _known_values(spec, notes):
    """unit -> values the notes state or any visual computes: facts a narration may give after another result."""
    from .checks import check_visual
    from .numbers import quantities
    known = {}
    for number, unit in quantities(apply_say_table(notes)) if notes else []:
        if unit:
            known.setdefault(unit, []).append(number)
    for beat in spec["beats"]:
        try:
            derived = check_visual(beat["visual"])
        except ValueError:
            continue
        if derived and derived["unit"] and not isinstance(derived["value"], tuple):
            known.setdefault(derived["unit"], []).append(derived["value"])
    return known


def validate_spec(spec, course_code=None, hook_style=None, notes=""):
    """notes: the source notes, whose numbers a narration may state alongside a visual's result."""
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
            # Formulas name symbols in plain text ("v0"); the model often writes subscripts ("v₀").
            given = beat.get("visual", {}).get("params", {}).get("given") if isinstance(beat, dict) else None
            for entry in given if isinstance(given, list) else []:
                if isinstance(entry, dict) and isinstance(entry.get("symbol"), str):
                    entry["symbol"] = entry["symbol"].translate(SUBSCRIPTS)
            if isinstance(beat, dict) and _misfit_formula(beat.get("visual")):
                _show_working(beat["visual"]["params"])
            # Givens without a formula compute nothing; the model dropped the formula and kept them.
            params = beat.get("visual", {}).get("params") if isinstance(beat, dict) else None
            if (isinstance(params, dict) and beat["visual"].get("primitive") == "equation" and "given" in params
                    and "formula" not in params and "expression" in params):
                params.pop("given")
    # The hook style is what was asked for; the model only writes it out. Set it rather than spend a retry.
    if isinstance(spec, dict) and hook_style:
        spec["hookStyle"] = hook_style
    # A field the schema doesn't have is an extra nothing reads; dropping it beats rewriting the script.
    from .mend import prune_extras
    prune_extras(spec, schema)
    errors = sorted(Draft7Validator(schema).iter_errors(spec), key=lambda e: str(e.path))
    if errors:
        raise ValueError("; ".join(_explain(error, schema) for error in errors)[:3000])
    if spec["episode"] > spec["total"]:
        raise ValueError("episode cannot exceed total")
    _order_segments(spec["beats"])
    # Course association belongs in metadata, never in any visible or spoken strings. Course codes are upper case
    # ("BIOL 121"); matching them case-blind flagged ordinary numbers ("out of 929").
    content = json.dumps(spec, ensure_ascii=False)
    forbidden = re.compile(r"\b[A-Z]{2,5}\s*\d{3}[A-Z]?\b|(?i:\blecture\s*\d+|\bslide\s*\d+|\bexams?\b|\bmidterm\w*"
                           r"|\bfinal\s+exam|\bprofessor\b)")
    match = forbidden.search(content)
    if match:
        raise ValueError(f"Generic-content rule violated: {match[0]}")
    if course_code and re.sub(r"\s+", "", course_code).lower() in re.sub(r"\s+", "", content).lower():
        raise ValueError("Course code must not appear in content")
    from .carry import chain
    from .checks import check_beat
    known = _known_values(spec, notes)
    _repair(spec, known)
    # Collect every beat and length problem, so one model retry can fix them all instead of one per retry.
    problems = []
    for index, beat in enumerate(spec["beats"]):
        # A result already said while its picture was on screen needn't be said again in every continued beat.
        others = [spec["beats"][j]["narration"] for j in chain(spec, index) if j != index]
        try:
            check_beat(index, beat, others, known)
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
                        f"spoken words; {change} to reach about {TARGET_WORDS} (170–220)")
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
