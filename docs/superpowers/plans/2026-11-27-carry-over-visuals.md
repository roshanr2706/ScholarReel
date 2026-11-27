# Carry-over Visuals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let each beat say how it follows the previous one (`continue`, `stack`, `fresh`) so reels build up on screen instead of re-drawing every beat.

**Architecture:** A pure-Python `worker/carry.py` resolves each beat's carry and what is on screen when, and which beats a beat depends on. `render_spec.place_screen` builds and positions the bodies on screen at the end of a beat (bands, anchoring, shared force scale); `play_beat` animates from the previous screen to the new one. Layout check, render cache and the fix flow all read the same carry functions.

**Tech Stack:** Python 3.13, ManimCE (Cairo), unittest. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-11-27-carry-over-visuals-design.md`

## Global Constraints

- Branch `stem-primitives`; never commit `.claude/launch.json` or `docs/superpowers/specs/2026-11-26-study-for-design.md`; no attribution lines in commits.
- Pure-Python tests: `python -m unittest discover -s worker/tests`. Manim tests: `$VENV -m unittest …` where `VENV=C:/Users/rosha/AppData/Local/Temp/claude/2c939aea9b6d7dff/b4860d5c-e949-43d5-bc74-769ba5e10943/scratchpad/venv/Scripts/python`. Both suites green at every commit.
- The beat timeline stays frame-exact (`frames()`, integer frames); every carry transition happens inside the existing intro window (`intro` frames, ≤ 0.5 s).
- Old specs with no `carry` keep rendering; `carry` on beat 0 is ignored, never an error.
- Model-facing copy is in Task 6 verbatim.

## Review Focus

1. Two `stack` beats in a row: the oldest picture leaves, the previous current moves to the top, the new one goes below (Task 1 `test_stack_rolls`, Task 3 `test_second_stack_replaces_top`).
2. A `continue` beat whose new content no longer fits at the inherited scale: it refits rather than overflowing (Task 3 `test_continue_refits_when_too_big`).
3. Duplicate part labels (two "Aa" cells, two "applied" forces) pair in order of appearance (Task 4 `test_duplicate_labels_pair_in_order`).
4. `continue` on a primitive with no parts (byte_row highlight moving, code_block line moving): the whole body morphs, nothing crashes, nothing re-fades (Task 4 `test_partless_continue_morphs`).
5. The downloadable whole-reel scene (`SpecScene`) shows the same carry-over as the per-beat clips (Task 4 `test_spec_scene_keeps_carried_body`).

---

### Task 1: Carry resolution, screen state, dependencies, validation

**Files:**
- Create: `worker/carry.py`
- Modify: `shared/scene-spec.schema.json` (beat properties), `worker/engine.py` (`validate_spec` problems list)
- Test: `worker/tests/test_carry.py`

**Interfaces:**
- Produces (all pure Python, beat indexes not mobjects):
  - `CARRIES = ("continue", "stack", "fresh")`
  - `resolve_carry(spec) -> list[str]` — one resolved carry per beat. Beat 0 → `"fresh"`. Missing → `"continue"` if `visual == previous visual` (deep equality) else `"fresh"`.
  - `screen_at(spec, index) -> tuple[int | None, int]` — `(top, current)` beat indexes on screen during beat `index`.
  - `screen_before(spec, index) -> tuple[int | None, int | None]` — `(None, None)` for 0, else `screen_at(spec, index - 1)`.
  - `chain(spec, index) -> list[int]` — the run of beats joined by `continue` that contains `index` (from the beat that started it to the last beat that continues it).
  - `depends_on(spec, index) -> list[int]` — sorted beats whose visual or carry change how `index` looks: `chain(index)` plus, if a top is on screen, `chain(top)`.
  - `carry_problems(spec) -> list[str]` — validation messages.

- [ ] **Step 1: Write the failing tests** in `worker/tests/test_carry.py`, with a helper `spec_of(*beats)` taking `(primitive, params, carry_or_None)`:

```python
def test_missing_carry_continues_only_identical_visuals(self):
    s = spec_of(("plot", P1, None), ("plot", P1, None), ("plot", P2, None))
    self.assertEqual(resolve_carry(s), ["fresh", "continue", "fresh"])

