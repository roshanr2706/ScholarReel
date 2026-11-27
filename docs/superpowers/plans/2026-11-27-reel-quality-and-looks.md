# Reel quality and looks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Four looks, word-synced captions and reveals, a pre-render layout check, and per-beat render caching.

**Architecture:**
- A `looks` module replaces the colour and font constants the renderers read.
- The voice step records word timings from Kokoro.
- A pure `reveal` module turns those timings into appear-times.
- `layout.check_layout` builds the Manim objects without rendering them and runs inside the script and fix retry loops.
- The pipeline renders one Manim scene per beat, reuses cached clips, and draws the progress bar in the final ffmpeg pass.

**Tech Stack:** Python 3.12, Manim 0.19 (Cairo), Kokoro-FastAPI 0.10 `/dev/captioned_speech`, ffmpeg, unittest.

**Spec:** `docs/superpowers/specs/2026-11-27-reel-quality-and-looks-design.md`

## Global Constraints
- Nothing the model writes is executed or interpolated into Python. The exported source stays a fixed wrapper around JSON data.
- No LaTeX. Text uses `Text`/`MarkupText`.
- Frame is 9 × 16 units at 1080 × 1920 and 30 fps. The body area is 7.8 × 6, centred at UP*0.7.
- `check_sync` rules are unchanged: pacing 0.9–1.4×, total 45–80 s, drift ≤ 0.2 s.
- System Python runs the voice and pure tests. The scratch venv (manim 0.19.0) runs render tests:
  `C:/Users/rosha/AppData/Local/Temp/claude/2c939aea9b6d7dff/b4860d5c-e949-43d5-bc74-769ba5e10943/scratchpad/venv/Scripts/python`
- Don't commit `.claude/launch.json` or `docs/superpowers/specs/2026-11-26-study-for-design.md`. Commits carry no attribution lines.
- Work stays on branch `stem-primitives`, and the user merges later.
- Nothing is deployed to can-west-5, and no DeepSeek calls are made, without the user's go-ahead.

## Review Focus
1. **Old reels without `look` or `words`.** Specs and timings saved before this batch must still render (default `night`, even reveals) and regenerate.
2. **Voice server without `captioned_speech`.** A 404 or 422 falls back to `/v1/audio/speech`, and the reel still renders.
3. **Cache poisoning.** A clip must never be reused after the render code, look, durations or words change. The render version hash covers every render source file.
4. **Concat drift.** Per-beat clips concatenated must match the summed timings within one frame, and the last beat's 1.5 s tail must survive.
5. **Layout false positives.** Every shipped example in `shared/primitive-examples.json` must pass the layout check in every look, or real reels will burn retries.

---

### Task 1: Looks

**Files:**
- Create: `worker/looks.py`, `worker/tests/test_looks.py`
- Modify:
  - `worker/render_spec.py`: constants become look reads
  - `worker/render_stem.py`: `WHITE`/`ACCENT`/`MUTED`/`CURVE_COLORS`/`SERIF` become look reads
  - `worker/engine.py`: `validate_spec` drops `look`
  - `shared/scene-spec.schema.json`: optional `look` enum
  - `worker/pipeline.py`: sets `spec["look"]`
  - `Dockerfile`: adds `fonts-comic-neue`
- Test: `worker/tests/test_looks.py`, `worker/tests/test_render_stem.py`

**Interfaces:**
- Produces:
  - `Look`, a frozen dataclass with fields `name`, `bg`, `ink`, `muted`, `accent`, `curves: tuple[str, str, str]`, `track`, `serif`, `sans`, `mono`, `caption: "sentence"|"karaoke"`, `caption_size: int`, `transition: "fade_up"|"slide"|"scale"`
  - `LOOKS: dict[str, Look]`, holding `night`, `paper`, `chalk` and `bold`
  - `pick_look(series: str) -> str`: sha256 of the case-folded, stripped series name, mod 4, in `LOOKS` order
  - `use_look(name: str | None) -> Look`: sets the active look and returns it. `None` or an unknown name gives `night`.
  - `look() -> Look`: the active look
  - `contrast(a: str, b: str) -> float`: the WCAG ratio of two hex colours

