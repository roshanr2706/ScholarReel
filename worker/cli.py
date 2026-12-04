import argparse
import json
import os
from pathlib import Path
import threading
import uuid
from .pipeline import generate, render_and_mux
from .engine import validate_spec


def main():
    parser = argparse.ArgumentParser(description="Notes -> DeepSeek JSON -> Kokoro -> Manim -> MP4")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--notes", type=Path)
    source.add_argument("--spec", type=Path, help="Render an existing validated spec without calling DeepSeek")
    source.add_argument("--rerender", type=uuid.UUID, help="Rebuild existing media using stored spec, timings and WAVs")
    parser.add_argument("--course", default="CPSC 213")
    parser.add_argument("--voice", choices=["af_heart", "am_adam"], default="af_heart")
    parser.add_argument("--hook", choices=["problem", "puzzle", "question", "analogy", "surprising_number"], default="problem")
    parser.add_argument("--output", type=Path, default=Path(os.environ.get("DATA_DIR", "data")))
    args = parser.parse_args()
    try:  # layout checks build scenes in this process; the cwd (/app in the image) isn't writable
        from manim import config
        config.media_dir = str(args.output / "work" / "manim")
    except ImportError:
        pass
    if args.rerender:
        video_id = str(args.rerender)
        work = args.output / "work" / video_id
        metadata = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
        spec = validate_spec(json.loads((work / "spec.json").read_text(encoding="utf-8")), metadata["courseCode"])
        timings = json.loads((work / "timings.json").read_text(encoding="utf-8"))
        for index, row in enumerate(timings):
            if row["file"] != f"{index:03}.wav" or not (work / row["file"]).is_file():
                raise ValueError("Stored sentence audio is missing or invalid")
        render_and_mux(metadata, spec, timings, video_id, args.output, lambda s: print(s, flush=True), threading.Event())
        print(args.output.resolve() / "media" / f"{video_id}.mp4")
        return
    spec = json.loads(args.spec.read_text(encoding="utf-8")) if args.spec else None
    job_input = {"courseCode": args.course, "courseTitle": "", "rawNotes": args.notes.read_text(encoding="utf-8") if args.notes else "",
                 "voice": args.voice, "hookStyle": spec["hookStyle"] if spec else args.hook}
    video_id = str(uuid.uuid4())
    metadata = generate(job_input, video_id, args.output, lambda s: print(s, flush=True), threading.Event(), spec)
    print(args.output.resolve() / "media" / f"{metadata['id']}.mp4")


if __name__ == "__main__":
    main()