def test_beat_zero_is_always_fresh(self):
    self.assertEqual(resolve_carry(spec_of(("plot", P1, "stack")))[0], "fresh")
    self.assertEqual(carry_problems(spec_of(("plot", P1, "continue"))), [])

def test_stack_rolls(self):  # Review Focus 1
    s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("compare", C, "stack"))
    self.assertEqual(screen_at(s, 1), (0, 1))
    self.assertEqual(screen_at(s, 2), (1, 2))

def test_continue_keeps_top(self):
    s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("plot", P2, "continue"))
    self.assertEqual(screen_at(s, 2), (0, 2))
    self.assertEqual(screen_before(s, 2), (0, 1))

def test_depends_on(self):
    s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("plot", P2, "continue"), ("compare", C, "fresh"))
    self.assertEqual(chain(s, 1), [1, 2])
    self.assertEqual(depends_on(s, 2), [0, 1, 2])
    self.assertEqual(depends_on(s, 3), [3])

def test_continue_needs_same_type(self):
    s = spec_of(("free_body", F, None), ("plot", P1, "continue"))
    self.assertEqual(carry_problems(s), ['beat 1: carry "continue" needs the same visual type as beat 0 '
                                         '(free_body), not plot; use "stack" or "fresh"'])
```

Plus in `test_checks.py`: `validate_spec` on a spec with that bad continue raises `ValueError` containing that message alongside any other problem; a spec with `"carry": "sideways"` fails the schema.

- [ ] **Step 2: Run** `python -m unittest worker.tests.test_carry worker.tests.test_checks` — Expected: FAIL (`No module named 'worker.carry'`).
- [ ] **Step 3: Implement** `worker/carry.py`; add `"carry": {"enum": ["continue", "stack", "fresh"]}` to the beat's `properties` in the schema; in `validate_spec`, extend `problems` with `carry_problems(spec)` (same collected-problems list as beat checks).
- [ ] **Step 4: Run** both suites — Expected: OK.
- [ ] **Step 5: Commit** `feat(worker): carry field, screen state and dependencies`.

### Task 2: Parts for plot and equation

**Files:**
- Modify: `worker/render_stem.py` (`draw_plot`, `draw_equation`)
- Test: `worker/tests/test_render_stem.py`

**Interfaces:**
- Produces: a part stays a 3-tuple `(label, mobject, container)`; `label` is what `reveal_times` matches. Each part mobject gets `mobject.key: str`, the pairing key Task 4 uses (`getattr(mobject, "key", label)`).
  - plot: each labelled curve → `(curve["label"], VGroup(curve lines, label text), group)`, key `"curve:" + label`; each labelled marker → `(marker["label"], VGroup(marker drawing, label text), group)`, key `"marker:" + label`.
  - equation (formula form): each given line → label `""`, key `"given:" + symbol`; each step → label `""`, key `"step:" + text`; result → label `""`, key `"result:" + symbol`. Empty labels make `reveal_times` spread them evenly in order.

- [ ] **Step 1: Write the failing tests:**

```python
def test_plot_has_curve_and_marker_parts(self):
    body = draw_plot(RAMP_PLOT)  # the DeepSeek ramp plot from test_layout
    self.assertEqual([m.key for _, m, _ in body.parts], ["curve:a at 30°", "marker:30°", "marker:3.2 m/s^2"])

def test_equation_lines_are_unnamed_parts(self):
    body = draw_equation(NEWTON)  # m = 5 kg, a = 3.2 m/s^2, steps ["F = m a"]
    self.assertEqual([label for label, _, _ in body.parts], ["", "", "", ""])
    self.assertEqual([m.key for _, m, _ in body.parts], ["given:m", "given:a", "step:F = m a", "result:F"])
```

- [ ] **Step 2: Run** `$VENV -m unittest worker.tests.test_render_stem` — Expected: FAIL (`'VGroup' object has no attribute 'parts'`).
- [ ] **Step 3: Implement** in `draw_plot` / `draw_equation`. The plot's y title placement (which looks at what sits above the axes) must still see marker labels, so compute it before parts are detached (it already runs inside `draw_plot`).
- [ ] **Step 4: Run** both suites; also `$VENV -m unittest worker.tests.test_layout` — Expected: OK (plots and equations in every shipped example still pass).
- [ ] **Step 5: Commit** `feat(worker): plot and equation parts build up as they're spoken`.

