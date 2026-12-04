"""Reject crowded beats before rendering: overlapping labels, text too small once a visual fits, captions too long.

Builds the same Manim objects the renderer draws, in the reel's look, without rendering them. Needs Manim.
"""
INSET = 0.01            # units each text box shrinks by, so text that only touches doesn't count
MIN_FONT = 12           # smallest effective font size once the body is scaled to fit (byte addresses are 13)
STACKED_MIN_FONT = 16   # the new visual on a stacked screen; below this a fresh screen reads better (live reel: 14.7)


def _texts(body):
    from manim import MarkupText, Text
    return [m for m in body.get_family() if isinstance(m, (Text, MarkupText))]


def _box(mobject):
    left, bottom = mobject.get_corner([-1, -1, 0])[:2]
    right, top = mobject.get_corner([1, 1, 0])[:2]
    return left + INSET, bottom + INSET, right - INSET, top - INSET


def _overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _name(mobject):
    """The text as written: Text.text has its spaces removed, and MarkupText keeps its tags."""
    import re
    raw = getattr(mobject, "original_text", None) or getattr(mobject, "text", "")
    return " ".join(re.sub(r"<[^>]+>", "", str(raw)).split())


def check_layout(spec, look_name=None, beats=None):
    """beats: indexes to check (default all). A fix rewrite checks only the beats it changed, since the model
    can't change the others."""
    from .looks import use_look
    from .engine import sentences
    from .carry import resolve_carry, screen_at
    from .render_spec import caption_mobject, place_screen
    use_look(look_name or spec.get("look"))
    carries = resolve_carry(spec)
    # Every beat's first problem at once, so one retry can fix them all.
    problems = [problem for index in range(len(spec["beats"])) if beats is None or index in beats
                for problem in [_beat_problem(spec, index, carries, screen_at, place_screen, caption_mobject, sentences)]
                if problem]
    if problems:
        raise ValueError("; ".join(problems))


def relax_carries(spec, look_name=None, beats=None):
    """Set "fresh" on every carried or stacked beat that only fails layout because of its carry: fresh always draws a
    beat on its own, the way reels looked before carry-over. Returns the indexes changed. A beat that also fails
    when fresh keeps its carry, and check_layout reports its own problem."""
    from .looks import use_look
    from .engine import sentences
    from .carry import resolve_carry, screen_at
    from .render_spec import caption_mobject, place_screen
    use_look(look_name or spec.get("look"))
    changed = []
    while True:  # one at a time: a beat's carry moves the beats that continue or stack on it
        carries = resolve_carry(spec)
        for index in range(len(spec["beats"])):
            if carries[index] == "fresh" or (beats is not None and index not in beats):
                continue
            if not _beat_problem(spec, index, carries, screen_at, place_screen, caption_mobject, sentences):
                continue
            beat = spec["beats"][index]
            had = beat.get("carry")
            beat["carry"] = "fresh"
            if _beat_problem(spec, index, resolve_carry(spec), screen_at, place_screen, caption_mobject, sentences):
                if had is None:
                    del beat["carry"]
                else:
                    beat["carry"] = had
                continue
            changed.append(index)
            break
        else:
            return changed


def _beat_problem(spec, index, carries, screen_at, place_screen, caption_mobject, sentences):
    beat = spec["beats"][index]
    # Check what is actually drawn: a stacked picture shrinks into the top band and squeezes the current one.
    top, _ = screen_at(spec, index)
    screen = place_screen(spec, index)
    if top is not None:
        why, fix = f"stacked under beat {top}, ", '; use "fresh" or shorten it'
    elif carries[index] == "continue":
        why, fix = f"continuing beat {index - 1}, ", '; use "fresh" or shorten it'
    else:
        why, fix = "", None
    above = _texts(screen.top) if screen.top is not None else []
    texts = _texts(screen.current) + above
    for text in texts:
        if text.font_size < MIN_FONT:
            if any(text is other for other in above):
                kind = spec["beats"][top]["visual"]["primitive"]
                return (f"beat {index}: the {kind} from beat {top} is too big to stay on top of a stack (its text "
                        f'"{_name(text)[:40]}" gets too small); use "fresh" for beat {index}')
            return (f'beat {index}: {why}text "{_name(text)[:40]}" is too small once the visual fits'
                    + (fix or "; use fewer or shorter labels"))
    if top is not None:
        for text in _texts(screen.current):
            if text.font_size < STACKED_MIN_FONT:
                return (f'beat {index}: {why}text "{_name(text)[:40]}" is too small to read on a stacked screen'
                        + fix)
    boxes = [_box(text) for text in texts]
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if _overlap(boxes[i], boxes[j]):
                return (f'beat {index}: {why}labels "{_name(texts[i])[:40]}" and "{_name(texts[j])[:40]}" '
                        "overlap" + (fix or "; shorten them or show fewer"))
    # A long sentence's caption turns pages; only a page that still can't fit (one very long word) is a problem.
    from .render_spec import MAX_CAPTION_PAGES, MIN_CAPTION_SCALE, caption_pages
    for sentence in sentences(beat["narration"]):
        pages = caption_pages(sentence)
        if len(pages) > MAX_CAPTION_PAGES or any(caption_mobject(page)[1] < MIN_CAPTION_SCALE for page in pages):
            return f'beat {index}: the sentence "{sentence[:40]}…" is too long for the caption; split it'
    return None
