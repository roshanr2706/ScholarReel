# Handoff: launch readiness, STEM batches 2–3, Study For (2026-12-02)

Where everything stands at the end of 2026-12-02, and what to do next, in order. Infra specifics (hosts, paths,
deploy commands) live in the gitignored `DEPLOY.local.md`; this file names them only by role.

## 1. Snapshot

| What | Where | State |
|---|---|---|
| Production | can-west-5, Docker Compose | Runs **`main`** (accounts, invite-only sign-in, admin-granted generation, feedback and fix previews). Three reels there; all still validate under the newer rules. |
| Launch branch | `stem-primitives` (this checkout) | **49 commits ahead of `main`**, head `82f4bda` plus this handoff. Tested and live-measured, **not merged, pushed or deployed**. |
| STEM batches 2–3 | `claude/stem-batch-2-3-ce03f1` (worktree `.claude/worktrees/stem-batch-2-3-ce03f1`) | 18 commits on top of `stem-primitives` (includes `82f4bda`). All 28 primitives built. Not merged. |
| Study For | `claude/study-for-c6c668` (worktree `.claude/worktrees/study-for-c6c668`) | 7 commits, branched one commit before `82f4bda`. Built and browser-checked. Not merged. |

Merge check (dry run with `git merge-tree`): each branch merges into `stem-primitives` with **no conflicts**, and the two
branches change **no file in common** (STEM: 44 files, mostly `worker/`, plus `Dockerfile` and `worker/requirements.txt`;
Study For: 27 files in `server/`, `src/`, `shared/schema.sql`, docs).

## 2. What is done

### 2a. `stem-primitives` (the launch branch)

Built over several sessions (specs and plans in `docs/superpowers/`):
- **14 STEM visual primitives (batch 1):** plot, flow, reaction, free_body, punnett, pipeline_grid, cache_fsm,
  vector_field, extended equation, term_card, compare, byte_row, code_block, title_card. Every number a visual shows is
  computed by the worker, never taken from DeepSeek, and checked against the narration (`worker/checks.py`).
- **Carry-over visuals** (`continue` / `stack` / `fresh`) and **four looks** (night, paper, chalk, bold).
- **Speech normaliser** `worker/speech.py`: units, maths (fractions, ratios, powers, `n-1`, `i++`, Greek), genotypes
  ("big P little p"), the letter A ("9, A thru E"), hex digit by digit in fours, `F_net`/`mu_k` spacing. Captions keep
  the written text; only what Kokoro is sent changes.
- **Repairs that save DeepSeek retries** (`engine._repair` and the pre-schema mend in `validate_spec`), all tested:
  - a right claim on a beat that doesn't say it is dropped; a wrong one still fails;
  - a worked equation whose answer nobody says (now or next beat), or a formula forced onto other maths (AMAT as
    v = v₀ + a·t), shows the model's own working (`_show_working`) instead of an unspoken or meaningless number;
  - shown working must add up (`checks.check_working`: both sides of `=`/`≈` evaluated where they are plain arithmetic);
  - numbers from the source notes or another visual aren't "contradictions" (`validate_spec(..., notes)`);
  - a flow with a fork called a chain becomes a branch; a merge becomes levels (`flowgraph.dag_tiers`);
  - a net force along another force gets its label beside the arrow;
  - subscripts in givens (`v₀`), a carry written inside the visual, givens left without a formula.
- **Prompt:** 170–220 spoken words (max 240), notation counted as spoken.
- **Tools** (see §5): `scripts/live-round.py` + 12-note corpus `scripts/live-notes/`, `scripts/speech-audit.py`.

Latest commits from 2026-12-01/02: `96271ca` speech, `e5239d3` claim drop, `82f4bda` wider testing and its repairs.

### 2b. STEM batches 2–3 (`claude/stem-batch-2-3-ce03f1`)

All 28 primitives from `docs/superpowers/specs/2026-11-26-stem-primitives-design.md` batches 2 and 3, plan at
`docs/superpowers/plans/2026-12-02-stem-primitives-batch-2-3.md` on that branch:
molecule (RDKit), energy_diagram, orbital_diagram, periodic_table, dimensional_analysis, sequence, pedigree, wave,
circuit, vector_add, projectile, titration_curve, ice_table, lewis_structure, vsepr_shape, phase_diagram, ray_diagram,
collision, energy_bars, oscillator, field_lines, gel, tree, membrane_transport, hardy_weinberg, bar_chart, scale_bar,
preset_graph. `bio_diagram` (batch 4) was out of scope.

