# STEM primitives, batch 1: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bio, chem and physics courses get their first real visuals: `plot`, `flow`, `reaction`, `free_body` and `punnett`, plus `term_card`, `compare` and a worked-solution `equation`. Every result they show is computed by our code, checked against what the narration says, and offered only to the courses it fits.

**Architecture:**
- Science logic is pure Python with no Manim, one module per domain: `chem.py`, `numbers.py`, `formulas.py`, `curves.py`, `flowgraph.py`, `mechanics.py`, `genetics.py`. Unit tests run without Manim.
- A check registry in `worker/checks.py` replaces today's one-off `highlight` check in `validate_spec`. A primitive's check validates its params and returns any claimable result. Generic code compares that result with `claimed` and with the narration.
- Drawing for the new primitives lives in `worker/render_stem.py`. `render_spec.primitive()` dispatches to it. It recomputes results by calling the same pure modules, so the drawing and the validation can't disagree.
- `shared/subjects.json` maps course-code prefixes to families and menus, and `shared/primitive-examples.json` holds one example per primitive. `worker/prompting.py` builds a filtered schema plus guidance from both, and `script.py` and `fix.py` use it.

**Tech Stack:** Python 3 + unittest, jsonschema (Draft 7), Manim 0.19 (Cairo renderer, `Text` only, no LaTeX), numpy, DeepSeek via its OpenAI-compatible API.

**Spec:** `docs/superpowers/specs/2026-11-26-stem-primitives-design.md` (sections *Design* and *Primitive catalogue*, and *Rollout* batch 1).

**Branch:** create `stem-primitives` from the current `feedback` HEAD, because `worker/fix.py` exists only there. Leave the unrelated uncommitted changes (`.claude/launch.json`, `server/regenerate.test.ts`) out of every commit.

## Global Constraints

- **No LaTeX in the image.** The Dockerfile installs no TeX. Never use `Tex`, `MathTex`, `DecimalNumber`, `Integer`, `Matrix`, or `Axes`/`NumberLine` with `include_numbers=True`. All text goes through `render_spec.text()` or the rich-text helper from Task 5.
- **Nothing the model writes is executed.** Curves come only from the whitelisted families in `curves.py`, and formulas only from the ids in `formulas.py`. No `eval`, `exec` or `sympy.sympify` on model strings.
- **Body area:** design every primitive for 7.8 wide × 6 tall in scene units. `SpecScene` still scales anything larger down. Palette: `ACCENT #38BDF8`, `MUTED #94A3B8`, background `#080B10`, plus the five pipeline colours already in `render_spec.py`. Fonts: `SERIF` (CMU Serif) and `MONO` (JetBrains Mono).
- **Claim tolerance:** a claimed or narrated value `n` matches the computed value `c` when `abs(n - c) <= max(0.02 * abs(c), 0.005)`.
- **Validation accepts any schema-valid primitive.** The menu only steers the prompt.
- **The family comes only from `shared/subjects.json`.** No database column, no UI.
- **Menus list only primitives that exist.** Batch 1 has the 7 existing primitives plus `plot`, `flow`, `compare`, `term_card`, `reaction`, `free_body` and `punnett`.
- **Narration says formulas in words.** Reject any narration token made of ≥2 element-symbol groups that contains a digit (`H2O`, `CO2`, `C6H12O6`).
- **Retries stay at 3.** Every validation error names the beat index (0-based), the primitive and the specific value.
- **No RDKit in batch 1.**
- **Tests:** run `python -m unittest discover -s worker/tests -v`. Tests that need Manim use `@unittest.skipUnless(importlib.util.find_spec("manim"), "manim not installed")` and actually run inside the Docker image.
- **Commits:** one per task, with no attribution lines.

## Review Focus

1. **A narration that repeats input values with the claim's unit.** "10 newtons down, 4 newtons of friction, so 6 newtons net" must pass, not fail as a conflicting number. Test in Task 3 (`test_inputs_with_same_unit_are_not_conflicts`) and Task 10.
2. **Existing CS reels.** `examples/memory.spec.json` and specs that use `byte_row`/`code_block` highlights must validate exactly as before, including the "highlight is outside the data" error. Test in Task 3.
3. **Biology and chemistry words that look like formulas.** "F1 generation", "ATP", "pH 7", "NADH" and "B12" must pass the formula-token rule, while "CO2" and "H2O" fail. Test in Task 3.
4. **Curves with asymptotes or overflow.** `inverse` across x = 0 and `exponential` with large k must not crash validation or rendering. Non-finite samples are dropped, and a curve that is never visible fails with a clear error. Test in Task 7.
5. **Regenerating an old reel with no course info.** `rewrite_spec(spec, fixes)` called without `course` must still work, using the general menu. Test in Task 4.

---

## Recipe shared by Tasks 6–11 (each new primitive)

Each primitive task does these five things. The task lists only what's specific to it.
1. **Schema:** add a `oneOf` entry under `definitions.visual` in `shared/scene-spec.schema.json`, in the existing style: `additionalProperties: false`, `primitive` as a `const`, every string with `maxLength`, every array with `maxItems`.
2. **Example:** add `"<name>": {"hint": "<one line on when to use it>", "visual": {...}}` to `shared/primitive-examples.json`.
3. **Menu:** add the name to the right families in `shared/subjects.json`.
4. **Check:** register `@register("<name>")` in `worker/checks.py`. It returns a `Derived` (see Task 3) or `None` and raises `ValueError` with a message starting `"<name>: "`.
5. **Draw:** add `STEM_DRAW["<name>"] = draw_<name>`, with signature `draw_<name>(p: dict) -> VGroup`, in `worker/render_stem.py`.

`worker/tests/test_examples.py` (Task 4) and `worker/tests/test_render_stem.py` (Task 5) automatically pick up the new example, so every primitive is schema-checked, semantically checked and rendered without extra test code.

---

### Task 1: Chemical formulas and element data

**Files:**
- Create: `shared/elements.json`, `worker/chem.py`
- Test: `worker/tests/test_chem.py`

