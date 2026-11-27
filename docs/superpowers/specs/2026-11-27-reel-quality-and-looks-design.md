# Reel quality, speed and looks: design

Status: approved direction (2026-11-27). Follows [STEM primitives batch 1](2026-11-26-stem-primitives-design.md).

## Why
Batch 1 made the science right. Four problems remain:
- **Crowding.** Overlapping labels and shrunken text are only caught by eye, in stills.
- **Speed.** Rendering is about 51 of the 69 seconds a reel takes. "Regenerate with fixes" rewrites one or two beats but re-renders all of them.
- **Static beats.** A visual appears all at once, then sits there while the sentence plays.
- **One look.** Every reel has the same dark, 3Blue1Brown-style frame.

## Goals
- Reject a crowded beat before rendering, with an error DeepSeek can act on.
- Regenerating a reel re-renders only the beats that changed.
- Visuals reveal their parts on the word that names them.
- Reels come in a few distinct looks, and every look stays readable.

Not goals: a second renderer, AI imagery, or letting the model pick colours or fonts.

## Design

### 1. Layout check
`worker/layout.py` builds every beat's Manim objects without rendering them, using the reel's look, and checks:
- **No two text objects in a body overlap.** Text boxes are shrunk by 0.03 units first, so text that only touches doesn't count. Text inside a shape is fine, since only text against text is checked.
- **Body text stays readable.** After the body is scaled to fit 7.8 × 6, every text line must be at least 0.2 units tall (24 px on the 1080 × 1920 output).
- **Captions fit.** A sentence's caption must not need shrinking below 75% to fit its area.

Errors name the beat and the texts involved: `beat 2: labels "Normal force" and "Weight" overlap; shorten them or show fewer`. The check runs inside the script and fix retry loops, after `validate_spec`, so DeepSeek gets the error and retries. It needs Manim, which the worker image has. Tests on system Python stub it out.

### 2. Per-beat rendering and cache
- **One Manim scene per beat.** Each beat renders as its own scene (`Beat0`, `Beat1`, …). All uncached beats render in one `manim` call to pay startup once, and ffmpeg concatenates the clips.
- **Progress bar moves out of Manim.** A sliding colour strip is overlaid in the final ffmpeg pass (`overlay=x='L-W+W*t/T':eval=frame`, masked at the left margin with the look's background). This has been checked on local ffmpeg. `drawbox` can't do it, because its width can't depend on `t`.
- **Last beat.** It holds for the 1.5 s fade tail instead of fading in Manim. The ffmpeg fade already does the fade.
- **Cache.** Clips are cached in `data/cache/beats/<sha256>.mp4`. The key covers:
  - a render version (the hash of the render source files)
  - the look
  - the header strings
  - the beat's segment and visual
  - its sentences, with their frame-quantised durations and word timings
  - whether it is the last beat
- **Pruning.** Files unused for 30 days are deleted, and the cache is capped at 2 GB, oldest first.
- **Same audio for unchanged beats.** Sentence audio is cached by `(spoken text, voice, voice server)`, so an unchanged beat gets identical audio, identical timings and a cache hit.

### 3. Word timing
**Verified 2026-11-27:** the production voice server (Kokoro-FastAPI 0.10.0) has `POST /dev/captioned_speech`. It returns base64 audio plus `timestamps: [{word, start_time, end_time}]`, including a `"."` entry for punctuation.
- **Remote voice:** request `stream: false` and `response_format: "pcm"`, because the WAV it returns has streaming-size headers. If the endpoint answers 404 or 422, fall back to `/v1/audio/speech` with no words.
- **Local voice:** KPipeline results carry `tokens` with `start_ts`/`end_ts`. This is unverified, so it's probed in the plan, and the fallback is no words.
- Each timing row gets `words: [{word, start, end}]`, measured on the spoken text, with punctuation entries dropped.

**Using the timings:**
- **Captions.** The look decides the style: the whole sentence (today), or karaoke, where the spoken word lights up in the accent.
- **Reveals.** `flow` steps, `free_body` arrows, `punnett` cells and `compare` rows appear one by one.
  - A part appears at the first spoken word that matches its label (case-folded, numbers normalised).
  - Parts nobody names are spaced evenly through the beat's first sentence.
  - Without word timings, every part is spaced evenly.
  - All parts are visible by the time the first sentence ends, so later sentences show the full visual.

### 4. Looks
`worker/looks.py` defines four looks. Each one sets:
- background, ink, muted and accent colours, a three-colour curve palette, and the track colour
- serif and mono fonts
- caption style (`sentence` or `karaoke`)
- transition (fade up, slide in, scale in)
- header style

| Look | Feel | Colours | Captions | Transition |
|------|------|---------|----------|------------|
| `night` | today's look | #080B10, sky accent | sentence | fade up |
| `paper` | textbook page | warm off-white, dark ink, teal and amber | sentence | slide in |
| `chalk` | chalkboard | deep green board, chalk white, yellow and pink | karaoke | fade up |
| `bold` | short-form, high-contrast | black, large sans, lime and pink | karaoke, large | scale in |

- **Choosing a look.** A reel's look is picked by hashing its series name, so every episode of a series matches. It's stored as an optional `look` in the spec. The model never sets it: `validate_spec` drops any model-written value, and the pipeline then adds the hashed pick. Regeneration keeps the stored look.
- **Readability.** A unit test requires a WCAG contrast of at least 4.5:1 for ink and muted text against the background, and at least 3:1 for accents and curve colours.
- **Primitives.** Render code reads colours and fonts from the active look instead of the `WHITE`/`ACCENT`/`MUTED` constants. The layout check runs with the reel's look, because fonts change text sizes.
- **Fonts.** These come from Debian packages only. `bold` uses DejaVu Sans Bold, which is already installed. `chalk` uses Comic Neue (`fonts-comic-neue`). If that package isn't in bookworm, `chalk` uses DejaVu Sans instead.

## Rollout
One batch, in this order: looks, then word timing, then reveals, then the layout check, then the per-beat cache. The layout check comes after the looks because it measures with the look's fonts. The cache comes last because its key covers everything before it.

## Testing
- **Unit tests:**
  - look contrast
  - hash pick and series stability
  - `look` stripped from model output
  - word-row parsing from a recorded `captioned_speech` response
  - reveal times (named, unnamed, no words)
  - the layout check (overlap, small text, long caption)
  - cache keys (an unchanged beat hits; a changed visual, look or duration misses)
  - prune order
  - the ffmpeg progress-bar filter string
- **Render tests (venv):**
  - each primitive in each look
  - the karaoke caption
  - a reveal
  - per-beat clips concatenated to the same total duration as the timings
- **Smoke stills:** every example in every look, checked by eye once.

## Risks
- **Text measurement drift.** Building Manim objects in the worker adds a few seconds per attempt, and Pango text measurement on Linux may differ slightly from Windows. Thresholds keep a margin.
- **Concat seams.** Concatenating per-beat clips could leave a visible seam or a frame of drift. `check_sync` already fails a drift over 0.2 s, and the render test checks the total duration.
- **Endpoint changes.** `captioned_speech` is a `/dev` endpoint and could change between Kokoro-FastAPI versions. The fallback keeps reels working without word timings.

## Builder's calls
Exact colour values per look, the label-matching rules for reveals, layout thresholds within the stated bounds, how cache files are named and locked, and the clip encoding settings.

## Later
- Authors pick a reel's look in the UI (a `look` column on videos or courses).
- Reveals for more primitives (`plot` curves drawing, `reaction` arrow drawing).
- Text-over-arrow collisions in the layout check.
