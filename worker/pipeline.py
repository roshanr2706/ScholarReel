import json
import os
from pathlib import Path
import shutil
import sys

from .engine import FADE_SEC, check_sync, validate_spec
from .process import run

ROOT = Path(__file__).resolve().parent.parent
# Every reel plays at the same level (-16 LUFS, the usual phone target), whatever the voice; loudnorm works at 192 kHz,
# so it is resampled back down for AAC.
# aformat names the layout: production's ffmpeg 5.1 can't pick one for the mono voice clips before apad.
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=sample_rates=48000:channel_layouts=mono"


def export_source(spec, timings, beats=None):
    # A fixed wrapper with JSON data, never interpolated Python from the model. Beat classes carry only our own
    # integers (index, last flag).
    payload = json.dumps({"spec": spec, "timings": timings}, ensure_ascii=True)
    source = ("# Render from the ScholarReel project root: python -m manim path/to/this.py Reel\n"
              "import json\nfrom worker.render_spec import BeatScene, SpecScene\n\n"
              f"DATA = json.loads({payload!r})\n\n"
              "class Reel(SpecScene):\n    spec = DATA['spec']\n    timings = DATA['timings']\n")
    order = list(dict.fromkeys(row["beatIndex"] for row in timings))
    for index in beats or []:
        last = bool(order) and index == order[-1]
        source += (f"\n\nclass Beat{int(index)}(BeatScene):\n    spec = DATA['spec']\n    timings = DATA['timings']\n"
                   f"    beat_index = {int(index)}\n    is_last = {last}\n")
    return source


def duration_of(path, stop):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], stop).strip())


def _check_clip(path, expected, stop):
    """A clip goes into the cache only if it is as long as its beat; a bad clip must never be reused."""
    got = duration_of(path, stop)
    if abs(got - expected) > 1.5 / 30:
        raise ValueError(f"Beat clip {path.name} is {got:.3f}s, expected {expected:.3f}s")