**Interfaces:**
- Produces:
  - `ELEMENTS: dict[str, dict]`: symbol → `{"name": str, "z": int}`, all 118. Later batches add more fields.
  - `Species = NamedTuple("Species", [("atoms", Counter), ("charge", int), ("state", str | None)])`
  - `parse_formula(text: str) -> Species`
  - `check_balance(left: list[tuple[int, str]], right: list[tuple[int, str]]) -> None`
  - `formula_segments(text: str) -> list[tuple[str, str]]`: kinds are `"base" | "sub" | "sup"`
  - `looks_like_formula(token: str) -> bool`

Grammar (decided here): `species := part ( ("·"|"*") count? part )* ("^" charge)? ("(" state ")")?`.
- `part` is one or more groups. A group is an `Element count?` or a `"(" group+ ")" count?`.
- `charge` is `digit? [+-]`. `state` is one of `s | l | g | aq`.
- The electron is written `e^-` (or `e-`): no atoms, charge −1.
- In a hydrate like `CuSO4·5H2O`, the leading count multiplies the part after the dot.

- [ ] **Step 1: Write the failing tests**

```python
class FormulaTests(unittest.TestCase):
    def test_parses_groups_charge_state(self):
        s = parse_formula("Ca(OH)2(aq)")
        self.assertEqual(dict(s.atoms), {"Ca": 1, "O": 2, "H": 2}); self.assertEqual((s.charge, s.state), (0, "aq"))
        self.assertEqual(parse_formula("SO4^2-").charge, -2)
        self.assertEqual(parse_formula("Fe^3+").charge, 3)
        self.assertEqual(dict(parse_formula("CuSO4·5H2O").atoms), {"Cu": 1, "S": 1, "O": 9, "H": 10})
        self.assertEqual(parse_formula("e^-"), Species(Counter(), -1, None))

    def test_rejects_unknown_and_malformed(self):
        for bad in ["Xx2", "H2O)", "h2o", "", "H2O^", "NaCl(q)"]:
            with self.assertRaises(ValueError): parse_formula(bad)
        with self.assertRaisesRegex(ValueError, "Unknown element 'Xx'"): parse_formula("XxO2")

    def test_balance(self):
        check_balance([(2, "H2"), (1, "O2")], [(2, "H2O")])
        with self.assertRaisesRegex(ValueError, "O is 2 on the left and 1 on the right"):
            check_balance([(1, "H2"), (1, "O2")], [(1, "H2O")])
        with self.assertRaisesRegex(ValueError, "charge"):
            check_balance([(1, "Fe^3+"), (1, "e^-")], [(1, "Fe^+")])

    def test_segments(self):
        self.assertEqual(formula_segments("SO4^2-(aq)"), [("SO", "base"), ("4", "sub"), ("2-", "sup"), ("(aq)", "base")])
        self.assertEqual(formula_segments("C6H12O6"), [("C", "base"), ("6", "sub"), ("H", "base"), ("12", "sub"), ("O", "base"), ("6", "sub")])

    def test_formula_tokens(self):
        for yes in ["H2O", "CO2", "C6H12O6", "MgCl2"]: self.assertTrue(looks_like_formula(yes), yes)
        for no in ["F1", "ATP", "pH", "NADH", "B12", "DNA", "O2"]: self.assertFalse(looks_like_formula(no), no)
        self.assertEqual(len(ELEMENTS), 118); self.assertEqual(ELEMENTS["Og"]["z"], 118)
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_chem -v`. Expected: `ModuleNotFoundError: worker.chem`.
- [ ] **Step 3: Write `shared/elements.json`** (standard IUPAC symbols and names, Z 1–118) and **implement `worker/chem.py`** as a small recursive-descent parser over the grammar above.
  - `check_balance` compares the totals of coefficient × atoms per element, in alphabetical element order, then compares total charge. Messages: `"{El} is {l} on the left and {r} on the right"` and `"charge is {l} on the left and {r} on the right"`.
  - `looks_like_formula` is true when the token matches `(?:[A-Z][a-z]?\d*){2,}`, contains a digit, and parses with every symbol in `ELEMENTS`.
- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: `OK`.
- [ ] **Step 5: Commit:** `git add shared/elements.json worker/chem.py worker/tests/test_chem.py && git commit -m "feat(worker): chemical formula parser and element data"`

### Task 2: Spoken numbers and units

**Files:**
- Create: `worker/numbers.py`
- Test: `worker/tests/test_numbers.py`

**Interfaces:**
- Produces:
  - `normalize_numbers(text: str) -> str`
  - `quantities(text: str) -> list[tuple[float, str | None]]`
  - `ratios(text: str) -> list[tuple[int, ...]]`
  - `canonical_unit(word: str) -> str | None`
  - `matches(said: float, computed: float) -> bool`
  - `fmt(value: float) -> str`: 3 significant figures, trailing zeros stripped, so `4.0 → "4"` and `6.3246 → "6.32"`.
- Canonical units for batch 1: `N, kg, m/s, m/s^2, s, V, A, Ω, J, atm, L, mol, K, %`. Each takes its symbol, its singular and plural word forms, and `metre` spellings. Per-second forms are spoken as "meters per second (squared)".

- [ ] **Step 1: Write the failing tests**

```python
class NumberTests(unittest.TestCase):
    def test_words_to_digits(self):
        self.assertEqual(normalize_numbers("four point five ohms"), "4.5 ohms")
        self.assertEqual(normalize_numbers("twenty one newtons"), "21 newtons")
        self.assertEqual(normalize_numbers("three quarters of them"), "0.75 of them")
        self.assertEqual(normalize_numbers("a half-life of one hundred and two years"), "a half-life of 102 years")

    def test_quantities_with_units(self):
        self.assertEqual(quantities("a net force of 6 newtons and 2.5 m/s^2"), [(6.0, "N"), (2.5, "m/s^2")])
        self.assertEqual(quantities("nine point eight meters per second squared"), [(9.8, "m/s^2")])
        self.assertEqual(quantities("about 45 percent of 3 cells"), [(45.0, "%"), (3.0, None)])

    def test_ratios(self):
        self.assertEqual(ratios("a 9:3:3:1 split, or three to one"), [(9, 3, 3, 1), (3, 1)])

    def test_tolerance_and_format(self):
        self.assertTrue(matches(6.3, 6.32)); self.assertFalse(matches(6.0, 4.0)); self.assertTrue(matches(0.0, 0.004))
        self.assertEqual([fmt(4.0), fmt(6.3246), fmt(0.000123)], ["4", "6.32", "0.000123"])
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_numbers -v`. Expected: an import error.
- [ ] **Step 3: Implement `worker/numbers.py`.**
  - Number words: zero–nineteen, the tens, "hundred", "thousand" and "and", with "point" followed by digit words for decimals, plus "negative".
  - Fractions only after a number word or "a"/"one": half, third(s), quarter(s). "Half-life" stays as it is.
  - `quantities` reads a number, then looks ahead up to 4 words for the longest unit phrase that `canonical_unit` knows.
  - `ratios` reads integers joined by `:` or `" to "`, with ≥2 parts.
