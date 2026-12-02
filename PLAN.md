# ScholarReel — revised plan (self-hosted)

A vertical (9:16) short-form STEM explainer feed. Every reel is a visual proof (about 60–90 seconds) or systems explainer, rendered by ManimCE, narrated by Kokoro-82M, and scripted by the DeepSeek API.

## Implementation status — November 16, 2026

The UI is mostly complete. Backend implementation now targets one Docker container running the Express API and a serial Python generation worker, with named volumes for SQLite/media and downloaded models. The existing UI now reads real backend state instead of localStorage and simulated job timers. See `README.md` for deployment and local development.

- Implemented: persistent jobs, courses/defaults, likes/saves, search/feed APIs, draft preview/publication/deletion, source export, byte-range media delivery, schema validation, shared SAY substitutions, DeepSeek script adapter, Kokoro synthesis, fixed Manim primitives, measured synchronization, mux/posters, worker leases/recovery and container health checks.
- Rendering adaptation: the earlier plan referenced `explainer-videos/source/`, `common.py` and `kit.py`, which are absent from this project. `worker/render_spec.py` provides the fixed renderer locally instead. Equations use plain Unicode text; vector fields use bounded matrix parameters. Generated Python is a fixed wrapper containing JSON data.
- Validation passed: frontend/server type checks, 6 API tests, 4 Python tests, Docker build/health checks on a private LAN test host, all 7 primitives, a complete 60.734-second narrated reel, byte ranges and draft/publication behavior, and data survival across container replacement. Visual inspection caught and fixed scene cleanup between beats; the corrected video was re-rendered from saved audio. The DeepSeek response used a fixture; a live provider call remains unverified. See `DOCKER-VALIDATION.md`.
- Next: configure a real DeepSeek key, review generated content for scientific/visual quality, then build the 20–30-reel starter library.

## Prepared-video uploads — November 17, 2026

Add Video now has an **Upload MP4** option alongside note generation. Uploaded files stream to the persistent data volume, then the same worker validates them, copies compatible H.264/AAC streams or converts other MP4 codecs, creates a poster and registers a draft. Uploads need no DeepSeek key and preserve the finished video/audio. Limits: 500 MB per file and 30 minutes; optional series, episode and opening-hook metadata. Imported reels use their measured media duration and do not claim to have generated source or sentence timings.

The upload flow was tested through the browser and Docker, including invalid files, codec conversion, draft publication, byte ranges and persistence across container replacement. Current checks: 8 API tests and 6 Python tests.

## What changed from the first plan

| First plan | Now |
|---|---|
| Two renderers: MP4s plus live in-browser "ManimCE primitives" | One renderer: real Manim on the server. Every reel is an MP4. |
| Gemini for scripts, Gemini/Kokoro/browser TTS | DeepSeek API for scripts, Kokoro-82M only for voice |
| "Deterministic local parser" fallback | Removed. No API key means generation is disabled with a clear error. |
| Generated reel launches immediately in the FYP | Generation is a background job; the reel lands as a draft for review |
| LLM output drives generated Python | LLM emits a validated JSON scene spec; no LLM-written code is ever executed |
| Messages, comments, share-to-classmate, seeded classmates | Cut until there are real accounts |
| 3D molecule viewer and Bohr simulator under "Add Video" | Cut from v1 (see Later) |
| Regex strips course jargon from text | Rule lives in the prompt; regex is a check that fails the job |
| Hook style rotated at generation time only | Also enforced as a feed-ordering rule |
| Generated reels visible to everyone | Private by default; publishing is an explicit action |

## 1. Format standard (unchanged)

- **Canvas:** 1080×1920, `frame_width = 9.0`, `frame_height = 16.0`, 30 fps, background `#080B10`.
- **Type:** Computer Modern serif for series labels, titles and callouts; JetBrains Mono for instructions, addresses, registers and stage badges.
- **Header:** muted `SERIES ep / total`, white serif title, thin cyan/slate rule.
- **Progress bar:** fixed at `y = -7.55`, fills in `#38BDF8` across the episode.
- **Ending:** mandatory 1.5 s fade to black.
- **Generic-content rule:** reels are indexed by course code, but narration and visuals never mention course codes, lecture or slide numbers, exams or professor names.
- **Hooks:** one of `problem`, `puzzle`, `question`, `analogy`, `surprising_number`.

