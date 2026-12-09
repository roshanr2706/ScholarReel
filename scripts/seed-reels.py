"""Seed the feed: turn a folder of notes, or of finished MP4s, into published reels through the app's own API.

Videos: a folder with .mp4 files uploads them (100 MB each at most). Each one is transcribed on the server, so it gets a
transcript, topics and study cards like a generated reel. Its course and title come from, in order:
  manifest.csv   columns file,course,title and optionally course_title,series,episode,total,hook,topics (one row per
                 video; see scripts/manifest-template.csv and scripts/manifest-guide.md). topics is a ;-separated
                 list ("greedy; exchange argument"): they are shown first, and transcript topics fill the rest
  NAME.md/.txt   beside NAME.mp4, holding just the header line below
  the file name  as the title, with --course for the course

Notes: each note is a .md or .txt file. Its course comes from a header comment on the first line, the same one the live-round
corpus uses:  <!-- CPSC 221 | Basic Algorithms and Data Structures | question -->  (title and hook style optional).
Notes without a header need --course.

It keeps a few jobs in flight (the server's queue is shared with everyone), waits for each draft, publishes it, and
records progress in <folder>/.seed-state.json, so running it again skips notes already done and retries failed ones.
Your password is asked for at the prompt and never stored.

usage:
  python scripts/seed-reels.py FOLDER [--url https://scroll.artemiswest.duckdns.org] [--user opshooter123]
                               [--course "CPSC 221"] [--in-flight 3] [--voice af_heart] [--no-publish] [--dry-run]
"""
import argparse
import csv
import getpass
import http.cookiejar
import json
import re
import sys
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

HEADER = re.compile(r"^\s*<!--\s*(.*?)\s*-->\s*\n?", re.S)
HOOKS = {"problem", "puzzle", "question", "analogy", "surprising_number"}
DONE, FAILED = "published", "failed"


class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"content-type": "application/json"} if data else {})
        try:
            with self.opener.open(request, timeout=600) as response:
                text = response.read().decode()
                return response.status, json.loads(text) if text else None
        except urllib.error.HTTPError as error:
            text = error.read().decode()
            try:
                return error.code, json.loads(text)
            except ValueError:
                return error.code, {"error": text[:200]}


    def upload(self, path, fields):
        """POST one MP4 and its fields as multipart/form-data to the upload route."""
        boundary = uuid.uuid4().hex
        parts = []
        for key, value in fields.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="video"; filename="{path.name}"\r\n'
                     f'Content-Type: video/mp4\r\n\r\n'.encode() + path.read_bytes() + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        request = urllib.request.Request(self.base + "/api/videos/upload", data=b"".join(parts), method="POST",
                                         headers={"content-type": f"multipart/form-data; boundary={boundary}"})
        try:
            with self.opener.open(request, timeout=600) as response:
                return response.status, json.loads(response.read().decode() or "null")
        except urllib.error.HTTPError as error:
            text = error.read().decode()
            try:
                return error.code, json.loads(text)
            except ValueError:
                return error.code, {"error": text[:200]}


MAX_UPLOAD = 100 * 1024 * 1024
MAX_TOPICS, MAX_TOPIC_LENGTH = 8, 60  # the server's limits (server/uploads.ts)
COURSE = re.compile(r"^[A-Za-z]{2,5}[\s-]*\d{3,4}(?:[A-Za-z][A-Za-z0-9]{0,2})?$")  # the server's normalizeCourseCode


def _header(text):
    """(course, title, hook) from a <!-- CODE | title | hook --> header, and the text after it."""
    match = HEADER.match(text)
    if not match:
        return ("", "", None), text
    fields = [f.strip() for f in match.group(1).split("|")]
    hook = fields[2] if len(fields) > 2 and fields[2] in HOOKS else None
    return (fields[0], fields[1] if len(fields) > 1 else "", hook), text[match.end():]