- [ ] **Step 4: Run the tests and confirm they pass.** Expected: `OK`.
- [ ] **Step 5: Commit:** `feat(worker): read numbers, units and ratios from narration`

### Task 3: Check registry, claim checks and narration checks

**Files:**
- Create: `worker/checks.py`
- Modify: `worker/engine.py` (in `validate_spec`, replace the `highlight` loop at lines 72–75 and add `validate_visual`)
- Test: `worker/tests/test_checks.py`

**Interfaces:**
- Consumes:
  - `numbers.quantities`, `ratios`, `matches`, `fmt`, `normalize_numbers`
  - `chem.looks_like_formula`
  - `engine.apply_say_table`
- Produces:
  - `Derived = TypedDict("Derived", {"label": str, "value": float | tuple[int, ...], "unit": str | None, "inputs": list[float]})`. `value` is a tuple for ratios.
  - `register(name: str) -> decorator`, which fills `CHECKS: dict[str, Callable[[dict], Derived | None]]`
  - `check_beat(index: int, beat: dict) -> None`
  - `check_narration_formulas(index: int, narration: str) -> None`
  - In `engine.py`: `validate_visual(visual: dict) -> None` (one visual against `{"$ref": "#/definitions/visual"}` plus its check)
- Error formats, copied exactly:
  - `"beat {i}: {primitive} claimed {label} {claimed} {unit}, computed {value} {unit}"`
  - `"beat {i}: narration never states the computed {label} ({value} {unit})"`
  - `"beat {i}: narration says {label} is {n} {unit}, but the visual computes {value} {unit}"`
  - `"beat {i}: say formulas in words in narration (found '{token}')"`
  - For ratios, `{unit}` is omitted and values are written `3:1`.

`check_beat` does the following:
1. Runs `CHECKS.get(primitive)`. If that returns `Derived` and `params` has `claimed`, it compares the two and raises on mismatch.
2. If `claimed` is present, it reads the narration through `apply_say_table` and `normalize_numbers`. It needs one quantity with the same unit that `matches` the value. A ratio must be equal, tuple for tuple.
3. It rejects any quantity with the same unit that doesn't match the value and isn't within tolerance of any value in `inputs`. For ratios, it rejects any ratio of the same length that isn't equal.

Narration formula checks run on every beat. The existing highlight rule moves into `@register("byte_row")` and `@register("code_block")` with the same message.

- [ ] **Step 1: Write the failing tests.** Use a throwaway primitive, registered in the test module, that returns `{"label": "net force", "value": 6.0, "unit": "N", "inputs": [10.0, 4.0]}`.

```python
def test_claim_mismatch(self):
    with self.assertRaisesRegex(ValueError, r"beat 2: fake claimed net force 5 N, computed 6 N"):
        check_beat(2, beat("The net force is five newtons.", claimed=5))
def test_narration_must_state_claim(self):
    with self.assertRaisesRegex(ValueError, r"beat 0: narration never states the computed net force \(6 N\)"):
        check_beat(0, beat("The forces do not cancel.", claimed=6))
def test_number_words_count(self):
    check_beat(0, beat("So the net force is six newtons.", claimed=6))
def test_conflicting_value_fails(self):
    with self.assertRaisesRegex(ValueError, "narration says net force is 8 N"):
        check_beat(0, beat("It is 6 newtons, or really 8 newtons.", claimed=6))
def test_inputs_with_same_unit_are_not_conflicts(self):
    check_beat(0, beat("Gravity pulls 10 newtons, friction 4 newtons, leaving 6 newtons net.", claimed=6))
def test_no_claim_no_narration_check(self):
    check_beat(0, beat("Some forces act here.", claimed=None))
def test_formula_tokens_in_narration(self):
    with self.assertRaisesRegex(ValueError, "found 'CO2'"): check_narration_formulas(1, "Plants take in CO2.")
    check_narration_formulas(1, "The F1 generation makes ATP at pH 7 using NADH and vitamin B12.")
def test_existing_cs_specs_unchanged(self):
    validate_spec(json.loads(EXAMPLE.read_text()), "CPSC 213", "puzzle")
    bad = json.loads(EXAMPLE.read_text()); bad["beats"][0]["visual"]["params"]["highlight"] = 7
    with self.assertRaisesRegex(ValueError, "byte_row: highlight is outside the data"): validate_spec(bad)
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_checks -v`. Expected: an import error.
- [ ] **Step 3: Implement `worker/checks.py`, then in `engine.validate_spec` call `check_beat(i, beat)` for every beat**, after the existing content rules and before the duration estimate. Delete the old highlight loop. Add `validate_visual`.
- [ ] **Step 4: Run the new tests and the full suite.** Run `python -m unittest discover -s worker/tests -v`. Expected: `OK`, including the existing `test_pipeline` and `test_fix`.
- [ ] **Step 5: Commit:** `feat(worker): primitive check registry with claim and narration checks`

### Task 4: Subject families, filtered schema and prompts

**Files:**
- Create: `shared/subjects.json`, `shared/primitive-examples.json`, `worker/prompting.py`
- Modify: `worker/script.py:15-33`, `worker/fix.py:7-35` (prompt, plus a new `course` parameter), `worker/pipeline.py:49`
- Test: `worker/tests/test_prompting.py`, `worker/tests/test_examples.py`

**Interfaces:**
- Consumes:
  - `engine.validate_visual`
  - the schema file
- Produces:
  - `family_for(course_code: str, course_title: str = "") -> str`: `"biology" | "chemistry" | "physics" | "math" | "cs" | "general"`
  - `menu(family: str) -> list[str]`
  - `filtered_schema(primitives: list[str]) -> dict`
  - `catalogue(course_code: str | None, course_title: str = "") -> str`: the compact filtered schema JSON, a list of `name: hint` lines, and one example visual per primitive
  - `shape_example(primitives: list[str]) -> dict`: the first menu example that isn't `title_card`
  - `fix.rewrite_spec(spec, fixes, client=None, course: tuple[str, str] | None = None)`

