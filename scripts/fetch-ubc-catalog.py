"""Refresh shared/ubc-catalog.json: UBC Vancouver subjects and their undergraduate courses (100 to 499), for the
onboarding course picker. Source: the public ubcgrades.com API (courses that have been taught and graded).

usage: python scripts/fetch-ubc-catalog.py
"""
import json
import re
import time
import urllib.request
from pathlib import Path

API = "https://ubcgrades.com/api/v3"
OUT = Path(__file__).resolve().parent.parent / "shared" / "ubc-catalog.json"
NUMBER = re.compile(r"^[1-4]\d\d[A-Z]?$")


def get(path):
    for attempt in range(4):
        try:
            request = urllib.request.Request(API + path, headers={"user-agent": "scholarreel-catalog"})
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode())
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def main():
    subjects = []
    for subject in get("/subjects/UBCV"):
        code = subject["subject"].strip().upper()
        if not re.fullmatch(r"[A-Z]{2,5}", code):
            continue
        courses = {}
        for course in get(f"/courses/UBCV/{code}"):
            number = course["course"].strip().upper()
            if NUMBER.match(number) and number not in courses:
                courses[number] = course["course_title"].strip()
        if courses:
            subjects.append({"code": code, "title": subject["subject_title"].strip(),
                             "courses": [[n, courses[n]] for n in sorted(courses)]})
        time.sleep(0.1)
    OUT.write_text(json.dumps({"source": API, "subjects": subjects}, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print(f"{len(subjects)} subjects, {sum(len(s['courses']) for s in subjects)} courses -> {OUT}")


if __name__ == "__main__":
    main()