## 2. Architecture

```
Browser (React + Vite)
   |  REST
Docker backend container
Express API (TypeScript)  ----  SQLite  (videos, jobs, courses, saves)
   |  jobs table
Python worker  ->  DeepSeek API  ->  scene spec (JSON)
               ->  Kokoro-82M    ->  audio/<vid>/<segment>/<NN>.wav
               ->  ManimCE       ->  silent video
               ->  ffmpeg        ->  media/<vid>.mp4 + poster.jpg
```

- **API server** serves the built UI, metadata and MP4s with range requests. API and worker share the SQLite file; only the worker executes generation stages. `DEEPSEEK_API_KEY` is a runtime secret and never reaches the browser.
- **Worker** is a single Python process that polls the `jobs` table. One job at a time is enough for a self-hosted box; no Redis needed.
- **Storage** uses Docker named volumes at `/data` (SQLite and generated artifacts) and `/models` (download cache). Container replacement preserves both. No GPU is required; Kokoro and Manim both run on CPU.
- **Lifecycle:** one backend replica, one worker, WAL/busy-timeout SQLite access, atomic job claims, renewed leases, stale-job recovery, bounded interruption retries, graceful shutdown, API/database liveness and worker-heartbeat readiness.
- **Hosting:** port 3000 on `0.0.0.0` inside the container, mapped to loopback by default on the host. Same-origin UI/API is the default; a separate frontend can use `VITE_API_BASE_URL` plus an exact `ALLOWED_ORIGINS` list. Public hosting requires access control in front of this single-user app.
- **Single user for v1.** No accounts. Likes and saves are rows in SQLite.

## 3. Generation pipeline

Each job moves through these states, shown in the UI: `queued → scripting → voicing → rendering → muxing → draft` (or `failed` with the reason).

### 3.1 Script: DeepSeek → scene spec
- DeepSeek's API is OpenAI-compatible, so the worker uses the standard OpenAI client with a custom base URL. Model name comes from `DEEPSEEK_MODEL` so it can change without a code edit.
- Request uses JSON output mode. The response is validated against the scene-spec schema; on failure the worker retries with the validation errors appended, up to 3 times, then fails the job.
- Prompt inputs: course code and title, raw notes, the hook style to use, the primitive catalogue with parameter schemas, and the generic-content rule.

Scene spec shape:

```json
{
  "series": "Pipelining", "episode": 1, "total": 10,
  "title": "Pipelining", "hookStyle": "puzzle",
  "beats": [
    {
      "segment": "hook | concept | walkthrough | takeaway",
      "narration": "One or more sentences.",
      "visual": { "primitive": "pipeline_grid", "params": { } }
    }
  ]
}
```

- **Primitives (v1):** `byte_row`, `code_block`, `pipeline_grid`, `cache_fsm`, `vector_field`, plus `title_card` and `equation` as general fallbacks. The bio, chem and physics primitives are designed in `docs/superpowers/specs/2026-11-26-stem-primitives-design.md`; batch 1 (`plot`, `flow`, `reaction`, `free_body`, `punnett`, `term_card`, `compare`, worked `equation`) is built. Batches 2 and 3 (28 more primitives, every one except `bio_diagram`) are built per `docs/superpowers/plans/2026-12-02-stem-primitives-batch-2-3.md`.
- **Carry-over:** each beat may set `carry`. `continue` keeps the same picture and changes it in place (carried parts move, never fade back in), `stack` moves the previous picture to a top band and puts the new one below, and `fresh` clears the screen. A missing `carry` continues an identical visual and is otherwise fresh. The design is `docs/superpowers/specs/2026-11-27-carry-over-visuals-design.md`.
- The LLM only chooses a primitive and fills its parameters. A fixed, hand-written `worker/render_spec.py` draws validated data with Manim. Nothing the model writes is executed.