`subjects.json` shape: `{"families": {"<family>": {"prefixes": [...], "keywords": [...], "primitives": [...]}}, "fallback": "general"}`.
- Prefixes:
  - biology: `BIOL BIO BIOC MICB GENE ZOOL BOTA ECOL PHYL`
  - chemistry: `CHEM CHM`
  - physics: `PHYS PHY ASTR`
  - math: `MATH STAT`
  - cs: `CPSC CS CSC COMP CMPT`
- Matching:
  1. Match the leading letters of the code against the prefixes first.
  2. If that fails, match title keywords, case-insensitively, as whole words.
  3. Otherwise, use `general`.
- Menus in batch 1. The core primitives are `title_card`, `equation`, `plot`, `flow`, `compare` and `term_card`.
  - biology: core + `punnett`, `reaction`
  - chemistry: core + `reaction`
  - physics: core + `free_body`, `vector_field`
  - math: core + `vector_field`
  - cs: core + `byte_row`, `code_block`, `pipeline_grid`, `cache_fsm`
  - general: every primitive except the four CS-only ones

These are the final batch 1 lists. In this task, write only the names that already exist (the 7 current primitives), because `test_examples` fails on a menu name with no schema entry. Tasks 6–11 each add their own name.

When `rewrite_spec` gets no `course`, it uses the `general` menu **plus every primitive the spec already uses**. That way an old CS reel can still keep its `byte_row` beats.

**Prompt changes:**
- In `script.py`, replace the inline schema and `byte_row` example with `catalogue(...)` and `shape_example(...)`.
- Drop the line "Vector fields use the matrix…" from the shared text and move it into `vector_field`'s hint.
- Add two rules:
  - "Write chemical formulas in words in narration (say 'carbon dioxide' or 'C O two'); visuals use formula strings like CO2."
  - "When narration states a result a visual computes, put that number in the visual's claimed field."
- `fix.py` uses the same `catalogue`. `pipeline.py:49` passes `course=(job_input.get("courseCode"), job_input.get("courseTitle", ""))`.

- [ ] **Step 1: Write the failing tests**

```python
# test_prompting.py
def test_family_mapping(self):
    self.assertEqual(family_for("BIOL 200"), "biology"); self.assertEqual(family_for("PHYS 157"), "physics")
    self.assertEqual(family_for("XYZ 101", "Organic Chemistry"), "chemistry"); self.assertEqual(family_for("ARTS 1", "Drawing"), "general")
def test_filtered_schema_only_has_menu(self):
    consts = [v["properties"]["primitive"]["const"] for v in filtered_schema(menu("physics"))["definitions"]["visual"]["oneOf"]]
    self.assertEqual(sorted(consts), sorted(menu("physics"))); self.assertNotIn("byte_row", catalogue("PHYS 157"))
def test_script_prompt_uses_course_menu(self):  # StubClient as in test_fix.py
    make_script({...physics job...}, client=stub); self.assertNotIn("byte_row", stub.sent[0][0]["content"])
def test_rewrite_without_course_keeps_used_primitives(self):  # Review Focus 5
    rewrite_spec(memory_spec, FIXES, client=stub)  # no course
    prompt = stub.sent[0][0]["content"]; self.assertIn('"byte_row"', prompt); self.assertNotIn('"cache_fsm"', prompt)
# test_examples.py
def test_every_schema_primitive_has_a_valid_example_and_menu_entries_exist(self):
    names = {v["properties"]["primitive"]["const"] for v in SCHEMA["definitions"]["visual"]["oneOf"]}
    self.assertEqual(names, set(EXAMPLES)); [validate_visual(e["visual"]) for e in EXAMPLES.values()]
    for family in SUBJECTS["families"]: self.assertLessEqual(set(menu(family)), names)
```

`make_script` gains `client=None`, the same injection `rewrite_spec` already has.

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_prompting worker.tests.test_examples -v`.
- [ ] **Step 3: Write the two JSON files**, with examples for the 7 existing primitives taken from `worker/tests/render_smoke.py`. Then **implement `prompting.py`** and wire up `script.py`, `fix.py` and `pipeline.py`.
- [ ] **Step 4: Run the full worker suite.** Expected: `OK`.
- [ ] **Step 5: Commit:** `feat(worker): subject-aware primitive menus in script and fix prompts`

### Task 5: Rich-text typesetting and the STEM renderer module

**Files:**
- Create: `worker/render_stem.py`
- Modify: `worker/render_spec.py:28,79` (dispatch to `STEM_DRAW` before the final `raise`), `worker/tests/render_smoke.py` (load its visuals from `shared/primitive-examples.json`)
- Test: `worker/tests/test_render_stem.py`

**Interfaces:**
- Consumes:
  - `chem.formula_segments`
  - `render_spec.text`, `ACCENT`, `MUTED`, `SERIF`
- Produces:
  - `STEM_DRAW: dict[str, Callable[[dict], VGroup]]`
  - `rich(segments: list[tuple[str, str]], size: int = 32, color=WHITE) -> VGroup`
  - `formula(text: str, size: int = 32, color=WHITE) -> VGroup`: `rich(formula_segments(text))`
  - `unit_text(unit: str, size: int = 26, color=MUTED) -> VGroup`: renders `^n` as superscript, so `m/s^2` becomes m/s²

`rich` draws `sub` pieces at 0.6× size, shifted down by 0.25× the base height, and `sup` pieces at 0.6× size, shifted up by 0.45×. Each piece is a separate `Text`. Don't use Unicode sub/superscript glyphs.

To avoid an import cycle, `render_stem` imports the helpers from `render_spec` lazily, or the helpers move into `render_spec` and are imported from there. Either is fine; the dispatch must not import at module top in both directions.

- [ ] **Step 1: Write the failing test** (it skips when Manim isn't installed)

```python
@unittest.skipUnless(importlib.util.find_spec("manim"), "manim not installed")
class RenderStemTests(unittest.TestCase):
    def test_every_example_draws_without_tex(self):
        from manim import VGroup, SingleStringMathTex
        from worker.render_spec import primitive
        for name, example in EXAMPLES.items():
            body = primitive(example["visual"])
            self.assertIsInstance(body, VGroup, name); self.assertGreater(body.width, 0, name)
            self.assertFalse(any(isinstance(m, SingleStringMathTex) for m in body.get_family()), name)
    def test_formula_has_subscript_below_baseline(self):
        from worker.render_stem import formula
        g = formula("H2O"); self.assertLess(g[1].get_bottom()[1], g[0].get_bottom()[1])
