# Carry-over visuals: beats that build on the last one

Date: 2026-11-27. Branch: `stem-primitives`. Status: draft for approval.

## Why

Roshan judges ScholarReel against the CPSC 320 reels Claude made by hand
(`C:\Users\rosha\Nextcloud\hermes\courses\CPSC320\reels\reels.py`). Those work because the screen builds up: trucks fill
package by package, the DP table fills cell by cell, the greedy rule shrinks to the top while the example runs below.
ScholarReel instead draws every beat from scratch: `play_beat` removes the last beat's visual and fades the next one in,
so a visual reused across beats fades out and back in, which "looks very bad". He wants variety ("some reels can be
like that, some can be like others") and the design that is best for the student following along.

What helps a student: the thing they were just looking at stays put, so they don't re-read a diagram to find what
changed; the change itself is the motion on screen; a result they still need (an equation, a rule) stays visible
while it is used.

## Goals

- Each beat can say how it follows the previous beat: `continue`, `stack` or `fresh`.
- `continue`: the same picture stays on screen and changes in place. Parts that carry over (matched by label) move to
  their new place; new parts appear on the word that names them; dropped parts fade out; partless changes (a
  highlight moving, a value changing) morph in place.
- `stack`: the previous picture shrinks into a top band and the new picture fills the rest; at most two pictures on
  screen.
- `fresh`: clear the screen and enter the new visual, as today.
- The model chooses, guided by the prompt toward what helps a student, with a mix across the reel.
- Old reels, and scripts that omit the field, keep working.

## Non-goals

- Choreographed motion between unrelated objects (packages flying from a queue into trucks). Later, per visual type.
- Model-written Manim code. Notes are untrusted input; running model-written Python on can-west-5 is out.
- More than two pictures on screen, side-by-side (horizontal) layouts, or any change to the header, captions, voice,
  timing or progress bar.

## Anti-goals (failure even if it technically works)

- Two unrelated diagrams melting into each other because they share a primitive type.
- Text shrunk past readability in the top band.
- A reel that reads like slides with a cross-fade, just with a different fade.
- Validation churn: a carry rule that makes DeepSeek fail more scripts than today.

## Approaches considered

- **A. Renderer infers carry-over** (same primitive → continue, otherwise fresh). No schema change, but no `stack`,
  and the model can't choose, so little variety.
- **B. A `carry` field per beat** (chosen). Small schema change, model chooses, renderer does the motion. Gets most of
  the reference reels' feel at low risk.
- **C. Scenes with step operations** (add / highlight / move / remove). Closest to `reels.py`, but every primitive
  needs every operation, scripts grow, and DeepSeek already needs up to three tries on simpler scripts.

Roshan picked B.

## Design

### Spec

`shared/scene-spec.schema.json`: each beat gains an optional `"carry": "continue" | "stack" | "fresh"`.

When `carry` is missing (old reels, or the model left it out):
- beat 0 → `fresh`;
- a beat whose `visual` is exactly equal to the previous beat's → `continue` (this is the reused-visual case);
- otherwise → `fresh`.

`carry` on beat 0 is ignored (treated as `fresh`), never an error.

### Validation (`validate_spec`, collected with the other problems)

- `continue` needs the same `visual.primitive` as the previous beat:
  `beat 3: carry "continue" needs the same visual type as beat 2 (free_body), not plot; use "stack" or "fresh"`.
- `stack` has no type rule.
- The schema entry is added explicitly (beats have `additionalProperties: false`).
- Layout (`check_layout`) checks every beat in the size it is actually drawn (see Layout), and its message names the
  carry when the carry caused the problem, e.g.
  `beat 4: stacked under beat 3, text "…" is too small; use "fresh" or shorten it`.

### Screen state

What is on screen at the start of beat *i* is a pure function of the spec: fold `carry` over beats 0..i-1.
- `fresh`: screen = [current = beat i].
- `continue`: screen keeps its top (if any); current becomes beat i.
- `stack`: the previous current becomes top (an older top leaves); current = beat i.

Call it `screen_before(spec, i)` → `(top_visual | None, current_visual | None)`. Both `BeatScene` (one clip per beat)
and `SpecScene` (whole reel) use it, so a beat clip starts exactly where the previous clip ended.

### Layout bands

Today the body area is 7.8 × 6 units centred at `UP * 0.7`. Two bands when a top picture is present:
- top band: full width, at the top of the body area, as tall as the stacked picture needs to stay readable, capped at
  3.6 units (60% of the body area). Built first as a fixed ~35% band; the live DeepSeek check showed it kept the
  stacked free-body diagram it kept asking for unreadable, so the split became adaptive;
- current band: full width, the rest, with a 0.2 unit gap.
Without a top picture, the current picture uses the whole body area as today. Exact split is the builder's call;
it must pass `check_layout` for the shipped examples in every look.

### Motion at the start of a beat (inside the existing ≤0.5 s intro window)

- `fresh`: the clip starts on a cleared screen and the new visual makes the look's entrance (`_entrance`), exactly as
  today. *(My call: the cut between clips is the clear. A fade-out drawn inside the clip would make every fresh beat
  depend on the previous visual and cost cache hits, for a change nobody asked for.)*
- `continue`: build the new body; pair parts by label with the previous body's parts.
  - Paired parts: `Transform` old → new position/appearance.
  - Old-only parts: fade out.
  - New-only parts: hidden, revealed on their word via `reveal_times` (only new parts get reveal times).
  - The rest of the body (frame, axes, table, block): `ReplacementTransform` old → new. For primitives without parts
    this is the whole body, which gives a smooth morph for a moved highlight or a changed value.
- **Anchoring** *(my call: a student should see only what changed)*. A `continue` beat reuses the previous beat's
  scale and centre, so carried parts stay exactly where they were. It refits (and carried parts glide to their new
  spots) only when the new body no longer fits at that scale. `free_body` arrows in a continue chain use one length
  scale for the whole chain (the biggest magnitude across it), so a new large force doesn't shrink the existing ones.
  `check_layout` checks a continue beat at the scale it is actually drawn.
- `stack`: the previous current picture animates (scale + move) into the top band; any older top fades out; the new
  picture enters in the current band with the look's entrance.

### Parts for build-up

`continue` is only as good as the parts a primitive names. Today: `compare` rows, `flow` nodes, `free_body` forces,
`punnett` cells. Add:
- `plot`: each curve (by its label) and each marker (by its label);
- `equation` (formula form): each given line (by its symbol), each step (by its text), and the result line (by the
  solved symbol).
Labels must be stable between beats for pairing; the prompt says so.

*(My call.)* These parts reveal in every carry mode, not only `continue`. Lines building up as they're spoken is what
`reels.py` does and helps a student follow the working. Plot curves and markers reveal on the word that names them,
like other parts. Equation lines carry a pairing key (symbol, step text, result symbol) but no word label for reveal:
they are spread evenly in order, as unnamed parts already are, so a symbol like "a" never fires on the spoken article
"a". Duplicate labels (two "Aa" cells, two "applied" forces) pair in order of appearance.

### Cache

`beat_key` adds the screen state at the start of the beat (`screen_before(spec, i)`) and the beat's resolved carry.
Changing beat 2's visual therefore re-renders beat 3 if beat 3 continues or stacks on it, and nothing else.

### Fix flow (viewer reports → rewrite)

`rewrite_spec` keeps `carry` on untouched beats. *(My call:)* the rewrite prompt may return `carry` for the beats it
rewrites (when it doesn't, the beat keeps its old carry). If a rewrite makes an untouched beat's `continue` invalid
(the model changed the previous beat's visual type), that untouched beat is downgraded to `fresh` rather than failing
validation: the model was told it can't touch that beat, so every retry would fail the same way. Layout is checked on the rewritten beats plus any beat whose start
screen changed because of them (the next beat when its carry is `continue` or `stack`, and the one after that when it
stacks under a changed top).

### Prompt (DeepSeek)

Add to the script prompt, in student terms:
- `continue` when the beat works on the same picture: add a force, mark a point, fill the next row, move the
  highlight. Repeat the visual with the change; keep labels identical for things that stay.
- `stack` when the next beat uses a result from this one: keep the equation up while plugging in numbers, keep the
  rule up while an example runs.
- `fresh` for a new idea or a new example.
- Don't start every beat fresh; most reels mix all three.

### Success

- Rendered reels have no fade between beats whose visuals are equal.
- A free-body reel can add a force in a `continue` beat and the existing forces don't move or re-fade.
- A `stack` beat shows the previous equation in the top band with readable text (passes the layout check).
- Unchanged beats still come from the render cache.
- Over a handful of DeepSeek runs, most reels use at least one non-fresh carry, and validation failures don't rise.

## Left to the builder

- The exact band split and gap, and the transition durations inside the intro window.
- Whether a stacked top picture is dimmed slightly (default: not dimmed, matching `reels.py`).
- How `Transform` handles a part whose label stays but whose content changes a lot (morph vs fade-swap).
- Test shapes and names.