def parse_topics(text):
    """The manifest's topics cell as a list: split on ; or , (as the server does), trimmed, blanks and repeats dropped.
    Raises ValueError when there are too many or one is too long."""
    out, seen = [], set()
    for raw in re.split(r"[;,]", text or ""):
        topic = " ".join(raw.split())
        if not topic or topic.lower() in seen:
            continue
        if len(topic) > MAX_TOPIC_LENGTH:
            raise ValueError(f"topic '{topic[:30]}...' is over {MAX_TOPIC_LENGTH} characters")
        seen.add(topic.lower())
        out.append(topic)
    if len(out) > MAX_TOPICS:
        raise ValueError(f"{len(out)} topics; give at most {MAX_TOPICS}")
    return out


def video_fields(folder, default_course):
    """{mp4 name: upload fields} for every MP4 in folder, and the problems found."""
    manifest, problems = {}, []
    if (folder / "manifest.csv").exists():
        with open(folder / "manifest.csv", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                if row.get("file"):
                    manifest[row["file"]] = row
    out = {}
    names = {p.name for p in folder.iterdir() if p.suffix.lower() == ".mp4" and p.is_file()}
    problems += [f"manifest.csv: {name}: no such video in the folder" for name in manifest if name not in names]
    for path in sorted(p for p in folder.iterdir() if p.suffix.lower() == ".mp4" and p.is_file()):
        row = manifest.get(path.name, {})
        course, title, hook = row.get("course", ""), row.get("title", ""), row.get("hook") or None
        if not row:
            side = next((path.with_suffix(ext) for ext in (".md", ".txt") if path.with_suffix(ext).exists()), None)
            if side:
                (course, title, hook), _ = _header(side.read_text(encoding="utf-8"))
        course = course or default_course
        title = (title or path.stem.replace("_", " ").replace("-", " ")).strip()[:100]
        size = path.stat().st_size
        numbers = [row.get(key, "") for key in ("episode", "total")]
        try:
            topics, topic_problem = parse_topics(row.get("topics", "")), ""
        except ValueError as error:
            topics, topic_problem = [], str(error)
        if not course:
            problems.append(f"{path.name}: no course: add it to manifest.csv, a header file beside it, or --course")
        elif not COURSE.match(course):
            problems.append(f"{path.name}: course '{course}' must look like CPSC 221")
        elif any(n and not (n.isdigit() and 1 <= int(n) <= 100) for n in numbers) or                 (all(numbers) and int(numbers[0]) > int(numbers[1])):
            problems.append(f"{path.name}: episode and total must be 1 to 100, with episode at most total")
        elif len(row.get("course_title", "")) > 160 or len(row.get("series", "")) > 100:
            problems.append(f"{path.name}: course_title is at most 160 characters and series at most 100")
        elif not 0 < size <= MAX_UPLOAD:
            problems.append(f"{path.name}: {size / 1024 / 1024:.0f} MB; uploads must be 100 MB or less")
        elif hook and hook not in HOOKS:
            problems.append(f"{path.name}: hook must be one of {', '.join(sorted(HOOKS))}")
        elif topic_problem:
            problems.append(f"{path.name}: {topic_problem}")
        else:
            fields = {"courseCode": course, "title": title}
            if row.get("course_title"):
                fields["courseTitle"] = row["course_title"]
            for key in ("series", "episode", "total"):
                if row.get(key):
                    fields[key] = row[key]
            if hook:
                fields["hookStyle"] = hook
            if topics:
                fields["topics"] = "; ".join(topics)
            out[path.name] = fields
    return out, problems


def parse_note(path, default_course):
    text = path.read_text(encoding="utf-8")
    course, title, hook = default_course, "", None
    match = HEADER.match(text)
    if match:
        fields = [f.strip() for f in match.group(1).split("|")]
        course = fields[0] or course
        title = fields[1] if len(fields) > 1 else ""
        hook = fields[2] if len(fields) > 2 and fields[2] in HOOKS else None
        text = text[match.end():]
    if not course:
        raise ValueError("no course: add a <!-- CODE | title --> header or pass --course")
    text = text.strip()
    if not 40 <= len(text) <= 50000:
        raise ValueError(f"notes must be 40 to 50,000 characters (this has {len(text)})")
    body = {"courseCode": course, "courseTitle": title, "rawNotes": text}
    if hook:
        body["hookStyle"] = hook
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--url", default="https://scroll.artemiswest.duckdns.org")
    parser.add_argument("--user", default="opshooter123")
    parser.add_argument("--course", default="", help="course for notes without a header, e.g. 'CPSC 221'")
    parser.add_argument("--in-flight", type=int, default=3, help="jobs queued at once (default 3; the queue holds 20 for everyone)")
    parser.add_argument("--voice", choices=["af_heart", "am_adam"], default="af_heart")
    parser.add_argument("--no-publish", action="store_true", help="leave finished reels as drafts to review first")
    parser.add_argument("--dry-run", action="store_true", help="check the notes and stop")
    args = parser.parse_args()

    videos = any(p.suffix.lower() == ".mp4" for p in args.folder.iterdir())
    notes = [] if videos else sorted(p for p in args.folder.iterdir() if p.suffix.lower() in {".md", ".txt"} and p.is_file())
    state_file = args.folder / ".seed-state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    save = lambda: state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

    bodies, problems = {}, []
    if videos:
        bodies, problems = video_fields(args.folder, args.course)
    for path in notes:
        try:
            bodies[path.name] = {**parse_note(path, args.course), "voice": args.voice}
        except ValueError as error:
            problems.append(f"{path.name}: {error}")
    for line in problems:
        print("skip", line)
    todo = [name for name in bodies if state.get(name, {}).get("status") != DONE]
    kind = "videos" if videos else "notes"
    print(f"{len(bodies) + len(problems)} {kind}, {len(todo)} to do, {len(problems)} skipped")
    if args.dry_run:
        for name in todo:
            print(f"  {name}: {bodies[name]}")
    if args.dry_run or not todo:
        return

    api = Api(args.url)
    status, reply = api.call("POST", "/api/auth/login", {"username": args.user, "password": getpass.getpass(f"Password for {args.user}: ")})
    if status != 200:
        sys.exit(f"Sign-in failed: {reply.get('error')}")
    if not videos and not reply["user"]["canGenerate"]:  # uploads need only the account switch; the server says if not
        sys.exit("This account can't generate or upload reels right now (the account is request-only).")

    waiting, running = list(todo), {}  # running: note name -> job id
    while waiting or running:
        while waiting and len(running) < args.in_flight:
            name = waiting[0]
            if videos:
                print(f"send  {name}", flush=True)
                status, reply = api.upload(args.folder / name, bodies[name])
            else:
                status, reply = api.call("POST", "/api/jobs", bodies[name])
            if status == 429:  # queue full: let something finish first
                break
            waiting.pop(0)
            if status != 202:
                state[name] = {"status": FAILED, "error": reply.get("error", f"HTTP {status}")}
                print(f"fail  {name}: {state[name]['error']}")
            else:
                running[name] = reply["id"]
                state[name] = {"status": "queued", "job": reply["id"]}
                print(f"start {name}")
            save()
        time.sleep(10)
        for name, job_id in list(running.items()):
            status, job = api.call("GET", f"/api/jobs/{job_id}")
            if status != 200 or job["state"] not in ("draft", "failed"):
                continue
            del running[name]
            if job["state"] == "failed":
                state[name] = {"status": FAILED, "job": job_id, "error": job.get("error", "")}
                print(f"fail  {name}: {state[name]['error']}")
            elif args.no_publish:
                state[name] = {"status": "draft", "job": job_id, "video": job.get("videoId")}
                print(f"draft {name}")
            else:
                status, reply = api.call("POST", f"/api/videos/{job['videoId']}/publish")
                ok = status == 200
                state[name] = {"status": DONE if ok else FAILED, "job": job_id, "video": job["videoId"],
                               **({} if ok else {"error": reply.get("error", f"HTTP {status}")})}
                print(("done  " if ok else "fail  ") + name + ("" if ok else f": {state[name]['error']}"))
            save()

    counts = {}
    for name in todo:
        counts[state[name]["status"]] = counts.get(state[name]["status"], 0) + 1
    print("finished:", ", ".join(f"{n} {s}" for s, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
