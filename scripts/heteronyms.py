"""Fill in shared/heteronyms.json's phonemes from Kokoro's own phonemizer.

Each reading has an example phrase whose context settles the meaning ("a lead pipe", "close the door"). This phonemizes
every example and takes the word's phonemes from it, so the table holds exactly what Kokoro says for that reading.
Read the printed table before committing: a reading whose two phonemes come out the same, or look wrong, needs a
clearer example. Where Kokoro says one reading whatever the context, write the other by hand and mark it
"manual": true; this script never overwrites a manual reading.

usage:  python scripts/heteronyms.py [--url http://192.168.1.165:8880] [--keep]
"""
import argparse
import json
import re
import urllib.request
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / "shared" / "heteronyms.json"


def phonemize(base, text):
    request = urllib.request.Request(f"{base.rstrip('/')}/dev/phonemize", method="POST",
                                     data=json.dumps({"text": text, "language": "a"}).encode(),
                                     headers={"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())["phonemes"]


def word_phonemes(base, example, word):
    words = example.split()
    index = [w.lower().strip(".,") for w in words].index(word)
    sounds = phonemize(base, example).replace(".", "").split()
    if len(sounds) != len(words):
        raise ValueError(f"{example!r}: {len(words)} words but {len(sounds)} phoneme groups: {sounds}")
    return sounds[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://192.168.1.165:8880")
    parser.add_argument("--keep", action="store_true", help="leave readings that already have phonemes")
    args = parser.parse_args()
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    problems = []
    for word, readings in table.items():
        for key, reading in readings.items():
            if reading.get("manual") or (args.keep and reading.get("phonemes")):
                continue
            try:
                reading["phonemes"] = word_phonemes(args.url, reading["example"], word)
            except ValueError as error:
                problems.append(f"{word}|{key}: {error}")
        sounds = [r.get("phonemes") for r in readings.values()]
        same = len(set(sounds)) < len(sounds)
        print(f"{word:12} " + "   ".join(f"{k}={r.get('phonemes')}" for k, r in readings.items()) + ("   <- SAME" if same else ""))
        if same:
            problems.append(f"{word}: two readings came out the same")
    TABLE.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for line in problems:
        print("check:", line)


if __name__ == "__main__":
    main()