### 3.2 Checks before spending render time
- **Generic-content lint:** regex for course codes, `Lecture N`, `Slide N`, exam words. Any hit fails validation and triggers a retry.
- **Length:** a style guide, not a wall: the prompt aims for 60–90 s (about 150–250 words); only estimates outside 30–120 s are rejected.
- **Params:** every primitive's parameters pass its schema (e.g. hex strings are valid, grid sizes fit the frame).

### 3.3 Voice: Kokoro-82M
- Runs on the worker's CPU by default, or on a separate GPU machine through `KOKORO_BASE_URL` (OpenAI-compatible `/audio/speech`, WAV output).
- `sentences()` splits narration on `.`, `?`, `!`; each sentence becomes one WAV and one animation beat.
- `applySayTable()` runs on each sentence before synthesis (hex literals, registers, instructions, `MESI`, capitalisation fixes). On-screen text keeps the original notation.
- Voices: `af_heart` (default), `am_adam`. Chosen per job, default set in Profile.

### 3.4 Timing from real audio
- Each beat's duration is the measured WAV length plus a fixed breathing gap. Animation run times are scaled to fit.
- `check_sync` stays as a safety net: fail the job if any beat's animation-to-audio ratio leaves 0.9x–1.4x or drift exceeds 0.2 s.

### 3.5 Render and mux
- Manim renders each beat as its own silent clip from the spec and timings. Clips whose beat is unchanged come from the beat cache, so a fix re-renders only the beats it rewrote. ffmpeg joins the clips, draws the progress bar, concatenates the WAVs, muxes, and writes a poster frame. Rendering was about 51 of a reel's 69 seconds. On the development PC, a 58-second example took 71 s to render in full and 26 s with one beat changed.
- Before rendering, `worker/layout.py` builds every beat's objects in the reel's look and rejects overlapping labels, text too small to read, and captions too long to fit. DeepSeek gets that error and retries, like any validation error.
- The deterministic `source/<id>.py` export embeds the spec and measured timings and imports the fixed worker renderer. Re-render it from this project's root with `python -m manim source/<id>.py Reel` and the worker dependencies installed.

### 3.6 Review
- A finished job is a **draft**, visible only in Profile. From there: preview, delete, or publish to the feed. Regeneration was dropped (Nov 23): to redo a reel, delete it and submit the notes again.
- Templated reels will be uneven. The review step and a growing primitive library are how quality is kept up.

## 4. Frontend

Dark theatre frame (`#05070B`) with a 4-tab bottom bar:

```
[ Search ]   [ Add Video ]   [ ▶ FYP ]   [ Profile ]
```

### 4.1 FYP
- Every item is a native `<video>`: tap to pause, mute toggle, progress synced to the element. The next reel is preloaded.
- **Feed switcher** (top-left, outside the frame): `My Courses` | `For You`.
- **Action rail** (beside the frame): up/down chevrons (plus wheel and arrow keys), Like, Save, See More.
- **See More drawer:** other episodes in the series and course; the Beats & SAY table (sentence, phonetic substitution, measured duration, pacing ratio); view/download `source/<id>.py`.
- **Feed ordering rule:** never place two reels with the same hook style back to back; reorder within the candidate list to satisfy it.

### 4.2 Search
- Search by course code with or without spaces, or by topic.
- Course pills with video counts.
- A course or topic with zero reels shows "No explainer reels for `<COURSE>` yet" with a button that opens Add Video pre-filled with that course.

### 4.3 Add Video
- Paste notes or upload `.md` / `.txt`; pick course, voice, and optionally hook style.
- Submitting creates a job and shows its live state. The form stays usable while jobs run.
- **Upload MP4:** import a prepared video with title/course and optional series metadata, then review and publish it from Drafts. This path works independently of AI generation.

### 4.4 Profile
- **Drafts & jobs:** in-progress jobs, failed jobs with reasons, drafts awaiting review.
- **Published:** reels you have published.
- **Saved:** bookmarked reels.
- **Courses & defaults:** toggle current courses (drives `My Courses`), add a course code, set default voice.