### Task 3: Placing the screen (bands, anchoring, shared force scale) and the layout check

**Files:**
- Modify: `worker/render_spec.py` (`primitive`, new `place_screen`, band constants), `worker/render_stem.py` (`draw_free_body`), `worker/layout.py`
- Test: `worker/tests/test_layout.py`, `worker/tests/test_render_stem.py`

**Interfaces:**
- Consumes: Task 1 `resolve_carry`, `screen_at`, `chain`; Task 2 parts.
- Produces:
  - `primitive(visual, biggest=None)`; `draw_free_body(p, biggest=None)` uses `biggest` (when given) instead of the beat's own largest magnitude.
  - `Screen = namedtuple("Screen", "top current")` — fitted bodies with all parts attached (end-of-beat state); `top` may be `None`.
  - `place_screen(spec, index) -> Screen`.
  - Bands (all width `BODY_W` = 7.8): `FULL = (0.7, 6.0)` (centre y, height); `TOP = (2.75, 1.9)`; `LOWER = (-0.35, 3.9)`. These values are a starting point; adjust if the shipped examples fail, and record the final values in the ledger.
- Placement rules:
  - The current body goes in `LOWER` when a top is on screen, else `FULL`; the top body is the previous current, refit into `TOP`.
  - Continue anchoring: for beats after the first in a `chain`, reuse the scale and centre of the chain's previous beat as placed; refit only if the body then exceeds its band.
  - `free_body` beats in one chain all draw with `biggest = max(magnitudes over the whole chain)`.
- `check_layout` checks the texts of both `place_screen(spec, i)` bodies. When the failing text sits in a body placed by `stack` or `continue`, the message starts `beat {i}: stacked under beat {top}, ` or `beat {i}: continuing beat {i-1}, ` and ends `; use "fresh" or shorten it`. Other messages are unchanged.

- [ ] **Step 1: Write the failing tests:**

```python
def test_continue_keeps_carried_parts_in_place(self):
    s = fb_chain(["gravity", "normal"], ["gravity", "normal", "friction"])  # beat 1 continue
    a, b = place_screen(s, 0).current, place_screen(s, 1).current
    for name in ("gravity", "normal"):
        self.assertTrue(np.allclose(part(a, name).get_center(), part(b, name).get_center(), atol=1e-6))

def test_new_big_force_does_not_shrink_old_arrows(self):
    s = fb_chain(["gravity 10"], ["gravity 10", "applied 40"])
    self.assertAlmostEqual(arrow_len(place_screen(s, 0).current, "gravity"),
                           arrow_len(place_screen(s, 1).current, "gravity"), places=6)

def test_continue_refits_when_too_big(self):  # Review Focus 2
    s = spec_of(("compare", rows(2), None), ("compare", rows(8), "continue"))
    body = place_screen(s, 1).current
    self.assertLessEqual(body.height, 6.0 + 1e-6)

def test_stack_puts_previous_on_top(self):
    s = spec_of(("equation", E, None), ("plot", P1, "stack"))
    screen = place_screen(s, 1)
    self.assertGreaterEqual(screen.top.get_bottom()[1], 2.75 - 1.9 / 2 - 1e-6)
    self.assertLessEqual(screen.current.get_top()[1], -0.35 + 3.9 / 2 + 1e-6)

def test_second_stack_replaces_top(self):  # Review Focus 1
    s = spec_of(("equation", E, None), ("plot", P1, "stack"), ("compare", C, "stack"))
    self.assertEqual(texts_of(place_screen(s, 2).top), texts_of(place_screen(s, 1).current))
```

and in `test_layout.py`: `test_stacked_small_text_names_the_carry` — an 8-line code_block stacked under an equation raises `ValueError` matching `^beat 1: stacked under beat 0, .*use "fresh" or shorten it`; `test_examples_pass_in_every_look` still passes.

- [ ] **Step 2: Run** `$VENV -m unittest worker.tests.test_layout worker.tests.test_render_stem` — Expected: FAIL (`cannot import name 'place_screen'`).
- [ ] **Step 3: Implement.** `fit_body` stays for `FULL`; add `fit_into(body, band) -> float` for the other bands.
- [ ] **Step 4: Run** both suites — Expected: OK.
- [ ] **Step 5: Commit** `feat(worker): place carried and stacked visuals; layout checks what is drawn`.