```

- [ ] **Step 2: Run it in Docker and confirm it fails.** Run `docker compose exec backend python -m unittest worker.tests.test_render_stem -v`. Expected: an import error for `worker.render_stem`.
- [ ] **Step 3: Implement `render_stem.py`, then add the dispatch and change `render_smoke.py`.**
- [ ] **Step 4: Run the test and the smoke render in Docker.** First the test command above, then `docker compose exec backend python -m manim -ql -r 270,480 --disable_caching --media_dir /tmp/primitive-smoke worker/tests/render_smoke.py PrimitiveSmoke`. Expected: `OK`, and an MP4 written.
- [ ] **Step 5: Commit:** `feat(worker): STEM renderer module with formula typesetting`

### Task 6: `term_card`, `compare` and worked-solution `equation`

**Files:**
- Create: `worker/formulas.py`
- Modify: the recipe files, plus `render_spec.py`'s `equation` branch, which delegates to `render_stem.draw_equation` when `formula` is present.
- Test: `worker/tests/test_formulas.py`

**Interfaces:**
- Produces:
  - `FORMULAS: dict[str, dict]`
  - `solve(formula_id: str, given: list[dict]) -> tuple[str, float, str]`: returns `(symbol, value, unit)`
  - When `formula` is set, the `equation` check returns `{"label": symbol, "value": value, "unit": unit, "inputs": [g["value"] for g in given]}`. Without it, the check returns `None`.

Params:
- **`term_card`:** `{term ≤40, definition ≤160, example? ≤120}`
- **`compare`:** `{columns: 2–3 × {heading ≤20}, rows: 1–5 × {cells: [≤40] × len(columns)}}`. The check makes sure each row has exactly as many cells as there are columns: `"compare: row 1 has 2 cells for 3 columns"`.
- **`equation`:** the schema adds optional `formula` (enum of `FORMULAS` ids), `given` (≤4 × `{symbol ≤4, value, unit ≤10}`), `steps` (≤4 × ≤48) and `claimed` (number). `expression` becomes optional through `anyOf [{required:[expression]}, {required:[formula, given]}]`. With `formula`, the renderer shows `FORMULAS[id]["display"]`, then the given lines, the steps and the result line `symbol = fmt(value) unit` in `ACCENT`.

Formula ids for batch 1 (display strings use Unicode):

| id | display | symbols → unit |
|---|---|---|
| `ohms_law` | `V = I·R` | V→V, I→A, R→Ω |
| `newton_second` | `F = m·a` | F→N, m→kg, a→m/s^2 |
| `kinematics_v` | `v = v₀ + a·t` | v→m/s, v0→m/s, a→m/s^2, t→s |
| `kinetic_energy` | `KE = ½·m·v²` | KE→J, m→kg, v→m/s |
| `ideal_gas` | `P·V = n·R·T  (R = 0.08206 L·atm/(mol·K))` | P→atm, V→L, n→mol, T→K |

`solve` errors:
- `"equation: {id} needs all but one of {symbols}"`
- `"equation: {symbol} must be in {unit}, got {given_unit}"`
- `"equation: {symbol} would divide by zero"`
- `"equation: no real {symbol} solves this"`, for example a negative value under a square root
- an unknown symbol

- [ ] **Step 1: Write the failing tests**

```python
def test_solves_each_unknown(self):
    self.assertEqual(solve("ohms_law", [g("I", 2, "A"), g("R", 3, "Ω")]), ("V", 6.0, "V"))
    sym, v, unit = solve("kinetic_energy", [g("KE", 50, "J"), g("m", 4, "kg")]); self.assertAlmostEqual(v, 5.0); self.assertEqual(unit, "m/s")
    self.assertAlmostEqual(solve("ideal_gas", [g("V", 22.4, "L"), g("n", 1, "mol"), g("T", 273, "K")])[1], 1.0, places=2)
def test_wrong_unit_and_shape(self):
    with self.assertRaisesRegex(ValueError, "P must be in atm, got kPa"): solve("ideal_gas", [g("P", 101, "kPa"), g("n", 1, "mol"), g("T", 273, "K")])
    with self.assertRaisesRegex(ValueError, "needs all but one"): solve("ohms_law", [g("I", 2, "A")])
    with self.assertRaisesRegex(ValueError, "divide by zero"): solve("ohms_law", [g("V", 6, "V"), g("I", 0, "A")])
def test_equation_claim_goes_through_check_beat(self):
    with self.assertRaisesRegex(ValueError, "claimed V 5 V, computed 6 V"):
        check_beat(0, {"segment": "walkthrough", "narration": "That gives five volts.",
                       "visual": {"primitive": "equation", "params": {"formula": "ohms_law", "given": [g("I", 2, "A"), g("R", 3, "Ω")], "claimed": 5}}})
