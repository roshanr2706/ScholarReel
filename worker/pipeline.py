import json
import os
from pathlib import Path
import shutil
import sys

from .engine import FADE_SEC, check_sync, validate_spec
from .process import run

ROOT = Path(__file__).resolve().parent.parent


def export_source(spec, timings):
    # A fixed wrapper with JSON data, never interpolated Python from the model.
    payload = json.dumps({"spec": spec, "timings": timings}, ensure_ascii=True)
    return ("# Render from the ScholarReel project root: python -m manim path/to/this.py Reel\n"
            "import json\nfrom worker.render_spec import SpecScene\n\n"
            f"DATA = json.loads({payload!r})\n\n"
            "class Reel(SpecScene):\n    spec = DATA['spec']\n    timings = DATA['timings']\n")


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
    spec = validate_spec(spec, job_input["courseCode"], job_input["hookStyle"]) if spec else make_script(job_input)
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
    spec = fix.rewrite_spec(json.loads(spec_path.read_text(encoding="utf-8")), job_input["fixes"],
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
    source = data_dir / "source" / f"{video_id}.py"
    source.write_text(export_source(spec, timings), encoding="utf-8")
    stage("rendering")
    run([sys.executable, "-m", "manim", "--renderer=cairo", "--format=mp4", "--fps", "30", "-r", "1080,1920",
         "--disable_caching", "--media_dir", str(work / "render"), "-o", "silent", str(source), "Reel"], stop, cwd=ROOT)
    silent = list((work / "render").rglob("silent.mp4"))
    if len(silent) != 1:
        raise ValueError("Manim did not produce exactly one silent video")
    rendered_sec = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(silent[0])], stop).strip())
    check_sync(timings, rendered_sec)
    stage("muxing")
    # All concat entries are internal numeric names in this work directory.
    (work / "audio.txt").write_text("".join(f"file '{row['file']}'\n" for row in timings), encoding="utf-8")
    target = data_dir / "media" / f"{video_id}.mp4"
    pending = work / "final.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(silent[0]), "-f", "concat", "-safe", "1", "-i", str(work / "audio.txt"),
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-vf", f"fade=t=out:st={duration - FADE_SEC}:d={FADE_SEC}",
         "-c:a", "aac", "-af", f"apad=pad_dur={FADE_SEC}", "-t", str(duration), "-movflags", "+faststart", str(pending)], stop)
    final_sec = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(pending)], stop).strip())
    check_sync(timings, final_sec)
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
    # Keep small audit artifacts and audio; discard Manim's large intermediate cache.
    shutil.rmtree(work / "render")
    return metadata
