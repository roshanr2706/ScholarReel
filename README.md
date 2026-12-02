# ScholarReel

Short STEM explainers from study notes. React/Vite UI, Express/SQLite API, and a CPU-only Python worker using DeepSeek → Kokoro-82M → ManimCE → ffmpeg. The UI's existing tabs and review flow use real server state; no simulated jobs or sample reels are loaded.

## Docker deployment

```sh
cp .env.example .env
# Set DEEPSEEK_API_KEY in .env to enable generation.
docker compose up -d --build
docker compose logs -f backend
```

Open `http://localhost:3000`. The container serves both the built frontend and the API on port 3000. It runs as the unprivileged `node` user; tini and the entrypoint stop both the API and worker if either exits. Only one backend replica is supported.

By default Compose binds to `127.0.0.1`. Set `BIND_ADDRESS=0.0.0.0` for access from a trusted LAN, or put an authenticated HTTPS reverse proxy in front. This is the plan's **single-user, no-accounts** release: anyone who can reach the backend can read drafts and operate the library. Publishing means inclusion in this instance's feed, not a separate public website.

Two named volumes persist independently of the container:

| Volume | Contents |
| --- | --- |
| `scholarreel-data` | SQLite/WAL, MP4s, posters, source exports, scene specs, measured timings, sentence WAVs |
| `scholarreel-models` | Hugging Face model/voice downloads and language-model caches |

Recreating or updating the container preserves both. `docker compose down -v` removes them. Back up `/data` with the service stopped for a consistent database and asset snapshot. Deleting a reel removes database access immediately; its disk artifacts are retained for recovery and need periodic housekeeping.

The image includes the English spaCy language package. The first voice job downloads Kokoro weights and voice data. It needs outbound network access and takes longer. Subsequent jobs reuse the model in memory and the downloads on disk. CPU rendering at 1080×1920, 30 fps is intentionally serial. Allow several GB of memory and disk; latency depends on the scene and host. This image uses plain Unicode/Pango equations instead of TeX, so it does not install a TeX distribution.

**Remote voice.** Set `KOKORO_BASE_URL` to an OpenAI-compatible Kokoro server (for example Kokoro-FastAPI on a GPU machine: `http://<gpu-host>:8880/v1`) and the worker sends each sentence to `POST /audio/speech` with `response_format: "wav"` instead of loading Kokoro locally. `KOKORO_API_KEY` is sent as a bearer token if set; `KOKORO_MODEL` defaults to `kokoro`. Returned audio is resampled to 24 kHz mono, and the same timing checks apply. The voice server must offer the `af_heart` and `am_adam` voices. Leave `KOKORO_BASE_URL` empty to keep CPU synthesis. If the server can't be reached, the job fails with that reason. When the server also offers Kokoro-FastAPI's `POST /dev/captioned_speech`, the worker uses it instead to get a time for every spoken word. Those times drive karaoke captions and reveal a visual's parts on the word that names them. A server without that endpoint still works, with evenly spaced reveals and plain captions.

**Looks.** Every reel uses one of four looks: `night`, `paper`, `chalk` or `bold`. The look sets its colours, fonts, caption style and transition. It is picked from the series name, so every episode of a series matches. The model never chooses it.

**Carry-over.** A beat can build on the one before it. With `"carry": "continue"` the same picture stays and changes in place: parts that stay don't move or fade, and new parts appear on the word that names them. With `"stack"` the previous picture moves to a band at the top and the new one goes below, so an equation can stay up while its numbers are used. `"fresh"` clears the screen. The layout check covers what is actually drawn, so a stack too crowded to read is sent back with a hint to use `"fresh"`. A beat's cache key includes the beats it builds on.

**Render cache.** Each beat renders as its own clip, and the clips are joined with the progress bar drawn by ffmpeg. Clips are cached in `/data/cache/beats`, keyed by everything that decides how a beat looks: the render code, Manim version, look, header, visual, sentences and timings. Sentence audio is cached in `/data/cache/audio`. "Regenerate with fixes" re-renders only the beats that changed. Beat clips unused for 30 days are deleted, and that cache is capped at 2 GB.

Without `DEEPSEEK_API_KEY`, browsing, settings and existing videos still work. The Add Video form explains why generation is disabled, and `POST /api/jobs` returns 503. Set `DEEPSEEK_MODEL` to a model available to your account; the model name is configurable. Secrets are runtime environment variables, never frontend build variables.

`GET /healthz` checks the API/database. `GET /readyz` also requires a recent worker heartbeat and is used by Docker's health check. Generation configuration is reported separately from readiness.

