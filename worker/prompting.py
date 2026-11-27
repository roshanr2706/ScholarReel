"""Course-aware primitive menus for the script and fix prompts."""
import copy
import json
import re
from .engine import SHARED

SUBJECTS = json.loads((SHARED / "subjects.json").read_text(encoding="utf-8"))
EXAMPLES = json.loads((SHARED / "primitive-examples.json").read_text(encoding="utf-8"))


def _schema():
    return json.loads((SHARED / "scene-spec.schema.json").read_text(encoding="utf-8"))


def _all_primitives():
    return [v["properties"]["primitive"]["const"] for v in _schema()["definitions"]["visual"]["oneOf"]]


def family_for(course_code, course_title=""):
    families = SUBJECTS["families"]
    letters = re.match(r"\s*([A-Za-z]*)", course_code or "")[1].upper()
    if letters:
        exact = [name for name, f in families.items() if letters in f["prefixes"]]
        if exact:
            return exact[0]
        starts = [(len(p), name) for name, f in families.items() for p in f["prefixes"] if letters.startswith(p)]
        if starts:
            return max(starts)[1]
    title = (course_title or "").lower()
    for name, f in families.items():
        if any(re.search(rf"\b{re.escape(word)}\b", title) for word in f["keywords"]):
            return name
    return SUBJECTS["fallback"]


def menu(family):
    entry = SUBJECTS["families"][family]
    if entry["primitives"] == "all":
        return [name for name in _all_primitives() if name not in entry.get("exclude", [])]
    return list(entry["primitives"])


def filtered_schema(primitives):
    schema = copy.deepcopy(_schema())
    visuals = schema["definitions"]["visual"]["oneOf"]
    schema["definitions"]["visual"]["oneOf"] = [v for v in visuals if v["properties"]["primitive"]["const"] in primitives]
    return schema


def _ordered(primitives):
    seen = []
    for name in primitives:
        if name not in seen and name in EXAMPLES:
            seen.append(name)
    return seen


def catalogue(course_code, course_title="", extra=()):
    """Prompt text: the course's primitives (plus any in `extra`) with hints, one example each, and their schema."""
    names = _ordered(menu(family_for(course_code or "", course_title)) + list(extra))
    hints = "\n".join(f"- {name}: {EXAMPLES[name]['hint']}" for name in names)
    examples = "\n".join(json.dumps(EXAMPLES[name]["visual"], ensure_ascii=False) for name in names)
    schema = json.dumps(filtered_schema(names), ensure_ascii=False, separators=(",", ":"))
    return (f"Primitives for this reel (use only these):\n{hints}\n"
            f"One example visual per primitive:\n{examples}\nSchema:\n{schema}")


def shape_example(primitives):
    for name in primitives:
        if name != "title_card" and name in EXAMPLES:
            return EXAMPLES[name]["visual"]
    return EXAMPLES["title_card"]["visual"]


def menu_for(course_code, course_title=""):
    return menu(family_for(course_code or "", course_title))
