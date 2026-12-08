"""Import finished MP4s without scripting, narration or Manim rendering."""
import json
import math
import os
from pathlib import Path
import re
from .process import run

# Uploads are read only as MP4 from the local file: ffmpeg never guesses the format from the content (an HLS or
# concat playlist could otherwise make it open other files or URLs) and never opens anything but a plain file.
SAFE_INPUT = ["-f", "mov", "-protocol_whitelist", "file"]


def probe(path, stop):
    try:
        data = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
            "format=duration,format_name:stream=codec_type,codec_name,pix_fmt,width,height", "-of", "json", *SAFE_INPUT, str(path)], stop, timeout=30))
    except (RuntimeError, json.JSONDecodeError) as error:
        raise ValueError("This file could not be read as a video. Export a playable MP4 and try again.") from error
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0))
    if not video or not math.isfinite(duration) or not 0.1 <= duration <= 1800:
        raise ValueError("Upload a playable MP4 video between 0.1 seconds and 30 minutes long.")
    if "mp4" not in data.get("format", {}).get("format_name", "").split(","):
        raise ValueError("The file is not an MP4 video. Export or convert it to MP4 first.")
    return video, audio, duration


MAX_TOPICS, MAX_TOPIC_LENGTH = 8, 60  # the scene-spec bounds; the server's upload route uses the same


def merge_topics(given, heard):
    """The uploader's topics first, then transcript topics while there is room. Repeats (ignoring case) are dropped."""
    out, seen = [], set()
    for topic in [*(given or []), *(heard or [])]:
        if not isinstance(topic, str):
            continue
        topic = " ".join(topic.split())[:MAX_TOPIC_LENGTH]
        if topic and topic.lower() not in seen and len(out) < MAX_TOPICS:
            seen.add(topic.lower())
            out.append(topic)
    return out


def import_video(job_input, video_id, data_dir, stage, stop):
    data_dir = Path(data_dir).resolve()
    filename = job_input.get("uploadFile", "")
    if not re.fullmatch(r"[0-9a-f-]{36}\.mp4", filename):
        raise ValueError("Invalid upload reference")
    source = data_dir / "uploads" / filename
    if not source.is_file():
        raise ValueError("The uploaded file is missing. Please upload it again.")
    work = data_dir / "work" / video_id
    media = data_dir / "media"
    work.mkdir(parents=True, exist_ok=True)
    media.mkdir(parents=True, exist_ok=True)
    stage("rendering")
    try:
        video, audio, original_duration = probe(source, stop)
        pending = work / "import.mp4"
        video_options = ["-c:v", "copy"] if video["codec_name"] == "h264" and video.get("pix_fmt") == "yuv420p" else [
            "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-threads", "2"]
        audio_options = ["-c:a", "copy"] if audio and audio["codec_name"] == "aac" else ["-c:a", "aac"]
        run(["ffmpeg", "-y", "-v", "error", *SAFE_INPUT, "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
             *video_options, *audio_options, "-map_metadata", "-1", "-movflags", "+faststart", str(pending)], stop)
        _, _, duration = probe(pending, stop)
        if abs(duration - original_duration) > 0.2:
            raise ValueError("The imported video's duration changed unexpectedly.")
        stage("muxing")
        poster = work / "poster.jpg"
        run(["ffmpeg", "-y", "-v", "error", "-ss", str(min(1, duration / 2)), "-i", str(pending),
             "-frames:v", "1", str(poster)], stop)
        if not poster.is_file():
            run(["ffmpeg", "-y", "-v", "error", "-i", str(pending), "-frames:v", "1", str(poster)], stop)
        if not poster.is_file():
            raise ValueError("The uploaded video contains no readable frames.")
        # The speech becomes a transcript, beats and topics, as a generated reel has. Best-effort: a video with no
        # speech, or a transcription failure, still imports, as before.
        extra = {}
        if audio:
            try:
                from .transcribe import hear, split_sentences, transcript_metadata
                extra = transcript_metadata(split_sentences(hear(pending, stop)), duration, job_input["title"],
                                            job_input["courseCode"])
            except InterruptedError:
                raise
            except Exception as error:
                print(f"transcription skipped: {error}", flush=True)
        os.replace(pending, media / f"{video_id}.mp4")
        os.replace(poster, media / f"{video_id}.jpg")
        metadata = {"id": video_id, "courseCode": job_input["courseCode"], "series": job_input.get("series") or job_input["title"],
            "episode": job_input.get("episode", 1), "total": job_input.get("total", 1), "title": job_input["title"], "hookStyle": job_input.get("hookStyle", "question"),
            "topics": merge_topics(job_input.get("topics"), extra.get("topics")), "beats": extra.get("beats", []), "status": "draft", "likes": 0, "origin": "upload", "durationSec": duration,
            "mediaUrl": f"/media/{video_id}.mp4", "posterUrl": f"/media/{video_id}.jpg"}
        if extra.get("sayRows"):
            metadata.update(sayRows=extra["sayRows"], measured=True)
        if job_input.get("replaces"):  # a fixed version of an earlier reel: publishing it retires that one
            metadata.update(replaces=job_input["replaces"], version=int(job_input.get("version", 2)))
        (work / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return metadata
    except InterruptedError:
        raise  # Keep the upload for the queue's normal restart/lease recovery.
    except Exception:
        source.unlink(missing_ok=True)
        raise
