"""Hear-check narration before it is voiced: every sentence of every spec under a folder goes through the worker's
spoken-text prep (worker.engine.apply_say_table) and Kokoro's phonemizer, and sentences still holding notation a voice
may misread are printed with the phonemes Kokoro chose for them.

usage (from the repo root; KOKORO_BASE_URL like http://host:8880/v1, as in .env.local):
  python scripts/speech-audit.py SPEC_DIR [--all]
SPEC_DIR is searched recursively for *.json specs (e.g. a live-round.py output folder). --all prints every sentence.
A flagged sentence isn't necessarily wrong: read the phonemes. Anything misread belongs in worker/speech.py, with a test.
"""
import argparse
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from worker.engine import apply_say_table, sentences  # noqa: E402

PLAIN = re.compile(r"[A-Za-z0-9\s.,;:!?'\"()\-\[\]/ˈ—–]")  # dashes are read as pauses
OVERRIDE = re.compile(r"\[[^]]*\]\(/[^)]*/\)")  # [word](/phonemes/) is already spelled out for Kokoro


def phonemize(base, text):
    request = urllib.request.Request(f"{base}/dev/phonemize", json.dumps({"text": text, "language": "a"}).encode(),
                                     {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(request, timeout=20).read())["phonemes"]


def flags(spoken):
    bare = OVERRIDE.sub("", spoken)
    return {"symbols": sorted({c for c in bare if not PLAIN.match(c)}),
            "slashes": re.findall(r"\S*/\S*", bare),
            "letter runs": re.findall(r"\b[A-Z]{2,}[a-z]*\b|\b\w*\d\w*[A-Za-z]\w*\b", bare)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("specs", type=Path)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    base = re.sub(r"/v1/?$", "", os.environ.get("KOKORO_BASE_URL", "").rstrip("/"))
    if not base:
        raise SystemExit("Set KOKORO_BASE_URL (the remote Kokoro server) to phonemize")
    seen, counts, flagged = set(), Counter(), 0
    for path in sorted(args.specs.rglob("*.json")):
        try:
            beats = json.loads(path.read_text(encoding="utf-8"))["beats"]
        except (ValueError, KeyError, TypeError):
            continue  # summaries, rejected attempts that aren't JSON
        for beat in beats:
            for sentence in sentences(beat.get("narration", "") if isinstance(beat, dict) else ""):
                if sentence in seen:
                    continue
                seen.add(sentence)
                spoken = apply_say_table(sentence)
                found = {k: v for k, v in flags(spoken).items() if v}
                if not found and not args.all:
                    continue
                flagged += bool(found)
                for values in found.values():
                    counts.update(values)
                print(f"--- {path.relative_to(args.specs)}")
                print("  said:", spoken)
                if found:
                    print("  flag:", found)
                print("  ph:  ", phonemize(base, spoken))
    print(f"\n{len(seen)} sentences, {flagged} flagged; most common: {counts.most_common(15)}")


if __name__ == "__main__":
    main()