## 5. API

| Endpoint | Purpose |
|---|---|
| `GET /api/state` | UI snapshot: videos, jobs, courses, settings, reactions, generation availability |
| `GET /healthz`, `GET /readyz` | API/database liveness and worker readiness |
| `GET /api/feed?scope=mine\|all` | Published reels, hook-adjacency rule applied |
| `GET /api/videos/:id` | Metadata, beats, SAY table, timings |
| `GET /api/videos/:id/source` | Generated `source/<id>.py` |
| `GET /api/search?q=` | Courses and reels |
| `POST /api/jobs` | `{ courseCode, courseTitle, rawNotes, voice, hookStyle? }` → job id |
| `POST /api/videos/upload` | Multipart finished MP4 + title/course → import job → draft |
| `GET /api/jobs/:id` | Job state and failure reason |
| `GET /api/jobs`, `DELETE /api/jobs/:id` | Job list and dismissal of terminal jobs |
| `POST /api/videos/:id/publish` | Draft → feed |
| `DELETE /api/videos/:id` | Remove reel and associated library state |
| `POST /api/videos/:id/like`, `/save` | Toggle |
| `GET/PUT /api/settings` | Courses and default voice |
| `POST /api/courses` | Add/select a normalized course |
| `GET /media/:id.mp4` | Video with range support |

## 6. File map

| Path | Responsibility |
|---|---|
| `server/index.ts`, `server/app.ts` | Express startup, routes, static media |
| `server/db.ts` | SQLite schema and queries |
| `shared/scene-spec.schema.json`, `shared/say-table.json` | Primitive parameter contract and shared pronunciation substitutions |
| `src/lib/engine.ts`, `worker/engine.py` | Display/feed helpers and script/timing validation |
| `server/app.test.ts`, `worker/tests/test_pipeline.py` | API/persistence and worker validation/lease tests |
| `worker/worker.py` | Job loop and state transitions |
| `worker/script.py` | DeepSeek call, validation, retries |
| `worker/voice.py` | SAY table + Kokoro synthesis, WAV durations |
| `worker/render_spec.py` | Fixed primitives and vertical Manim scene |
| `worker/pipeline.py` | Source export, render, ffmpeg concat/mux/poster |
| `server/uploads.ts`, `worker/import_video.py` | Streamed MP4 upload, validation, codec conversion and draft creation |
| `worker/queue.py`, `worker/process.py` | SQLite claims/leases/recovery and cancellable subprocesses |
| `Dockerfile`, `compose.yaml`, `docker/entrypoint.sh` | Container dependencies, persistent volumes and process lifecycle |
| `src/App.tsx` | Tabs and top-level state |
| `src/components/ReelStage.tsx`, `Feed.tsx`, `SeeMoreDrawer.tsx` | `<video>` stage, action rail, See More drawer |
| `src/components/AddVideo.tsx` | Notes form and job status |
| `src/components/Search.tsx`, `Profile.tsx` | As described above |

The SAY table and sentence splitter are needed in both TypeScript (display) and Python (synthesis). Keep the table as one JSON file both sides load, so they cannot drift.

## 7. Build order

1. **CLI pipeline.** `notes.md → scene spec → WAVs → MP4` from the command line, no web app. Done when a pasted set of notes produces a watchable reel end to end.
2. **Content.** Make 20–30 reels across two or three courses, fixing primitives and the prompt as weak spots show up.
3. **Feed.** Player, FYP, search, saves, over those reels.
4. **Add Video in the app.** Job queue, status, drafts, publish.
5. **Later** (below).

## 8. Later

- **Accounts**, then comments and sharing between real users.
- **Publishing to other people.** Uploaded lecture notes are usually the instructor's material, so sharing reels made from them beyond your own instance needs a decision first.
- **Biology and chemistry visuals:** pre-rendered molecular structures as a primitive, rather than an interactive viewer bolted onto Add Video.
- **Local LLM** as an alternative to DeepSeek, behind the same script interface.