def test_compare_row_width(self):
    with self.assertRaisesRegex(ValueError, "row 0 has 1 cells for 2 columns"): validate_visual(compare_with_short_row)
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_formulas -v`.
- [ ] **Step 3: Implement `formulas.py`** (one explicit solver per symbol per formula, no symbolic algebra), **then follow the recipe for all three primitives**.
- [ ] **Step 4: Run the full worker suite locally, then `test_render_stem` in Docker.** Expected: `OK` from both.
- [ ] **Step 5: Commit:** `feat(worker): term_card, compare and worked-solution equations`

### Task 7: `plot`

**Files:**
- Create: `worker/curves.py`
- Modify: the recipe files
- Test: `worker/tests/test_curves.py`

**Interfaces:**
- Produces:
  - `FAMILIES: dict[str, tuple[tuple[str, ...], Callable]]`: family → (coefficient names, numpy function)
  - `value_at(curve: dict, x: float) -> float`: `nan` when the value isn't finite. Point markers use it.
  - `sample(curve: dict, x_min: float, x_max: float, n: int = 200, log_x: bool = False) -> list[tuple[float, float]]`
  - `best_fit(points: list[list[float]]) -> tuple[float, float]`: `(m, b)`
  - `check_plot(params: dict) -> None`

Families and coefficients:

| family | coefficients | formula |
|---|---|---|
| `linear` | m, b | m·x + b |
| `quadratic` | a, b, c | a·x² + b·x + c |
| `power` | a, n | a·xⁿ |
| `exponential` | a, k | a·e^(k·x) |
| `logistic` | K, r, x0 | K / (1 + e^(−r·(x − x0))) |
| `sine` | A, k, phase, offset | A·sin(k·x + phase) + offset |
| `inverse` | a | a / x |
| `gaussian` | a, mu, sigma | a·e^(−(x−mu)²/(2·sigma²)) |
| `michaelis_menten` | vmax, km | vmax·x / (km + x) |

`|coef| ≤ 1e6`. `sigma > 0`, and `km ≥ 0`.

Params:
- `x`, `y`: `{label ≤24, unit? ≤10, min, max, scale: linear|log}`
- `curves`: 1–3 of either `{family, coef: {name: number}, label? ≤20}` or `{family: "points", points: 2–12 × [x, y], fit?: bool, label?}`
- `markers?`: ≤3 × `{kind: point|vline|hline|area, x?, y?, from?, to?, curve?: int, label? ≤20}`

Check errors:
- `"plot: {axis} min must be below max"`
- `"plot: log {axis} axis needs min > 0"`
- `"plot: curve {i} ({family}) needs {names}"`: missing or extra coefficients
- `"plot: curve {i} never shows inside the y axis ({min}–{max})"`: fewer than 20% of finite samples fall in range
- `"plot: point {j} of curve {i} is outside the axes"`
- `"plot: marker {k} is outside the x axis"`
- `"plot: marker {k} points at curve {c}, which doesn't exist"`

Samples that are non-finite or come from overflow are dropped (`np.errstate(all="ignore")`), never raised.

Draw:
- `Axes(include_numbers=False, tips=False)`.
- Tick labels are `text()` at min, mid and max on each axis.
- Log axes plot `log10` of the value and label the ticks with the original values.
- Each curve is one `VMobject` through its samples. It's split into separate pieces wherever there's a gap, for example at an asymptote, and clipped to the axes.
- A point marker's y comes from its curve (default 0). An area marker fills between the curve and the x axis.

- [ ] **Step 1: Write the failing tests**

```python
def test_sampling_and_fit(self):
    mm = {"family": "michaelis_menten", "coef": {"vmax": 10, "km": 2}}
    self.assertAlmostEqual(value_at(mm, 2), 5.0); self.assertEqual(len(sample(mm, 0, 20)), 200)
    self.assertEqual(tuple(round(v, 6) for v in best_fit([[0, 1], [1, 3], [2, 5]])), (2.0, 1.0))
def test_asymptote_and_overflow_do_not_raise(self):
    pts = sample({"family": "inverse", "coef": {"a": 1}}, -2, 2); self.assertTrue(all(math.isfinite(y) for _, y in pts))
    sample({"family": "exponential", "coef": {"a": 1, "k": 900}}, 0, 10)
def test_invisible_curve_and_bad_axes(self):
    with self.assertRaisesRegex(ValueError, "never shows inside the y axis"): check_plot(plot(curve={"family": "linear", "coef": {"m": 0, "b": 500}}, y=(0, 10)))
    with self.assertRaisesRegex(ValueError, "log x axis needs min > 0"): check_plot(plot(x=(0, 10), x_scale="log"))
    with self.assertRaisesRegex(ValueError, r"needs K, r, x0"): check_plot(plot(curve={"family": "logistic", "coef": {"K": 1}}))
```

`plot(...)` is a small param builder defined in the test file.

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_curves -v`.
- [ ] **Step 3: Implement `curves.py`, then follow the recipe.** The check calls `check_plot` and returns `None`, because `plot` has no claim in batch 1. The example is a logistic population curve with a `vline` at x0 labelled "fastest growth". Menus: core, so every family.
- [ ] **Step 4: Run the full worker suite, then `test_render_stem` in Docker.** Expected: `OK`. Look at the plot frame in the smoke MP4: the labels must be readable and the curve must stay inside the axes.
- [ ] **Step 5: Commit:** `feat(worker): plot primitive with whitelisted curve families`

### Task 8: `flow`

**Files:**
- Create: `worker/flowgraph.py`
- Modify: the recipe files
- Test: `worker/tests/test_flowgraph.py`

**Interfaces:**
- Produces:
  - `check_flow(params: dict) -> None`
  - `layout(params: dict) -> dict[str, tuple[float, float]]`: node centres inside x ∈ [−3.4, 3.4], y ∈ [−2.6, 2.6]

Params:
- `nodes`: 2–8 × `{id ≤12, label ≤28, tier?: 0–3}`
- `edges`: 1–12 × `{from, to, label? ≤16}`
- `layout`: `chain | cycle | branch | tiers`

Rules and errors:
- `"flow: duplicate node id '{id}'"`
- `"flow: edge {k} uses unknown node '{id}'"`
- `"flow: edge {k} loops back to itself"`
- **chain:** the edges form one directed path through every node. Error: `"flow: a chain must be one path through every node"`.
- **cycle:** one directed loop through every node. Error: `"flow: a cycle must be one loop through every node"`.
- **branch:** exactly one root, every other node has exactly one parent, and every node can be reached. Error: `"flow: a branch needs one root and one parent for every other node"`.
- **tiers:** every node has a `tier`. Error: `"flow: node '{id}' needs a tier"`. Any edges are allowed.

Layouts:
- **chain:** top to bottom, because the frame is portrait.
- **cycle:** nodes evenly spaced on a circle, the first node at the top, going clockwise.
- **branch:** the root at the top, and each depth level spread evenly in a row.
- **tiers:** tier 0 at the bottom, so food webs show producers at the base.

Draw: rounded rectangles with wrapped labels, `Arrow`s that stop at the box edges (`buff`), and edge labels at 18 pt in `MUTED`, placed at the arrow's midpoint.

