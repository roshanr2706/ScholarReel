"""Seed the feed: turn a folder of notes into published reels through the app's own API, as the admin.

Each note is a .md or .txt file. Its course comes from a header comment on the first line, the same one the live-round
corpus uses:  <!-- CPSC 221 | Basic Algorithms and Data Structures | question -->  (title and hook style optional).
Notes without a header need --course.

It keeps a few jobs in flight (the server's queue is shared with everyone), waits for each draft, publishes it, and
records progress in <folder>/.seed-state.json, so running it again skips notes already done and retries failed ones.
Your password is asked for at the prompt and never stored.

usage:
  python scripts/seed-reels.py NOTES_DIR [--url https://scroll.artemiswest.duckdns.org] [--user opshooter123]
                               [--course "CPSC 221"] [--in-flight 3] [--voice af_heart] [--no-publish] [--dry-run]
"""
import argparse
import getpass
import http.cookiejar
import json
import re
import sys
import time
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
            with self.opener.open(request, timeout=60) as response:
                text = response.read().decode()
                return response.status, json.loads(text) if text else None
        except urllib.error.HTTPError as error:
            text = error.read().decode()
            try:
                return error.code, json.loads(text)
            except ValueError:
                return error.code, {"error": text[:200]}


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

    notes = sorted(p for p in args.folder.iterdir() if p.suffix.lower() in {".md", ".txt"} and p.is_file())
    state_file = args.folder / ".seed-state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    save = lambda: state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

    bodies, problems = {}, []
    for path in notes:
        try:
            bodies[path.name] = {**parse_note(path, args.course), "voice": args.voice}
        except ValueError as error:
            problems.append(f"{path.name}: {error}")
    for line in problems:
        print("skip", line)
    todo = [name for name in bodies if state.get(name, {}).get("status") != DONE]
    print(f"{len(notes)} notes, {len(todo)} to do, {len(problems)} skipped")
    if args.dry_run or not todo:
        return

    api = Api(args.url)
    status, reply = api.call("POST", "/api/auth/login", {"username": args.user, "password": getpass.getpass(f"Password for {args.user}: ")})
    if status != 200:
        sys.exit(f"Sign-in failed: {reply.get('error')}")
    if not reply["user"]["canGenerate"]:
        sys.exit("This account can't generate reels right now (generation off on the server, or the account is request-only).")

    waiting, running = list(todo), {}  # running: note name -> job id
    while waiting or running:
        while waiting and len(running) < args.in_flight:
            name = waiting[0]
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