- [ ] **Step 1: Write failing tests** in `test_looks.py`:
  - `test_every_look_is_readable`: `contrast(ink, bg) >= 4.5`, `contrast(muted, bg) >= 4.5`, and `contrast(c, bg) >= 3` for the accent and each curve colour.
  - `test_pick_is_stable_per_series`: `pick_look("Forces") == pick_look("  forces ")`, every result is in `LOOKS`, and the 40 series names `f"S{i}"` hit at least 3 distinct looks.
  - `test_unknown_look_falls_back`: `use_look("nope").name == "night"` and `use_look(None).name == "night"`.
  - `test_model_cannot_set_look`: `validate_spec` of the memory example plus `"look": "bold"` returns a spec without `look`.
  - `test_pipeline_adds_look`: in `test_pipeline.py`, `generate` with a stub `make_script` and stubbed voice and render writes `spec.json` whose `look == pick_look(spec["series"])`. An existing `look` is kept.
- [ ] **Step 2: Run** `python -m unittest worker.tests.test_looks worker.tests.test_pipeline`. Expected: an ImportError on `worker.looks`.
- [ ] **Step 3: Implement `worker/looks.py`.** `night` copies today's values. The others are in the spec's table, and exact hexes are the builder's call within the contrast test. `chalk` uses `sans="Comic Neue"` and `bold` uses `sans="DejaVu Sans"` with bold weight via `Text(weight=BOLD)`.
  - **Schema:** add an optional `"look": {"enum": ["night", "paper", "chalk", "bold"]}`.
  - **`validate_spec`:** `spec.pop("look", None)` before schema validation. `generate` sets it after `validate_spec`/`make_script` as `spec.setdefault("look", pick_look(spec["series"]))`. `regenerate`'s spec comes from disk and keeps its look.
  - **Ordering trap:** `generate(spec=...)` re-runs `validate_spec`, so it must re-apply the stored look. Pass it through as `look = spec.get("look")` before validating, then restore it.
- [ ] **Step 4: Run** `python -m unittest worker.tests.test_looks worker.tests.test_pipeline`. Expected: OK.
- [ ] **Step 5: Render refactor.**
  - `render_spec.py` and `render_stem.py` read `look()` at draw time, never at import. Replace every `WHITE`/`ACCENT`/`MUTED`/`CURVE_COLORS[i]`/`SERIF`/`MONO` use with `look().ink` and so on.
  - `config.background_color` is set in `SpecScene.setup` from `use_look(spec.get("look"))`.
  - `text()` uses `look().serif` for `night`/`paper` and `look().sans` for `chalk`/`bold`. Add a `Look.body_font` property.
  - Add a venv test, `test_every_primitive_draws_in_every_look`, in `test_render_stem.py`: loop over `LOOKS` and `EXAMPLES`, and `primitive(visual)` must build without error.
- [ ] **Step 6: Run** `"$VENV" -m unittest worker.tests.test_render_stem` and `python -m unittest discover -s worker/tests`. Expected: both OK.
- [ ] **Step 7: Stills.** Render the term_card, plot, punnett and free_body examples in each look with `scratchpad/tools/stills.sh`. Extend it to take a look name, then view the PNGs. Check readability by eye, and ledger anything off as a ruling.
- [ ] **Step 8: Commit** `feat(worker): four looks picked per series`. Add `RUN apt-get install fonts-comic-neue` next to `fonts-jetbrains-mono` in the Dockerfile.

### Task 2: Word timings and audio cache

**Files:**
- Modify: `worker/voice.py`
- Test: `worker/tests/test_remote_voice.py`, plus a new `worker/tests/test_words.py`

**Interfaces:**
- Produces:
  - `parse_words(timestamps: list[dict]) -> list[dict]`: `[{"word": str, "start": float, "end": float}]`. Entries whose word has no letter or digit are dropped, and times are rounded to 3 decimals.
  - Each timing row from `synthesize` gains a `words` key: a list, which is empty when there are no timings.
  - `audio_cache_key(spoken: str, voice: str, base: str | None) -> str`: sha256 hex.
  - The cache lives in `data_dir/cache/audio/<key>.npz`, holding the float32 audio and the words. `synthesize` gains a `cache_dir: Path | None = None` parameter. `pipeline.generate` passes `data_dir / "cache" / "audio"`.