- [ ] **Step 1: Write the failing tests:** one passing and one failing case for each layout rule, plus every error string above, and `test_layout_fits_box` (all centres inside the bounds for 8 nodes in every layout).
- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_flowgraph -v`.
- [ ] **Step 3: Implement `flowgraph.py`, then follow the recipe.** The example is the Krebs cycle simplified to 6 nodes. Menus: core.
- [ ] **Step 4: Run the full suite, then `test_render_stem` in Docker.** Expected: `OK`.
- [ ] **Step 5: Commit:** `feat(worker): flow primitive with chain, cycle, branch and tier layouts`

### Task 9: `reaction`

**Files:**
- Modify: the recipe files
- Test: add a `ReactionTests` class to `worker/tests/test_chem.py`

**Interfaces:**
- Consumes:
  - `chem.parse_formula`, `chem.check_balance`
  - `render_stem.formula`

Params:
- `reactants`, `products`: 1–4 × `{coef: 1–20 integer, formula ≤24, state?: s|l|g|aq}`. A `state` field overrides any state written in the formula; give one or the other, not both.
- `arrow`: `forward | equilibrium`
- `conditions?`: ≤24 characters, drawn above the arrow
- `deltaH?`: `{value, unit: kJ/mol|kJ}`

Check, in order:
1. Every formula parses; prefix errors with `"reaction: "`.
2. A species doesn't give its state both ways: `"reaction: give the state of {formula} once"`.
3. The two sides aren't identical.
4. The equation is balanced: `"reaction: not balanced: {chem message}"`.
5. The coefficients have no common factor above 1: `"reaction: divide every coefficient by {g}"`.

Draw: the coefficient (omitted when it's 1), `formula()`, and the state in `MUTED`, joined by ` + `. The arrow is `→`, or two half-arrows for equilibrium. ΔH goes below in `MUTED`, using the format `ΔH = −286 kJ/mol`. If the row is too wide, wrap the products onto a second line under the arrow instead of shrinking the text below 24 pt.

- [ ] **Step 1: Write the failing tests**

```python
def test_reaction_checks(self):
    validate_visual(rx([(2, "H2"), (1, "O2")], [(2, "H2O")]))
    with self.assertRaisesRegex(ValueError, "not balanced: H is 2 on the left and 4 on the right"): validate_visual(rx([(1, "H2"), (1, "O2")], [(2, "H2O")]))
    with self.assertRaisesRegex(ValueError, "divide every coefficient by 2"): validate_visual(rx([(4, "H2"), (2, "O2")], [(4, "H2O")]))
    with self.assertRaisesRegex(ValueError, "Unknown element"): validate_visual(rx([(1, "Xy")], [(1, "Xy")]))
    validate_visual(rx([(1, "Fe^3+"), (1, "e^-")], [(1, "Fe^2+")]))  # half-reaction with electrons
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_chem -v`.
- [ ] **Step 3: Follow the recipe.** The example is the combustion of methane with ΔH. Menus: chemistry, biology, general.
- [ ] **Step 4: Run the full suite, then `test_render_stem` in Docker.** Expected: `OK`. In the smoke MP4, check that subscripts and charges read correctly.
- [ ] **Step 5: Commit:** `feat(worker): reaction primitive with balance checking`

### Task 10: `free_body`

**Files:**
- Create: `worker/mechanics.py`
- Modify: the recipe files
- Test: `worker/tests/test_mechanics.py`

**Interfaces:**
- Produces:
  - `net_force(forces: list[dict]) -> tuple[float, float]`: magnitude in N, and angle in degrees in [0, 360)
  - `check_free_body(params: dict) -> Derived`: label `"net force"`, unit `"N"`, `inputs` = the force magnitudes

Params:
- `object`: `box | ball | block_on_incline`
- `inclineDeg?`: 5–80, required for `block_on_incline` and not allowed otherwise
- `forces`: 1–5 × `{name: gravity|normal|friction|tension|applied|drag|spring, magnitude: >0 ≤ 100000, angleDeg: 0–360}`. Angles are standard position: 0 = +x, counter-clockwise. The incline rises to the right.
- `showNet?`: bool
- `claimed?`: number

Check, with a 1° tolerance on directions:
- At most one gravity and at most one normal force.
- **Gravity** must be 270°: `"free_body: gravity must point straight down (270°)"`.
- **Normal force** must be 90° on flat ground, or `90 + inclineDeg` on an incline: `"free_body: the normal force must be perpendicular to the surface ({expected}°)"`.
- **Friction** must point along the surface: 0° or 180° flat, `inclineDeg` or `180 + inclineDeg` on an incline. Error: `"free_body: friction must point along the surface"`.

Draw:
- Arrows start at the object's centre. Their length is proportional to magnitude: the largest force is 2.6 units, and none is shorter than 0.35.
- Each arrow has a label like `"{name} {fmt(magnitude)} N"`.
- With `showNet`, the net force is a dashed `ACCENT` arrow with the label `"net {fmt} N"`. If it's below 1e-6, show the text `"net force = 0 (balanced)"` instead.
- The incline is a filled right triangle with the block rotated to sit on it.

- [ ] **Step 1: Write the failing tests**

```python
def test_net_force(self):
    m, a = net_force([f("gravity", 10, 270), f("normal", 10, 90), f("applied", 6, 0), f("friction", 2, 180)])
    self.assertAlmostEqual(m, 4.0); self.assertAlmostEqual(a, 0.0)
def test_direction_rules(self):
    with self.assertRaisesRegex(ValueError, "gravity must point straight down"): check_free_body(fb("box", [f("gravity", 10, 260)]))
    with self.assertRaisesRegex(ValueError, r"perpendicular to the surface \(120°\)"): check_free_body(fb("block_on_incline", [f("normal", 8, 90)], incline=30))
    check_free_body(fb("block_on_incline", [f("gravity", 10, 270), f("normal", 8.66, 120), f("friction", 5, 30)], incline=30))
