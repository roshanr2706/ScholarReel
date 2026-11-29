"""Per-beat render cache: a beat whose visual, look, header and timing are unchanged reuses its rendered clip."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

HERE = Path(__file__).resolve().parent
# Everything that decides how a beat looks. Editing any of these files invalidates every cached clip.
RENDER_FILES = [HERE / name for name in ("render_spec.py", "render_stem.py", "looks.py", "reveal.py", "chem.py", "curves.py",
                                         "flowgraph.py", "mechanics.py", "genetics.py", "formulas.py", "numbers.py")]
TRACK_LEFT, TRACK_WIDTH, BAR_Y, BAR_H = 84, 912, 1862, 8  # pixels on the 1080 x 1920 frame (track at y = -7.55)


def render_version():
    digest = hashlib.sha256()
    try:
        from importlib.metadata import version
        digest.update(f"manim {version('manim')}\n".encode())
    except Exception:
        digest.update(b"manim unknown\n")
    for path in sorted(RENDER_FILES, key=lambda p: p.name):
        digest.update(path.name.encode() + b"\n" + path.read_bytes())
    return digest.hexdigest()


def beat_key(spec, beat_index, rows, is_last, version=None):
    from .carry import chain, depends_on, resolve_carry, screen_before
    beat = spec["beats"][beat_index]
    carries = resolve_carry(spec)
    # A carried or stacked beat starts from, and is placed by, the beats it builds on: their visuals and carries count.
    built_on = set(depends_on(spec, beat_index))
    older, _ = screen_before(spec, beat_index)
    if carries[beat_index] == "stack" and older is not None:
        built_on |= set(chain(spec, older))  # the older top a stack fades out, which also sized the picture it moves
    context = sorted(j for j in built_on if j != beat_index)
    payload = {
        "render": version or render_version(),
        "look": spec.get("look") or "night",
        "header": [spec["series"], spec["episode"], spec["total"], spec["title"]],
        "segment": beat["segment"],
        "visual": beat["visual"],
        "carry": carries[beat_index],
        "context": [{"visual": spec["beats"][j]["visual"], "carry": carries[j]} for j in context],
        "rows": [{"sentence": row["sentence"], "durationSec": row["durationSec"], "words": row.get("words") or []}
                 for row in rows],
        "last": bool(is_last),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def cached(cache_dir, key):
    path = Path(cache_dir) / f"{key}.mp4"
    if not path.is_file():
        return None
    os.utime(path)  # a hit counts as a use, so pruning keeps clips that are still wanted
    return path


def store(cache_dir, key, clip):
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{key}.mp4"
    partial = cache_dir / f"{key}.partial.mp4"
    shutil.copyfile(clip, partial)
    os.replace(partial, target)
    return target


def prune(cache_dir, max_age_days=30, max_bytes=2 * 1024 ** 3, now=None):
    """Delete clips unused for max_age_days, then the least recently used until the cache fits max_bytes."""
    cache_dir = Path(cache_dir)
    if not cache_dir.is_dir():
        return []
    now = time.time() if now is None else now
    files = sorted((p for p in cache_dir.glob("*.mp4") if p.is_file()), key=lambda p: p.stat().st_mtime)
    removed, kept = [], []
    for path in files:
        (removed if now - path.stat().st_mtime > max_age_days * 86400 else kept).append(path)
    total = sum(p.stat().st_size for p in kept)
    while kept and total > max_bytes:
        oldest = kept.pop(0)
        total -= oldest.stat().st_size
        removed.append(oldest)
    for path in removed:
        path.unlink(missing_ok=True)
    return removed


def video_graph(narration, look, fade=1.5):
    """The whole -filter_complex for the joined clips: progress bar, then a fade into the look's background."""
    return f"{progress_filter(narration, look)},fade=t=out:st={narration:g}:d={fade:g}:color=0x{look.bg.lstrip('#')}[v]"


def progress_filter(duration, look):
    """ffmpeg filter fragment drawing the progress bar over [0:v]. A strip slides in from the left; the part still left
    of the track is painted over with the background. drawbox can't do this: its width can't depend on t."""
    bar, bg = look.accent.lstrip("#"), look.bg.lstrip("#")
    return (f"color=c=0x{bar}:s={TRACK_WIDTH}x{BAR_H}:r=30[bar];"
            f"[0:v][bar]overlay=x='min({TRACK_LEFT},{TRACK_LEFT}-{TRACK_WIDTH}+{TRACK_WIDTH}*t/{duration:g})'"
            f":y={BAR_Y}:eval=frame:shortest=1,"
            f"drawbox=x=0:y={BAR_Y}:w={TRACK_LEFT}:h={BAR_H}:c=0x{bg}:t=fill")