- [ ] **Step 1: Write failing tests:**
  - `test_parse_words_drops_punctuation`: the recorded 2026-11-27 response below gives 8 words, the first being `{"word": "Two", "start": 0.018, "end": 0.231}`.
    ```json
    [{"word":"Two","start_time":0.018291666666666706,"end_time":0.23079166666666667},{"word":"amps","start_time":0.23079166666666667,"end_time":0.5182916666666667},{"word":"through","start_time":0.5182916666666667,"end_time":0.7057916666666667},{"word":"three","start_time":0.7057916666666667,"end_time":0.9432916666666666},{"word":"ohms","start_time":0.9432916666666666,"end_time":1.2682916666666666},{"word":"gives","start_time":1.2682916666666666,"end_time":1.4932916666666667},{"word":"six","start_time":1.4932916666666667,"end_time":1.7432916666666667},{"word":"volts","start_time":1.7432916666666667,"end_time":2.3432916666666666},{"word":".","start_time":2.3432916666666666,"end_time":2.493291666666667}]
    ```
  - `test_remote_uses_captioned_speech`: the stub server answers `/dev/captioned_speech` with `{"audio": base64(pcm16 of 1 s at 24 kHz), "audio_format": "pcm", "timestamps": [...]}`. Check that the request body has `stream: false` and `response_format: "pcm"`, and that the row carries words.
  - `test_remote_falls_back_without_captions`: the stub returns 404 on `/dev/captioned_speech` and WAV on `/v1/audio/speech`. The row has `words == []` and the audio length is right. The base URL is `.../v1`, so the dev path is the base with its trailing `/v1` removed, plus `/dev/captioned_speech`.
  - `test_audio_cache_hit_skips_the_server`: run `synthesize` twice with the same `cache_dir`. The server sees requests only on the first run, and both runs produce equal rows.
