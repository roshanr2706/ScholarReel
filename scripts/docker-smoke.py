"""Run only against a disposable test container; writes a fixture job and publishes it."""
import argparse
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:3000"


def call(path, method="GET", body=None, headers=None):
    request = Request(BASE + path, method=method,
                      data=json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json", **(headers or {})})
    with urlopen(request, timeout=15) as response:
        data = response.read()
        return response, json.loads(data) if response.headers.get_content_type() == "application/json" else data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["disabled", "generate", "persist"])
    mode = parser.parse_args().mode
    _, state = call("/api/state")
    assert call("/readyz")[1]["ok"]
    assert b"<html" in call("/")[1]
    if mode == "disabled":
        assert not state["generationEnabled"]
        try:
            call("/api/jobs", "POST", {"courseCode": "CPSC 213", "voice": "af_heart", "rawNotes": "Memory stores individual bytes. Explain how byte ordering changes their arrangement."})
            raise AssertionError("Generation should be disabled")
        except HTTPError as error:
            assert error.code == 503
            assert "DEEPSEEK_API_KEY" in json.load(error)["error"]
        call("/api/courses", "POST", {"code": "cpsc213", "title": "Systems"})
        call("/api/settings", "PUT", {"voice": "am_adam", "myCourses": ["CPSC 213"]})
        print("PASS: ready, built UI, disabled generation, persistent course and voice", flush=True)
        return
    if mode == "persist":
        assert state["voice"] == "am_adam" and "CPSC 213" in state["myCourses"]
        video_id = (Path("/data") / "smoke-video-id").read_text().strip()
        assert any(v["id"] == video_id and v["status"] == "published" for v in state["videos"])
        assert video_id in state["saved"] and video_id in state["liked"]
        assert call(f"/media/{video_id}.mp4", headers={"Range": "bytes=0-99"})[0].status == 206
        print("PASS: settings, published MP4, likes and saves survived container replacement", flush=True)
        return
    assert state["generationEnabled"]
    _, job = call("/api/jobs", "POST", {"courseCode": "CPSC 213", "courseTitle": "Systems", "voice": "af_heart", "hookStyle": "puzzle",
        "rawNotes": "Memory stores individual bytes. Explain how byte ordering changes their arrangement. Contrast little endian and big endian storage."})
    print(f"job={job['id']}", flush=True)
    stage = None
    deadline = time.monotonic() + 1200
    while time.monotonic() < deadline:
        _, job = call(f"/api/jobs/{job['id']}")
        if job["state"] != stage:
            stage = job["state"]
            print(stage, flush=True)
        assert stage != "failed", job.get("error")
        if stage == "draft": break
        time.sleep(2)
    assert stage == "draft", "Generation timed out"
    video_id = job["videoId"]
    _, video = call(f"/api/videos/{video_id}")
    assert video["measured"] and len(video["sayRows"]) > 4
    assert 45 <= sum(b["durationSec"] for b in video["beats"]) + 1.5 <= 80
    assert all(0.9 <= row["pacing"] <= 1.4 for row in video["sayRows"])
    assert all(v["id"] != video_id for v in call("/api/feed")[1])
    assert b"class Reel(SpecScene)" in call(f"/api/videos/{video_id}/source")[1]
    response, data = call(f"/media/{video_id}.mp4", headers={"Range": "bytes=10-109"})
    assert response.status == 206 and len(data) == 100
    assert call(f"/media/{video_id}.jpg")[0].status == 200
    call(f"/api/videos/{video_id}/publish", "POST", {})
    call(f"/api/videos/{video_id}/like", "POST", {})
    call(f"/api/videos/{video_id}/save", "POST", {})
    assert any(v["id"] == video_id for v in call("/api/feed?scope=mine")[1])
    (Path("/data") / "smoke-video-id").write_text(video_id)
    print(f"PASS: real voice/render/mux, measured timings, draft exclusion, source, poster, ranges, publish, like/save; video={video_id}", flush=True)


if __name__ == "__main__": main()