Departures from the plan, as the session reported them:
- Active transport: the plan's error text was backwards; the check now rejects pumping *down* a gradient.
- ICE tables with solids/liquids on one side: x is unbounded there, so the solver searches outward (CaCO₃ tested).
- Phase diagrams are schematic, not to scale; the real triple/critical/normal points sit on the drawn curves.
- Seven primitives validate input only and offer no numeric claim (tree, membrane_transport, phase_diagram,
  oscillator, and the three charts); VSEPR shapes with two different bond angles drop any claim.
- `ray_diagram` image distance is signed: a virtual image's claimed distance is negative.

New dependency: `rdkit==2025.3.6` in `worker/requirements.txt`, and a `Dockerfile` change. The session left
`engine.py`, `script.py` and `fix.py` untouched.

### 2c. Study For (`claude/study-for-c6c668`)

Design `docs/superpowers/specs/2026-12-02-study-for-design.md` and plan `docs/superpowers/plans/2026-12-02-study-for.md`
on that branch (the old untracked draft `2026-11-26-study-for-design.md` in this checkout is superseded; leave it).
Roshan's answers, 2026-12-02: only the admin fulfils requests; requests must attach notes; past terms match by name +
topic overlap; For You uses co-enrolment, then same department; picking a quiz joins it and Leave removes your
automatic signals; all feed tabs may be hidden (falls back to For You); moderation is admin-only plus 10 new quizzes per
person per day; repeat requests stay separate but group as "N want this", and approving one approves the group.