**Pronunciation.** Hard terms are spoken through Kokoro's inline phoneme overrides (`[endianness](/ˈɛndiənnəs/)`) or a spelled-out form (`htonl` → "H to N L"); on-screen text keeps the original spelling. For each reel, the worker checks the narration's acronyms, mixed-case and digit terms, and the terms DeepSeek flags. It picks the first match from: the `pronunciations` list in `shared/say-table.json`, earlier results saved in the `pronunciations` SQLite table, Wiktionary's US pronunciation (at most 1 request per second, 5 s timeout), then DeepSeek's suggestion. Misses are saved and retried after 7 days. Lookups never fail a job. To fix a wrong pronunciation for good, add it to the shared list. The Script tab shows the result under "Spoken as".

**Accounts.** Set `ADMIN_USERNAME` and `ADMIN_PASSWORD` in `.env`. In production the server won't start without them. On start it creates that admin account, or resets its password to the one in `.env`. The first time, every reel, like, save and setting from before accounts becomes the admin's. There is no open sign-up. The admin opens **Shelf → Admin tools** to:
- create single-use invite links (valid for 7 days), and 24-hour password-reset links for anyone who forgets
- turn **Can generate** on or off per person; people without it see **Request a reel**, which sends their notes to the admin's Requests list to approve or decline
- disable an account, which signs it out everywhere
- restore removed reels.

Everyone has their own shelf, likes, saves, courses and voice, and can remove only their own reels. Removing only hides a reel; its files stay. Everything except the sign-in and link pages needs a session, video files included. Five failed sign-ins within 15 minutes lock that username from that IP, or the IP itself, for 15 minutes; others can still sign in. Changing `ADMIN_PASSWORD` signs the admin out everywhere. After editing `.env`, run `docker compose down && docker compose up -d`: `docker compose restart` keeps the old values. Wrap values containing `$` in single quotes. Behind a reverse proxy on the LAN (for example Nginx Proxy Manager), the client IP and https come from `X-Forwarded-*`, and the session cookie is marked Secure over https.

**Feedback.** On someone else's posted reel, the thumbs down opens **Report a problem**: wrong fact, confusing, mispronounced or visual, pinned to a sentence (or a moment, for uploaded videos). Reports are public under the reel in **See more → Feedback**, with the reporter's username; like and dislike counts are visible only to the author and the admin. The author can reply, which closes a report. Once enough different people have reported problems (**Admin → Settings**, default 3), the author can **Regenerate with fixes**: one DeepSeek call previews what would change, the author unticks anything they disagree with, and the worker rewrites only the affected beats. Without **Can generate**, this becomes a request for the admin. Posting the new version unlists the old one and moves its likes over. The old link still works and points to the new version. **Admin → Sounds** lists Mispronounced reports: a saved fix (word → how to say it) applies to every reel made afterwards and closes the reports it answers. Reel links (`/?v=<id>`) still need a session.

## Local development

Node 24 is required for `node:sqlite`.

```sh
npm ci
npm run dev:api  # Express on 3000, loads .env when present
npm run dev      # Vite on 5173, proxies /api and /media to Express
```

For generation, run the worker with the same `DATA_DIR` and runtime environment as the API. Docker is the recommended way to install its native dependencies; running only the web dev server does not start a worker.

```sh
python -m worker.worker
```

For a separately hosted frontend, build with `VITE_API_BASE_URL=https://your-backend.example` and set backend `ALLOWED_ORIGINS=https://your-frontend.example`. Origins must match exactly. The single-container same-origin setup requires neither variable. Vite's standalone `preview` command serves only the UI; use `npm start` to serve the built UI together with the API.

## Upload prepared videos

Open **Add Video → Upload MP4**, select a finished video, enter its title and course, then choose **Upload to drafts**. Optional series/episode information is available in the form. Review the result in **Profile → Drafts** and publish it when ready. Repeat for additional videos. Uploads work without a DeepSeek key.

MP4 files may be up to **500 MB** and **30 minutes** long. Vertical videos fit the player best; the importer preserves the original framing and audio. Browser-compatible H.264/AAC streams are copied without re-encoding. Other MP4 codecs are converted to H.264/AAC by the serial background worker. Invalid files fail with an error in the job list. Imported videos have real measured file duration and a poster; generated source and narration timing tables are only available for generated reels.

Uploads and finished media live in the persistent data volume. If using a reverse proxy, its request-body size and transfer timeout must also permit your uploads. The upload endpoint is `POST /api/videos/upload`, using multipart form data with a `video` file, `title` and `courseCode`, and optional `courseTitle`, `series`, `episode`, `total`, `hookStyle` fields.

## CLI pipeline

Run inside the built image (or an environment with `worker/requirements.txt`, CPU PyTorch, ffmpeg, Cairo, Pango, espeak-ng and fonts installed):