### Task 4: Motion between beats

**Files:**
- Modify: `worker/render_spec.py` (`play_beat`, `BeatScene.construct`, `SpecScene.construct`)
- Test: `worker/tests/test_render_stem.py` (stub-scene tests, like `test_section_names_are_not_drawn`), `worker/tests/test_beat_render.py`

**Interfaces:**
- Consumes: Task 1 `resolve_carry`, `screen_before`; Task 3 `place_screen`, `Screen`.
- Produces: `play_beat(scene, spec, index, rows, advance, shown=None) -> Screen`. `shown` is the `Screen` currently in the scene (`None` = nothing). Returns the `Screen` left in the scene at the end of the beat.
  - `BeatScene`: if `resolve_carry(spec)[i] != "fresh"`, build `place_screen(spec, i - 1)`, add its mobjects instantly, pass it as `shown`.
  - `SpecScene`: pass the previous call's return value as `shown`; stop removing mobjects between beats.
- Motion (all inside the intro window, one animation per mobject):
  - `fresh`: remove `shown` instantly (the clip cut is the clear), then today's entrance; parts reveal on their words.
  - `continue`: pair parts by key (`getattr(m, "key", label)`), duplicates in order of appearance. Paired → `Transform(old, new)`; old-only → `FadeOut`; new-only → hidden, revealed by `reveal_times` over the new-only parts only. The rest of the body → `ReplacementTransform`. A top picture (if any) stays untouched.
  - `stack`: the old current animates to its `place_screen(spec, i).top` position and scale (`Transform` to that placed copy); an old top `FadeOut`; the new current makes the look's entrance; its parts reveal on their words.

- [ ] **Step 1: Write the failing tests** (stub scene records `add`/`remove` and every animation passed to `advance`):

```python
def test_continue_does_not_refade_carried_parts(self):
    s = fb_chain(["gravity", "normal"], ["gravity", "normal", "friction"])
    anims = run_beat(s, 1, shown=place_screen(s, 0))
    self.assertFalse([a for a in anims if isinstance(a, FadeIn) and key_of(a) in ("gravity", "normal")])
    self.assertTrue([a for a in anims if isinstance(a, FadeIn) and key_of(a) == "friction"])

def test_duplicate_labels_pair_in_order(self):  # Review Focus 3
    s = spec_of(("punnett", AA_X_AA, None), ("punnett", AA_X_AA_HIGHLIGHT, "continue"))
    anims = run_beat(s, 1, shown=place_screen(s, 0))
    self.assertFalse([a for a in anims if isinstance(a, (FadeIn, FadeOut))])

def test_partless_continue_morphs(self):  # Review Focus 4
    s = spec_of(("byte_row", BYTES_H0, None), ("byte_row", BYTES_H2, "continue"))
    anims = run_beat(s, 1, shown=place_screen(s, 0))
    self.assertTrue(anims and all(isinstance(a, (Transform, ReplacementTransform)) for a in anims[:1]))
    self.assertFalse([a for a in anims if isinstance(a, FadeIn)])

def test_stack_moves_previous_to_top(self):
    s = spec_of(("equation", E, None), ("plot", P1, "stack"))
    end = run_beat_screen(s, 1, shown=place_screen(s, 0))
    self.assertTrue(np.allclose(end.top.get_center(), place_screen(s, 1).top.get_center(), atol=1e-3))

def test_spec_scene_keeps_carried_body(self):  # Review Focus 5
    # SpecScene with a stub renderer: beat 1 continues beat 0; the mobjects of beat 0's carried parts are never removed.
```

and in `test_beat_render.py`: `test_carry_clips_concat_to_timings` — the existing concat test with beat 1 set to `continue` and beat 2 to `stack`; every clip still has exactly its frames.