Built: quizzes (UBC terms, name normalising, near-duplicate "Did you mean…", date by most common vote), crowd tags
(notes/save/card/tag, one vote per person per reel), topics and gaps, past terms, feed tabs (For You, Upcoming Quizzes,
My Courses), quiz cards with spaced repetition, Study page, admin Quizzes section (rename, merge, delete, clear a
person's tags) and grouped requests. Schema changes in `shared/schema.sql`.

## 3. Verification status

| Check | Result |
|---|---|
| `stem-primitives` worker tests | 265 pass (53 skip without Manim); layout tests pass under the Manim venv |
| `stem-primitives` server tests | 63 pass |
| Live DeepSeek, 12 notes × 3 runs (round 6, before the last two repairs) | 35/36 pass, 22/36 first try, 57 attempts (round 5 was 31/36, 19, 61) |
| Speech audit, 608 sentences | Only hex was misread; fixed and re-checked with Kokoro's phonemizer |
| STEM batches branch | 354 Python tests (Manim + RDKit venv) and 63 server tests pass; every primitive passes layout in all four looks; stills inspected |
| Study For branch | 86 server tests pass; every screen checked in the browser pane (Study, quiz, topics, gaps, requests, feed with quiz cards, tagging, hidden feeds, admin rename/merge/delete/clear tags, grouped requests) |
| `npm run typecheck:server` | 2 errors in `server/admin.ts` (lines ~91, ~118, `string \| string[]` into a SQL call). Already on `stem-primitives`; not from these branches |

**Not verified by anyone yet:**
- Nobody has **watched and listened** to a reel end to end since the speech and repair changes. The latest renders
  (bio, chem, CS from 2026-12-01) were checked by one frame plus phonemizer output only.
- The new batch 2–3 primitives have **never been in a live DeepSeek script** (no live round on that branch).
- The last two repairs (flow tree → branch, dropping stray givens) have unit tests but no live round.
- The combined three-way merge hasn't been built or tested as one tree.
- Nothing has run on can-west-5 since 2026-11-27; render time there is unmeasured for the new primitives (last
  measured 69 s per 60 s reel on `main`), and the Docker image with RDKit hasn't been built there.

## 4. Next steps, in order

1. **Merge into `stem-primitives`:** first `refs/heads/claude/stem-batch-2-3-ce03f1`, then
   `refs/heads/claude/study-for-c6c668`. No conflicts expected. Run `npm test`, `npm run build`, and the worker suite
   under the Manim/RDKit venv.
2. **Live round on the merged tree:** `python scripts/live-round.py <out> --runs 3`, then
   `python scripts/speech-audit.py <out>`. Watch for the model misusing the 28 new primitives and for prompt size
   (the menus grow; the spec's risk section suggests a compact schema if prompts get too long). Add notes to
   `scripts/live-notes/` that should pick new primitives (titration, circuits, pedigrees, lenses).
3. **Render and watch** one reel per subject from the merged tree, with sound.
4. **Fix the two `server/admin.ts` type errors** (small; they block a clean typecheck).
5. **Merge `stem-primitives` into `main`, deploy to can-west-5** per `DEPLOY.local.md` (`git archive` + `docker
   compose up -d --build`). The image now needs RDKit (~30–40 MB). The Study For schema migrates on start; back up the
   data volume first. Then render one reel there and time it.
6. **Before opening sign-ups beyond invites:** a real per-day generation limit (today a user is either unlimited or
   off; `can()` in `server/auth.ts` already counts jobs if `generationsPerDay` is a number, but the admin UI only sets
   null or 0).

## 5. Tools and how to run them

- Tests: `npm test`; `python -m unittest discover -s worker/tests` (Manim/RDKit tests skip without the venv). A venv
  with Manim lives in a Claude scratchpad, which a reboot can clear; recreate with `pip install -r worker/requirements.txt`.
- Live round: `python scripts/live-round.py OUT --runs N [--only "phys-*"]`. Needs `DEEPSEEK_API_KEY` etc. in the
  environment (e.g. `set -a; . <(tr -d '\r' < .env.local); set +a` in Git Bash). One process per note because Manim's
  look is process-global. Saves every attempt and error under `OUT/<note>/`.
- Speech audit: `python scripts/speech-audit.py OUT` with `KOKORO_BASE_URL` set. A flag isn't necessarily a bug; read
  the phonemes. Anything misread goes into `worker/speech.py` with a test.
- Render a saved spec: `python -m worker.cli --spec SPEC.json --course "BIOL 121" --output DIR`.
- Corpus notes start with `<!-- COURSE CODE | Course title | hook -->`.

## 6. Known gaps and risks

- **Remaining retry causes** (each costs one DeepSeek round trip, ~30–60 s): DeepSeek dropping a brace mid-JSON;
  labels over schema length limits; some chemistry scripts running long; real chemistry errors (unbalanced
  reactions), which should keep failing.
- **Off-topic working:** when the model picks the wrong formula, the reel now shows its working without an answer,
  which can still be about a neighbouring quantity (e.g. `v = 0 + 3.2 × 1` in a beat about acceleration).
- **New notation** may slip past `speech.py`; rerun the speech audit after every live round.
- **GPU sharing:** Kokoro shares a 6 GB GPU with Chatterbox; starting Chatterbox stops Kokoro and voice jobs fail.
- **Number matching** is by significant figures: "20" matches 16 (one figure). Intended for "about twenty", but test
  values must account for it.
- The physics corpus has three notes; real student notes will still surface new failure shapes.

## 7. House rules (from earlier plans and sessions)

- Never commit `.claude/launch.json` (holds a local demo config) or `docs/superpowers/specs/2026-11-26-study-for-design.md`.
- Never `git commit -a`; commits carry no attribution lines.
- Course codes and "exam", "midterm", "lecture", "professor" must never appear in reel content or quiz cards
  (`validate_spec` rejects them); quiz and tag data is metadata only.
- Worker files use CRLF on disk; scripted edits must keep line endings and must not write control characters
  (a heredoc once wrote `\b` as a backspace into a regex).
- `.env` changes on the server need `docker compose down && up -d`; a restart keeps the old environment.

## 8. Sessions

- Launch fixes and this handoff: the main ScholarReel session on `stem-primitives`.
- STEM batches 2 and 3: Claude Code session `acf49860-3096-4a35-8ad3-b7ed420dbba8`.
- Study For: Claude Code session `b9a23adb-0c9c-48ad-a8cc-0bd998ef5605`.
