"""Live DeepSeek round over a notes corpus: how often scripts pass, and on which attempt.

Each note in scripts/live-notes starts with a header comment: <!-- COURSE CODE | Course title | hook style -->.
Every attempt, the validation error it was sent back, and each passing spec are saved under OUT_DIR/<note>/.

usage (from the repo root, with DEEPSEEK_API_KEY etc. in the environment, e.g. from .env.local):
  python scripts/live-round.py OUT_DIR [--runs N] [--only GLOB]
e.g.  python scripts/live-round.py ../rounds/r5 --runs 3 --only "phys-*"
Then: python scripts/speech-audit.py OUT_DIR  to hear-check what the passing specs will say.
"""
import argparse
import json
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = Path(__file__).resolve().parent / "live-notes"
HEADER = re.compile(r"\A<!--\s*(.+?)\s*\|\s*(.*?)\s*\|\s*(\w+)\s*-->\s*\n")


def read_note(path):
    text = path.read_text(encoding="utf-8")
    match = HEADER.match(text)
    if not match:
        raise SystemExit(f"{path.name}: first line must be <!-- CODE | title | hook -->")
    return {"courseCode": match[1], "courseTitle": match[2], "hookStyle": match[3], "rawNotes": text[match.end():]}


def run_note(path, runs, out):
    """Runs one note `runs` times in this process; returns a record per run."""
    sys.path.insert(0, str(ROOT))
    from worker import script
    from worker.heteronyms import CHOOSER_PROMPT
    from worker.mend import SHORTEN_PROMPT
    job = read_note(path)
    local = threading.local()
    real = script.deepseek_client

    def logged_client():
        client = real()
        create = client.chat.completions.create

        def wrapped(*args, **kwargs):
            last = kwargs["messages"][-1]
            if last["role"] == "user" and last["content"].startswith("Validation failed"):
                local.errors.append(last["content"][len("Validation failed: "):])
            response = create(*args, **kwargs)
            local.replies.append(response.choices[0].message.content or "")
            # Small side calls (shortening labels, choosing heteronyms) aren't script attempts.
            if not kwargs["messages"][0]["content"].startswith((SHORTEN_PROMPT[:40], CHOOSER_PROMPT[:40])):
                local.scripts += 1
            return response

        client.chat.completions.create = wrapped
        return client

    script.deepseek_client = logged_client
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for run in range(1, runs + 1):
        local.replies, local.errors, local.scripts = [], [], 0
        record = {"note": path.stem, "run": run}
        try:
            spec = script.make_script(dict(job))
            (out / f"run{run}.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
            record.update(passed=True, primitives=[b["visual"]["primitive"] for b in spec["beats"]])
        except ValueError as error:
            record.update(passed=False, final=str(error))
        record.update(attempts=local.scripts, calls=len(local.replies), errors=list(local.errors))
        for k, reply in enumerate(local.replies, 1):
            (out / f"run{run}-attempt{k}.json").write_text(reply, encoding="utf-8")
        records.append(record)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", default="*", help="glob over note names, e.g. 'bio-*'")
    parser.add_argument("--one", type=Path, help=argparse.SUPPRESS)  # internal: run a single note in this process
    args = parser.parse_args()
    args.out = args.out.resolve()
    sys.stdout.reconfigure(encoding="utf-8")  # errors quote notation (θ, subscripts) that Windows' cp1252 can't print
    if args.one:
        records = run_note(args.one, args.runs, args.out / args.one.stem)
        (args.out / args.one.stem / "summary.json").write_text(json.dumps(records, indent=1, ensure_ascii=False),
                                                               encoding="utf-8")
        return
    notes = sorted(NOTES.glob(f"{args.only}.md"))
    if not notes:
        raise SystemExit(f"no notes match {args.only!r} in {NOTES}")
    args.out.mkdir(parents=True, exist_ok=True)

    def child(note):
        # One process per note: Manim's look is process-global, so layout checks can't share a process.
        # Its own working folder too: Manim caches text SVGs under ./media, and processes sharing one deleted each
        # other's files mid-render.
        log, work = args.out / f"{note.stem}.log", args.out / note.stem
        work.mkdir(parents=True, exist_ok=True)
        with log.open("w", encoding="utf-8") as handle:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(args.out), "--runs", str(args.runs),
                            "--one", str(note)], cwd=work, stdout=handle, stderr=subprocess.STDOUT)
        summary = args.out / note.stem / "summary.json"
        if not summary.exists():
            return [{"note": note.stem, "run": 0, "passed": False, "attempts": 0, "errors": [],
                     "final": f"crashed; see {log}"}]
        return json.loads(summary.read_text(encoding="utf-8"))

    with ThreadPoolExecutor(max_workers=min(6, len(notes))) as pool:
        records = [r for batch in pool.map(child, notes) for r in batch]
    (args.out / "summary.json").write_text(json.dumps(records, indent=1, ensure_ascii=False), encoding="utf-8")
    first = sum(1 for r in records if r["passed"] and r["attempts"] == 1)
    print(f"passed {sum(r['passed'] for r in records)}/{len(records)}; first try {first}/{len(records)}; "
          f"attempts {sum(r['attempts'] for r in records)}; side calls "
          f"{sum(r.get('calls', r['attempts']) - r['attempts'] for r in records)}")
    for r in records:
        tag = f"PASS in {r['attempts']}" if r["passed"] else f"FAIL after {r['attempts']}"
        print(f"{r['note']} #{r['run']}: {tag}  {' '.join(r.get('primitives', []))}")
        for error in r["errors"]:
            print(f"   retry: {error[:400]}")
        if not r["passed"]:
            print(f"   final: {r['final'][:400]}")


if __name__ == "__main__":
    main()