- [ ] **Step 2: Run** `$VENV -m unittest worker.tests.test_render_stem worker.tests.test_beat_render` — Expected: FAIL (`play_beat() got an unexpected keyword argument 'shown'` / wrong signature).
- [ ] **Step 3: Implement.** Update every `play_beat` caller (`BeatScene`, `SpecScene`, tests).
- [ ] **Step 4: Run** both suites — Expected: OK. Render a stills sheet of a 4-beat free-body reel (fresh, continue, stack, fresh) in `night` and `paper`, look at it, and record what you saw in the ledger.
- [ ] **Step 5: Commit** `feat(worker): carried visuals move instead of re-fading`.

### Task 5: Render cache and fix flow

**Files:**
- Modify: `worker/beatcache.py` (`beat_key`), `worker/fix.py` (`REWRITE_PROMPT`, merge, layout beats)
- Test: `worker/tests/test_beatcache.py`, `worker/tests/test_fix.py`

**Interfaces:**
- Consumes: Task 1 `resolve_carry`, `depends_on`.
- `beat_key` payload adds `"carry": resolve_carry(spec)[i]` and `"context": [spec["beats"][j]["visual"] for j in depends_on(spec, i) if j != i]` plus each of those beats' resolved carry.
- `rewrite_spec`: each returned beat may include `carry`; when absent the beat keeps its original `carry`. After merging, any untouched beat with explicit `"continue"` whose previous beat's primitive now differs is set to `"fresh"`. Layout is checked on `sorted({j for j in range(n) if set(depends_on(merged, j)) & set(wanted)})`.
- `REWRITE_PROMPT` return shape becomes `{"beats":[{"index":int,"narration":string,"visual":{...},"carry":"continue"|"stack"|"fresh"}]}` with `carry` optional.

- [ ] **Step 1: Write the failing tests:**

```python
def test_key_follows_what_the_beat_builds_on(self):
    # beat 2 continues beat 1: changing beat 1's visual changes beat 2's key; changing beat 0 (fresh, unrelated) doesn't
def test_fresh_key_ignores_previous_beat(self):
def test_untouched_continue_downgrades_when_previous_type_changes(self):
    # spec beats: free_body, free_body(continue); fix rewrites beat 0 into a plot -> merged beat 1 carry == "fresh"
def test_rewrite_keeps_carry_when_model_omits_it(self):
def test_layout_checks_beats_that_build_on_rewritten_ones(self):
    # rewrite beat 1 of [fresh, fresh, continue] -> check_layout called with beats=[1, 2]
```

- [ ] **Step 2: Run** `python -m unittest worker.tests.test_beatcache worker.tests.test_fix` — Expected: FAIL on the new assertions.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both suites — Expected: OK.
- [ ] **Step 5: Commit** `feat(worker): cache and fixes follow carried visuals`.

### Task 6: Prompt, docs, live check

**Files:**
- Modify: `worker/script.py` (system prompt), `README.md`, `PLAN.md`, `worker/tests/render_smoke.py`
- Test: `worker/tests/test_prompting.py`

- [ ] **Step 1: Write the failing test:** in `test_script_prompt_uses_course_menu`, assert the system prompt contains `'"carry"'` and `"Don't start every beat fresh"`.
- [ ] **Step 2: Run** `python -m unittest worker.tests.test_prompting` — Expected: FAIL.
- [ ] **Step 3: Add** this copy to the script system prompt, after `PRIMITIVE_RULES`:

```
Each beat may set "carry" to say how it follows the previous beat. "continue": the beat works on the same picture
(add a force, mark a point, fill the next row, move the highlight); repeat the visual with the change and keep labels
identical for things that stay. "stack": the next beat uses a result from this one (keep the equation up while
plugging in numbers, keep the rule up while an example runs); the previous picture moves to the top. "fresh": a new
idea or a new example. Don't start every beat fresh; most explainers mix all three.
```

Add a `carry` example to the shape example (`make_script`'s `example`): a second beat with the same visual and `"carry": "continue"`. Add a carry smoke scene to `render_smoke.py`. README and PLAN.md: one paragraph each describing `carry`.
- [ ] **Step 4: Run** both suites — Expected: OK. If DeepSeek is reachable (`.env.local`), run `scratchpad/deepseek-run/logged.py` three times and ledger: did it pass validation, which carries it used, and look at a stills sheet of one rendered reel.
- [ ] **Step 5: Commit** `feat(worker): ask for carry-over in scripts; docs`.