def generate(job_input, video_id, data_dir, stage, stop, spec=None):
    from .script import make_script
    from .queue import connect
    from .voice import synthesize
    data_dir = Path(data_dir).resolve()
    work = data_dir / "work" / video_id
    for path in (work, data_dir / "source", data_dir / "media"):
        path.mkdir(parents=True, exist_ok=True)
    stage("scripting")
    from .looks import pick_look
    stored = spec.get("look") if spec else None
    spec = validate_spec(spec, job_input["courseCode"], job_input["hookStyle"], job_input.get("rawNotes", "")) if spec else make_script(job_input)
    spec["look"] = stored or pick_look(spec["series"])
    (work / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    stage("voicing")
    with connect(data_dir) as conn:
        timings = synthesize(spec, job_input["voice"], work, stop, conn=conn, cache_dir=data_dir / "cache" / "audio")
    return render_and_mux(job_input, spec, timings, video_id, data_dir, stage, stop)


def regenerate(job_input, video_id, data_dir, stage, stop):
    """A new version of an existing reel: rewrite only the confirmed beats, then voice and render as usual."""
    from . import fix
    from .queue import connect
    data_dir = Path(data_dir).resolve()
    source = job_input["sourceVideoId"]
    spec_path = data_dir / "work" / source / "spec.json"
    if not spec_path.exists():
        raise ValueError("The original reel's script is missing, so it can't be fixed.")
    stage("scripting")
    original = json.loads(spec_path.read_text(encoding="utf-8"))
    original.setdefault("look", "night")  # reels saved before looks existed were rendered in night
    spec = fix.rewrite_spec(original, job_input["fixes"],
                           course=(job_input.get("courseCode"), job_input.get("courseTitle", "")))
    with connect(data_dir) as db:
        row = db.execute("SELECT metadata FROM videos WHERE id=?", (source,)).fetchone()
    previous = (json.loads(row["metadata"]).get("version") or 1) if row else 1
    metadata = generate(job_input, video_id, data_dir, stage, stop, spec=spec)
    metadata.update(version=previous + 1, replaces=source)
    return metadata


def render_and_mux(job_input, spec, timings, video_id, data_dir, stage, stop):
    data_dir = Path(data_dir).resolve()
    work = data_dir / "work" / video_id
    duration = check_sync(timings)
    (work / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    from .beatcache import beat_key, cached, prune, render_version, store, video_graph
    from .looks import use_look
    order = list(dict.fromkeys(row["beatIndex"] for row in timings))
    source = data_dir / "source" / f"{video_id}.py"
    source.write_text(export_source(spec, timings, order), encoding="utf-8")
    cache_dir = data_dir / "cache" / "beats"
    version = render_version()
    rows_of = {index: [row for row in timings if row["beatIndex"] == index] for index in order}
    keys = {index: beat_key(spec, index, rows_of[index], index == order[-1], version) for index in order}
    misses = [index for index in order if cached(cache_dir, keys[index]) is None]
    stage("rendering")
    if misses:
        run([sys.executable, "-m", "manim", "--renderer=cairo", "--format=mp4", "--fps", "30", "-r", "1080,1920",
             "--disable_caching", "--media_dir", str(work / "render"), str(source), *(f"Beat{i}" for i in misses)],
            stop, cwd=ROOT)
        for index in misses:
            found = [p for p in (work / "render").rglob(f"Beat{index}.mp4") if "partial_movie_files" not in p.parts]
            if len(found) != 1:
                raise ValueError(f"Manim did not produce exactly one clip for beat {index}")
            expected = sum(row["durationSec"] for row in rows_of[index]) + (FADE_SEC if index == order[-1] else 0)
            _check_clip(found[0], expected, stop)
            store(cache_dir, keys[index], found[0])
    stage("muxing")
    # Every concat entry is an internal numeric name in this work directory.
    clips = work / "clips"
    clips.mkdir(exist_ok=True)
    for number, index in enumerate(order):
        shutil.copyfile(cached(cache_dir, keys[index]), clips / f"{number:03}.mp4")
    (work / "clips.txt").write_text("".join(f"file 'clips/{n:03}.mp4'\n" for n in range(len(order))), encoding="utf-8")
    (work / "audio.txt").write_text("".join(f"file '{row['file']}'\n" for row in timings), encoding="utf-8")
    target = data_dir / "media" / f"{video_id}.mp4"
    pending = work / "final.mp4"
    graph = video_graph(duration - FADE_SEC, use_look(spec.get("look")))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "1", "-i", str(work / "clips.txt"),
         "-f", "concat", "-safe", "1", "-i", str(work / "audio.txt"), "-filter_complex", graph,
         "-map", "[v]", "-map", "1:a:0", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-af", f"{LOUDNESS},apad=pad_dur={FADE_SEC}", "-t", str(duration), "-movflags", "+faststart", str(pending)], stop)
    check_sync(timings, duration_of(pending, stop))
    poster = work / "poster.jpg"
    run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(pending), "-frames:v", "1", str(poster)], stop)
    # Same-volume atomic publication; drafts are committed only after both assets exist.
    os.replace(pending, target)
    os.replace(poster, data_dir / "media" / f"{video_id}.jpg")
    beats = []
    for index, beat in enumerate(spec["beats"]):
        rows = [row for row in timings if row["beatIndex"] == index]
        seconds = sum(row["durationSec"] for row in rows)
        beats.append({"segment": beat["segment"], "narration": beat["narration"], "primitive": beat["visual"]["primitive"],
                      "durationSec": seconds, "pacing": seconds / sum(row["audioDurationSec"] for row in rows)})
    metadata = {key: spec[key] for key in ("series", "episode", "total", "title", "hookStyle", "topics")}
    metadata.update(id=video_id, courseCode=job_input["courseCode"], status="draft", likes=0, beats=beats,
                    mediaUrl=f"/media/{video_id}.mp4", posterUrl=f"/media/{video_id}.jpg",
                    sourceUrl=f"/api/videos/{video_id}/source", sayRows=timings, measured=True)
    (work / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    # Keep small audit artifacts and audio; discard Manim's intermediate files and the copied clips.
    shutil.rmtree(work / "render", ignore_errors=True)
    shutil.rmtree(clips, ignore_errors=True)
    prune(cache_dir)
    return metadata
