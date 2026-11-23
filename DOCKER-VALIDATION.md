# Docker validation — November 16, 2026 (Vancouver)

## Upload verification — November 17, 2026

The updated container also supports **Add Video → Upload MP4** with generation disabled. Verified a prepared 60.734-second H.264/AAC video, conversion of a second MP4 using MPEG-4/ALAC to H.264/AAC, and rejection of invalid MP4 contents. Drafts and media survived container replacement; publication, byte-range playback and deletion passed. The browser file picker uploaded a local MP4 and played its draft at 1080×1920, with no generated-source controls or invented narration timings. Temporary import test rows were removed. Current checks: **8 API tests + 6 Python tests**, all passing.

## Remote voice and production deployment — November 23, 2026

The test deployment (`scrollacademia-codex-test`) and its volumes and image were removed. The app now runs as a long-lived deployment on the same host; access details are in the untracked `DEPLOY.local.md`. It is healthy with worker readiness. Generation stays disabled until a DeepSeek key is set. From inside the container, the worker's remote voice path synthesized a test sentence on a GPU Kokoro-FastAPI server with both `af_heart` and `am_adam` (about 5 s of audio in under 0.5 s each). Checks: 7 API tests + 8 Python tests (2 remote-voice tests need `soundfile`).

Tested over SSH on a private LAN test host (details in the untracked `DEPLOY.local.md`). The isolated Compose project is `scrollacademia-codex-test`, with source in a temporary directory on that host. It uses its own named data/model volumes and maps host `127.0.0.1:33017` to container port 3000. Existing applications were left running.

## Passed

- Production frontend build and frontend/server TypeScript checks.
- 6 API tests: disabled generation without a key, persistent queue submission, input validation, private drafts, explicit publication, byte ranges including invalid ranges, courses/settings, likes/saves/deletion, allowed origins, regeneration and hook ordering.
- 4 Python tests: bounded scene schema/content lint, pronunciation table, duration/pacing/drift validation, safe source export and transactional lease recovery.
- Real Docker build, unprivileged runtime and API/database/worker readiness.
- Actual Manim rendering of all seven primitives, plus a short multi-beat cleanup check.
- Full HTTP job: queued → scripting → voicing → rendering → muxing → draft. The script response came from `scripts/mock-deepseek.py`; Kokoro-82M audio, Manim, ffmpeg and the database workflow were real.
- A generated MP4: H.264 + AAC, 1080×1920, 30 fps, 60.734 seconds, about 2 MB. Thirteen measured sentence clips; expected duration 60.733333 seconds; pacing 1.031–1.101x.
- Draft excluded from feed/search until publication; downloadable source, poster and HTTP 206 media ranges; published reel visible in My Courses.
- Container force-recreation retained the published MP4, settings, selected courses, likes and saves. The final container reports healthy with generation disabled until a real key is configured.
- Browser decoded/played the real 1080×1920 video. Visual inspection exposed lingering objects between beats; animating/removing each visual as a group fixed it. The corrected full video was re-rendered with saved WAVs and timings. Its walkthrough frame was visually checked for clean content, and the closing fade was checked separately.

The first complete job took about 9 minutes 38 seconds on this host, including initial model downloads. This is a background CPU workflow, not an instant generation flow.

## Artifacts

- Remote reel ID: `212b2ebf-b9f4-4098-8d64-18bcab7a3fc3`.
- Local sample: `data/docker-smoke/memory.mp4` (ignored generated output).
- Local measured metadata and inspected frames: `data/docker-smoke/`.
- Remote logs: `build.log`, `primitives.log`, `timeline.log`, `rerender.log` in the test source directory.
- Rebuild without repeating narration: `python -m worker.cli --rerender <reel-uuid>`.

## Remaining

No live DeepSeek key was supplied, so live scripting quality, provider authentication and provider-specific model availability remain unverified. The temporary fixture key/base URL were removed from the final running container. Configure a runtime `DEEPSEEK_API_KEY` and a model available to the account before generating from real notes. The 20–30-reel starter library and scientific/visual content review remain the next product milestone.

This is still the single-user release. The test port binds to loopback; use an authenticated reverse proxy before exposing the instance beyond a trusted environment.