```sh
docker compose exec backend python -m worker.cli --spec examples/memory.spec.json --course 'CPSC 213'
# For real scripting, copy or mount a notes file into the container:
docker compose exec backend python -m worker.cli --notes /data/notes.md --course 'CPSC 213' --hook puzzle
# Rebuild a finished reel after renderer changes, reusing the measured audio:
docker compose exec backend python -m worker.cli --rerender <id>
```

The CLI writes MP4, poster, source, spec, WAVs and timings into `/data`. It does not insert a library row; submit through Add Video or `POST /api/jobs` for the draft/publish workflow. Each source export embeds the validated spec and measured timings. Re-render from the project root with `python -m manim /data/source/<id>.py Reel` and the worker dependencies available.

The scene schema in `shared/scene-spec.schema.json` is the primitive contract. No generated code is executed. Vector fields accept bounded matrix coefficients; equations and code blocks are drawn as text.

Primitives cover CS (`byte_row`, `code_block`, `pipeline_grid`, `cache_fsm`), math (`vector_field`) and, since the STEM batch 1 work, bio, chem and physics: `plot`, `flow`, `reaction`, `free_body`, `punnett`, `term_card`, `compare`, and `equation` with worked solutions. Batches 2 and 3 add chemistry (`molecule` via RDKit, `periodic_table`, `orbital_diagram`, `energy_diagram`, `lewis_structure`, `vsepr_shape`, `titration_curve`, `ice_table`, `phase_diagram`), physics (`wave`, `circuit`, `field_lines`, `vector_add`, `projectile`, `collision`, `energy_bars`, `oscillator`, `ray_diagram`), biology (`sequence`, `gel`, `pedigree`, `hardy_weinberg`, `tree`, `membrane_transport`) and core charts (`dimensional_analysis`, `bar_chart`, `scale_bar`, `preset_graph`). `worker/tests/smoke_stills.py` writes one PNG per example per look for a quick visual check. Wherever a visual shows a result (a balanced reaction, a net force, a Punnett ratio, a solved equation), the worker computes it instead of trusting the model. When a visual has a `claimed` value, the narration must state that same number. `shared/subjects.json` maps course-code prefixes to the primitives each course is offered, and `shared/primitive-examples.json` holds one example per primitive. The examples are used in prompts, tests and the smoke render. The design is `docs/superpowers/specs/2026-11-26-stem-primitives-design.md`. `shared/say-table.json` is used by both TypeScript display and Python voice synthesis. Each sentence's measured audio gets a frame-aligned breathing gap; rendering and muxing use those exact durations, with duration, pacing and drift checks before saving a draft.

## Checks

```sh
npm run build
npm run typecheck:server
npm test
python -m unittest discover -s worker/tests -v
# Exercise every primitive in the real renderer, in every look:
docker compose exec backend python -m manim -ql -r 270,480 --disable_caching --media_dir /tmp/primitive-smoke worker/tests/render_smoke.py PrimitiveSmokeNight PrimitiveSmokePaper PrimitiveSmokeChalk PrimitiveSmokeBold CarrySmoke
docker compose exec backend python -m manim -ql -r 270,480 --disable_caching --media_dir /tmp/timeline-smoke worker/tests/timeline_smoke.py TimelineSmoke
```

The API tests cover persistence, validation, queue submission, draft exclusion, publication, range requests, settings, reactions, CORS and hook ordering. Python tests cover schema/content checks, SAY substitutions, synchronization limits, source-export safety and job lease recovery.

To measure script quality against live DeepSeek, run a round over the notes corpus in `scripts/live-notes/` (two to four notes per subject; each starts with a `<!-- CODE | title | hook -->` line). Then hear-check what the passing scripts will say with Kokoro's phonemizer. Anything misread belongs in `worker/speech.py`, with a test:

```sh
python scripts/live-round.py ../rounds/r1 --runs 3            # or --only "phys-*"; needs DEEPSEEK_API_KEY
python scripts/speech-audit.py ../rounds/r1                    # needs KOKORO_BASE_URL
```

For an isolated, end-to-end Docker test without a live DeepSeek key, set a disposable container's `DEEPSEEK_API_KEY=smoke-test` and `DEEPSEEK_BASE_URL=http://127.0.0.1:8765/v1`. Start `scripts/mock-deepseek.py` inside it and submit notes normally. That fixture replaces only the provider's JSON script response. Kokoro downloads/synthesis, Manim, ffmpeg, queue transitions and draft creation all remain real. Never use that fixture configuration for normal generation.

See [PLAN.md](PLAN.md) for the product plan and remaining work.