- [ ] **Step 2: Run** `python -m unittest worker.tests.test_words worker.tests.test_remote_voice`. Expected: fails on the missing `parse_words` and captioned path.
- [ ] **Step 3: Implement.**
  - `_remote_audio` returns `(audio, words)`. It tries captioned first, and caches the fact that the endpoint is missing for the process.
  - `_local_audio` returns `(audio, words)`, with words from `result.tokens` (`t.text`, `t.start_ts`, `t.end_ts`) when present, and `[]` otherwise.
  - Probe the token shape once in the venv (`pip install kokoro` is not in the venv; if it isn't installable there, keep the getattr-guarded code and ledger a ruling that local words are unverified).
  - The PCM is decoded as little-endian int16 / 32768.
- [ ] **Step 4: Run** the same tests. Expected: OK. Then run the full system suite. Expected: OK.
- [ ] **Step 5: Live probe** (read-only, LAN voice server, no DeepSeek): one `captioned_speech` call through `_remote_audio`. Check that the audio length matches `end` of the last word within 0.3 s. Ledger the result.
- [ ] **Step 6: Commit** `feat(worker): word timings from Kokoro and a sentence audio cache`

### Task 3: Reveals and karaoke captions

**Files:**
- Create: `worker/reveal.py`, `worker/tests/test_reveal.py`
- Modify: `worker/render_spec.py` (beat playback), `worker/render_stem.py` (parts for flow, free_body, punnett, compare)

**Interfaces:**
- Consumes: the timing rows' `words` (Task 2) and `look().caption` (Task 1)
- Produces:
  - `reveal_times(labels: list[str], rows: list[dict]) -> list[float]`. Each part's appear time is in seconds from the start of the beat.
    - A label matches the first spoken word (across the beat's rows, offset by earlier rows' `durationSec`) equal to the label's first word after `normalize_numbers` and case-folding. The match ignores a trailing "s", so "force" matches "forces".
    - Unmatched labels are spaced evenly through the first row's audio, in order.
    - Times never decrease along the list (`max` with the previous one). All times are ≤ the end of the first row's audio.
  - `parts(name: str, body) -> list[tuple[str, Mobject]] | None`: for the four primitives, the labelled sub-objects in draw order. `draw_*` attaches them as `body.parts = [(label, mobject), ...]`.
  - `karaoke(sentence_words, t)`, a render helper: which word index is active at time t.

- [ ] **Step 1: Write failing tests** in `test_reveal.py`:
  - `test_named_parts_appear_on_their_word`: labels `["Weight", "Normal force"]`, and a row whose words are "The weight pulls down, the normal force pushes up" with known times. The result is the start of "weight", then the start of "normal".
  - `test_unnamed_parts_are_spread_evenly`: 3 labels, no matches, first row audio 3.0 s. The result is `[0.0, 1.0, 2.0]`.
  - `test_no_words_means_even`: rows without `words` (old timings) give the even spacing.
  - `test_times_never_go_backwards`: the second label is named before the first. The result is non-decreasing.
  - `test_later_rows_offset`: a label named only in the second row is clamped to the end of the first row's audio.
- [ ] **Step 2: Run** `python -m unittest worker.tests.test_reveal`. Expected: ImportError.
- [ ] **Step 3: Implement `reveal.py`.** Then, in the renderers, set `body.parts` for flow (step boxes with their arrows), free_body (arrow + label), punnett (cells, after the header row and column) and compare (rows).
  - In `SpecScene` beat playback: when `body.parts` exists, add the rest of the body first, then `FadeIn` each part at its reveal time using `self.wait` gaps. Each part fades in over min(0.3, the gap).
  - Karaoke captions: build the caption once, then recolour the active word's glyphs to `look().accent` at each word start. Map words to glyphs by counting non-space characters per word, because `Text` drops spaces from its submobjects.
- [ ] **Step 4: Venv render test** `test_reveal_beat_renders`: a 2-sentence punnett beat with fake word timings renders at `-ql` through a tiny Scene, and the duration equals the row durations. Run both suites. Expected: OK.
- [ ] **Step 5: Stills.** View frames at 0.2 s and at 90% of a reveal beat in the `chalk` look (karaoke) to confirm the reveal and highlight.
- [ ] **Step 6: Commit** `feat(worker): reveal parts on the word that names them; karaoke captions`

### Task 4: Layout check

**Files:**
- Create: `worker/layout.py`, `worker/tests/test_layout.py`
- Modify: `worker/script.py`, `worker/fix.py` (call it inside the retry loops), `worker/tests/test_prompting.py`, `worker/tests/test_fix.py` (stub it)

**Interfaces:**
- Consumes: `primitive(visual)`, `text()`, `use_look`
- Produces:
  - `check_layout(spec: dict, look_name: str | None = None) -> None`. It raises `ValueError` with the messages below. Manim is imported inside the function.
  - Constants: `INSET = 0.03`, `MIN_LINE = 0.2`, `MIN_CAPTION_SCALE = 0.75`.
  - Messages:
    - `beat {i}: labels "{a}" and "{b}" overlap; shorten them or show fewer`
    - `beat {i}: text "{a}" is too small once the visual fits; use fewer or shorter labels`
    - `beat {i}: the sentence "{first 40 chars}…" is too long for the caption; split it`
  - Captions are measured with the same constructor `SpecScene` uses. Extract `caption_mobject(sentence) -> Mobject` and `fit_body(body) -> float` (the scale applied) into `render_spec.py` so both share them.
  - The script and fix loops call `check_layout(spec, spec.get("look") or pick_look(spec["series"]))` after `validate_spec`. Its `ValueError` feeds the retry like any other.

- [ ] **Step 1: Write failing venv tests** in `test_layout.py`:
  - `test_examples_pass_in_every_look`: every example visual, wrapped in a one-beat spec, passes in all 4 looks (Review Focus 5).
  - `test_overlapping_labels_fail`: a `free_body` with two forces at 0° and 5° and long labels raises "overlap".
  - `test_crowded_visual_fails_small_text`: a `compare` with the schema's maximum rows and columns of maximum-length cells raises "too small", or passes if the schema bounds already prevent it. Find out which; if it passes, ledger a ruling and use a 12-row `code_block` instead.
  - `test_long_sentence_fails_caption`: a 60-word single sentence raises "too long for the caption".
  - System-Python tests: `make_script` and `rewrite_spec` tests patch `worker.script.check_layout`/`worker.fix.check_layout`. Add `test_layout_error_is_retried`: the first check raises, the second passes, and the stub client is called twice.
- [ ] **Step 2: Run** in the venv and in system Python. Expected: ImportError on `worker.layout` in the venv, and on the missing patch target in system Python.
- [ ] **Step 3: Implement.** Collect `Text`/`MarkupText` instances in `body.get_family()`, plus any object whose class name ends in `Text`. Check pairs whose boxes, each shrunk by `INSET`, intersect. Skip pairs where one contains the other, such as a label group. Line height is the text's `height / line_count`, after `fit_body` scaling.
  - Thresholds are tuned until every shipped example passes in every look with margin. Ledger the final numbers.
- [ ] **Step 4: Run** both suites. Expected: OK.
- [ ] **Step 5: Time it.** `check_layout` on the 6-beat `examples/memory.spec.json` must run in under 5 s in the venv. If it's slower, ledger it and cache built bodies per (visual, look) within one call.
- [ ] **Step 6: Commit** `feat(worker): reject crowded beats before rendering`

### Task 5: Per-beat render and cache

**Files:**
- Create: `worker/beatcache.py`, `worker/tests/test_beatcache.py`
- Modify:
  - `worker/render_spec.py`: `BeatScene`, plus `SpecScene` kept for the downloadable source
  - `worker/pipeline.py`: `export_source`, `render_and_mux`
  - `worker/tests/test_pipeline.py`

**Interfaces:**
- Consumes: looks (Task 1), word rows (Task 2), reveals (Task 3)
- Produces:
  - `render_version() -> str`: sha256 of the bytes of `render_spec.py`, `render_stem.py`, `looks.py`, `reveal.py`, `chem.py`, `curves.py`, `flowgraph.py`, `mechanics.py`, `genetics.py`, `formulas.py` and `numbers.py`, sorted by name.
  - `beat_key(spec, beat_index, rows, is_last) -> str`: sha256 of canonical JSON (`sort_keys=True`) of:
    - `render_version()` and `look`
    - `series`, `episode`, `total`, `title`
    - the beat's `segment` and `visual`
    - each row's `sentence`, `durationSec` and `words`
    - `is_last`
  - `cached(cache_dir, key) -> Path | None`. It touches the file's mtime on a hit.
  - `store(cache_dir, key, clip: Path) -> Path`, an atomic `os.replace`.
  - `prune(cache_dir, max_age_days=30, max_bytes=2 * 1024**3, now=None) -> list[Path]`: deletes files older than the max age, then the oldest until the cache is under the byte cap.
  - `progress_filter(duration, look) -> str`: the ffmpeg `-filter_complex` fragment. Track left 84 px, width 912 px, y 1862 px, height 8 px. The bar is overlaid as `x='84-912+912*t/{duration}'` with `eval=frame`, then a `drawbox` in `look.bg` covers x 0–84 in the bar band.
  - `BeatScene`: class attributes `spec`, `beat_index`, `rows`, `is_last`. It draws the header, track and that beat only. With `is_last` it ends with `self.wait(FADE_SEC)` instead of a FadeOut.
  - `export_source(spec, timings, beats: list[int] | None = None)`: it emits `Reel(SpecScene)` (unchanged, for the download) plus `Beat{i}(BeatScene)` for each listed index, all from the same JSON payload.

- [ ] **Step 1: Write failing tests** in `test_beatcache.py` (system Python):
  - `test_key_is_stable_and_sensitive`: the same inputs give the same key. Changing the visual, look, a `durationSec`, a word time, `is_last` or the title each changes it.
  - `test_render_version_changes_with_code`: patch the file list to a temp file, and editing it changes the version.
  - `test_cached_and_store`: a store, then a hit. The hit updates the mtime.
  - `test_prune_age_then_size`: 4 files with set mtimes and sizes give the expected deletions in order.
  - `test_progress_filter`: for duration 60 and the `night` look, the string contains `x='84-912+912*t/60'`, `eval=frame` and `0x080B10`.
  - In `test_pipeline.py`, `test_regenerate_renders_only_changed_beats`: stub `run` to record manim calls and fake clip files. A first render lists `Beat0`…`Beat5`. A second render with beat 2's visual changed lists only `Beat2`.
- [ ] **Step 2: Run** `python -m unittest worker.tests.test_beatcache worker.tests.test_pipeline`. Expected: ImportError, and then a failure.
- [ ] **Step 3: Implement `render_and_mux`:**
  1. Compute keys, then collect hits and misses.
  2. One `manim` call for the misses (`Beat{i}` scene names, `-o` per scene). Store each clip.
  3. Write `clips.txt` for the concat demuxer.
  4. Run one ffmpeg pass: concat the clips, overlay the progress bar, fade, mix in the audio.
  5. Run `check_sync` against the concatenated duration and the final output as today.
  6. Prune the cache last.
  7. Keep `Reel` in the exported source so the download still renders end to end.
- [ ] **Step 4: Venv render test** `test_beat_clips_concat_to_timings`: render a 3-beat spec (stub timings at 2 s, 2 s and 3 s, last beat +1.5 s tail) at `-ql` through `render_and_mux` with the real ffmpeg. Check a final duration of 8.5 s ± 1 frame, then run it again and confirm zero manim calls. Run both suites. Expected: OK.
- [ ] **Step 5: Time it.** Render the memory example fully, then again with one beat's visual changed. Ledger both wall times.
- [ ] **Step 6: Commit** `feat(worker): render each beat once and reuse it when regenerating`

### Task 6: Docs and full check

**Files:** `README.md`, `PLAN.md`, `worker/tests/render_smoke.py`

- [ ] **Step 1: Smoke render.** `render_smoke.py` gains one scene per look (`PrimitiveSmokeNight` and so on). Render each at `-ql` in the venv. Expected: 4 MP4s.
- [ ] **Step 2: Docs.**
  - README: looks, word timings (and that the voice server needs `/dev/captioned_speech` for them), the cache location and size cap.
  - PLAN.md: the render-speed note.
- [ ] **Step 3: Run** `python -m unittest discover -s worker/tests` and `"$VENV" -m unittest discover -s worker/tests`. Expected: both OK.
- [ ] **Step 4: Commit** `docs: looks, word timing and render cache`