def test_narration_claim_end_to_end(self):  # Review Focus 1
    check_beat(0, beat_fb("Gravity and the normal force cancel at 10 newtons each, 6 newtons push right, 2 newtons of friction resist, so 4 newtons net.", claimed=4))
    with self.assertRaisesRegex(ValueError, "claimed net force 6 N, computed 4 N"): check_beat(0, beat_fb("So 6 newtons net.", claimed=6))
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_mechanics -v`.
- [ ] **Step 3: Implement `mechanics.py`, then follow the recipe.** The example is a block on a 30° incline with gravity, normal and friction, `showNet`, and `claimed` set. Menus: physics, general.
- [ ] **Step 4: Run the full suite, then `test_render_stem` in Docker.** Expected: `OK`. In the smoke MP4, check that the arrows aren't hidden behind the block and the labels don't overlap.
- [ ] **Step 5: Commit:** `feat(worker): free_body primitive with direction and net-force checks`

### Task 11: `punnett`

**Files:**
- Create: `worker/genetics.py`
- Modify: the recipe files
- Test: `worker/tests/test_genetics.py`

**Interfaces:**
- Produces:
  - `Cross = NamedTuple("Cross", [("rows", list[str]), ("cols", list[str]), ("grid", list[list[str]]), ("ratio", tuple[int, ...]), ("labels", list[str])])`
  - `cross(parent1: str, parent2: str, dominance: str = "complete", x_linked: bool = False) -> Cross`
  - The check returns `{"label": "phenotype ratio", "value": cross.ratio, "unit": None, "inputs": []}`

Params:
- `parent1`, `parent2`: strings
- `dominance?`: `complete | incomplete | codominant`
- `xLinked?`: bool
- `traits?`: `{dominant ≤16, recessive ≤16, blend? ≤16}`
- `claimed?`: a string matching `^\d+(:\d+){1,3}$`. The check turns it into a tuple before comparing.

Genotypes:
- **Autosomal:** one or two genes, each written as a pair of the same letter (`Aa`, `AaBb`). Genes use different letters, and both parents must carry the same genes.
- **X-linked** (one gene): `parent1` is female, like `XAXa`, and `parent2` is male, like `XaY`.
- Canonical form puts the uppercase letter first within each gene. Gametes come in independent-assortment order (`AB, Ab, aB, ab`).

Ratio classes, with zero-count classes dropped and the counts reduced by their gcd:
- **complete, one gene:** dominant, recessive
- **complete, two genes:** A_B_, A_bb, aaB_, aabb
- **incomplete or codominant:** one class per genotype (AA, Aa, aa)
- **X-linked:** female dominant, female recessive, male dominant, male recessive

Errors:
- `"punnett: '{g}' isn't a genotype like Aa or AaBb"`
- `"punnett: parents must carry the same genes"`
- `"punnett: for X-linked crosses parent1 is female like XAXa and parent2 male like XAY"`
- `"punnett: every offspring has the same phenotype, so there's no ratio to claim"`: raised when `claimed` is set and the ratio has one class

Draw: the gametes head the rows and columns, and the grid cells hold genotypes, with dominant-phenotype cells outlined in `ACCENT`. Below the grid goes the ratio line, for example `3 : 1  purple : white`, using `traits` when given. X-linked alleles are drawn as X with a superscript allele using `rich()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_classic_crosses(self):
    self.assertEqual(cross("Aa", "Aa").grid, [["AA", "Aa"], ["Aa", "aa"]]); self.assertEqual(cross("Aa", "Aa").ratio, (3, 1))
    self.assertEqual(cross("Aa", "Aa", "incomplete").ratio, (1, 2, 1))
    self.assertEqual(cross("AaBb", "AaBb").ratio, (9, 3, 3, 1)); self.assertEqual(cross("AaBb", "aabb").ratio, (1, 1, 1, 1))
    self.assertEqual(cross("Aa", "aa").ratio, (1, 1))
def test_x_linked(self):
    c = cross("XAXa", "XaY", x_linked=True); self.assertEqual(c.ratio, (1, 1, 1, 1))
    self.assertEqual(c.labels, ["female dominant", "female recessive", "male dominant", "male recessive"])
def test_errors(self):
    with self.assertRaisesRegex(ValueError, "isn't a genotype"): cross("Abc", "Aa")
    with self.assertRaisesRegex(ValueError, "same genes"): cross("Aa", "Bb")
    with self.assertRaisesRegex(ValueError, "no ratio to claim"): validate_visual(pn("AA", "AA", claimed="1:0"))
def test_ratio_claim_in_narration(self):
    check_beat(0, beat_pn("Aa", "Aa", "Expect three to one, dominant to recessive.", claimed="3:1"))
    with self.assertRaisesRegex(ValueError, "narration says phenotype ratio is 1:1"): check_beat(0, beat_pn("Aa", "Aa", "It's 3:1, not 1:1.", claimed="3:1"))
    check_beat(0, beat_pn("Aa", "Aa", "Genotypes go 1:2:1, but phenotypes go 3:1.", claimed="3:1"))  # different length: not a conflict
```

- [ ] **Step 2: Run them and confirm they fail.** Run `python -m unittest worker.tests.test_genetics -v`.
- [ ] **Step 3: Implement `genetics.py`, then follow the recipe.** The example is a pea-flower cross, `Aa × Aa`, with traits purple/white and `claimed: "3:1"`. Menus: biology, general.
- [ ] **Step 4: Run the full suite, then `test_render_stem` in Docker.** Expected: `OK`.
- [ ] **Step 5: Commit:** `feat(worker): punnett primitive with computed ratios`

### Task 12: Docs and end-to-end verification

**Files:**
- Modify: `README.md` (the primitive contract paragraph near line 85 lists the batch 1 primitives and mentions `shared/subjects.json` and `shared/primitive-examples.json`), and `PLAN.md` (the *Primitives (v1)* line points to the new spec)

- [ ] **Step 1: Rebuild and run every test in Docker.** First `docker compose build backend && docker compose up -d`, then `docker compose exec backend python -m unittest discover -s worker/tests -v`. Expected: `OK`, with no skips in `test_render_stem`.
- [ ] **Step 2: Render the smoke video and look at every new primitive's frame.** Use the command from Task 5, Step 4. Expected: every frame fits and is readable, with no text or arrows overlapping.
- [ ] **Step 3: Make one live reel per family.** Submit through Add Video with real notes for a `BIOL`, a `CHEM` and a `PHYS` course on the dev instance, not production. For each one, record which primitives the model picked, how many script attempts it took (from the job log) and whether any claim check fired. Expected: all three reach draft, and each uses at least one new primitive.
- [ ] **Step 4: Update `README.md` and `PLAN.md`.**
- [ ] **Step 5: Commit:** `docs: STEM primitives batch 1`
