"""Fixed Manim primitives. All generated strings are drawn as plain text."""
from collections import namedtuple
import textwrap
import numpy as np
from manim import (
    ORIGIN, Scene, VGroup, Text, Line, Rectangle, RoundedRectangle, Circle, Arrow, ArrowVectorField,
    FadeIn, FadeOut, FadeTransform, ReplacementTransform, ValueTracker, always_redraw, config, linear,
    UP, DOWN, LEFT, RIGHT,
)
from .looks import look, use_look

config.frame_width = 9
config.frame_height = 16


def text(value, size=32, color=None, mono=False, width=7.5, ligatures=True, wrap_to=None):
    """wrap_to: rewrap at word boundaries until the text is no wider than this, measured in the real font, before any
    shrinking. A fixed character count can't do that: 34 letters of bold DejaVu at caption size overflow the screen."""
    color = color or look().ink

    def build(wrapped):
        return Text(wrapped, font=look().mono if mono else look().body_font, font_size=size, color=color,
                    disable_ligatures=mono or not ligatures, line_spacing=0.8, weight="NORMAL" if mono else look().weight)
    chars = 34 if not mono else 30
    wrapped = "\n".join(textwrap.wrap(value, chars, replace_whitespace=False))
    obj = build(wrapped)
    while wrap_to and obj.width > wrap_to:
        longest = max(len(line) for line in wrapped.split("\n"))
        chars = min(longest - 1, int(longest * wrap_to / obj.width))
        rewrapped = "\n".join(textwrap.wrap(value, max(1, chars), replace_whitespace=False, break_long_words=False,
                                            break_on_hyphens=False))
        if chars < 1 or rewrapped == wrapped:
            break  # one word is wider than wrap_to on its own; only shrinking helps
        wrapped, obj = rewrapped, build(rewrapped)
    if obj.width > width:
        obj.scale_to_fit_width(width)
    return obj


def primitive(visual, biggest=None):
    """The body for one visual. biggest: the force magnitude a whole continue chain of free-body diagrams shares, so a
    new large force doesn't shrink the arrows already on screen."""
    name, p = visual["primitive"], visual["params"]
    if name == "free_body":
        from .render_stem import draw_free_body
        return draw_free_body(p, biggest)
    if name == "title_card":
        return VGroup(text(p["text"], 46))
    if name == "equation":
        if p.get("formula"):
            from .render_stem import draw_equation
            return draw_equation(p)
        items = [text(p["expression"], 42)]
        if p.get("label"):
            items.append(text(p["label"], 26, look().muted))
        items += [text(step, 30, look().ink) for step in p.get("steps", [])]  # working shown without an answer
        return VGroup(*items).arrange(DOWN, buff=0.5 if len(items) < 4 else 0.35)
    if name == "byte_row":
        cells = VGroup()
        for index, value in enumerate(p["bytes"]):
            color = look().accent if index == p.get("highlight") else look().muted
            box = Rectangle(width=0.85, height=0.85, color=color)
            label = text(value.upper(), 25, color, True).move_to(box)
            address = text(hex(p["startAddress"] + index), 13, look().muted, True).next_to(box, DOWN, buff=0.15)
            cells.add(VGroup(box, label, address))
        return cells.arrange(RIGHT, buff=0.1)
    if name == "code_block":
        rows = VGroup(*(text(f"{i + 1:02}  {line}", 27, look().accent if i == p.get("highlight") else look().ink, True)
                        for i, line in enumerate(p["lines"])))
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.25)
        return VGroup(RoundedRectangle(width=8, height=rows.height + 0.8, color=look().track, corner_radius=0.15), rows)
    if name == "pipeline_grid":
        stages, cycles = p["stages"], p["cycles"]
        colors = look().stages
        rows = VGroup()
        for index, instruction in enumerate(p["instructions"]):
            cells = VGroup()
            for cycle in range(cycles):
                at = cycle - index
                active = 0 <= at < len(stages)
                box = Rectangle(width=0.65, height=0.65, color=colors[at] if active else look().track)
                value = text(stages[at] if active else "·", 13, colors[at] if active else look().muted, True).move_to(box)
                cells.add(VGroup(box, value))
            cells.arrange(RIGHT, buff=0.08)
            label = text(instruction, 18, look().muted, True, width=1.5).next_to(cells, LEFT, buff=0.2)
            rows.add(VGroup(cells, label))
        return rows.arrange(DOWN, aligned_edge=RIGHT, buff=0.3)
    if name == "cache_fsm":
        positions = {"M": UP * 1.6 + LEFT * 1.7, "E": UP * 1.6 + RIGHT * 1.7,
                     "S": DOWN * 1.6 + LEFT * 1.7, "I": DOWN * 1.6 + RIGHT * 1.7}
        start, end = p["transition"].split("->")
        edge = Arrow(positions[start], positions[end], buff=0.65, color=look().accent)
        nodes = [VGroup(Circle(radius=0.6, color=look().accent if name == p["activeState"] else look().muted),
                        text(name, 34)).move_to(pos) for name, pos in positions.items()]
        return VGroup(edge, *nodes)
    if name == "vector_field":
        a, b, c, d = p["matrix"]
        field = ArrowVectorField(lambda pos: np.array([a * pos[0] + b * pos[1], c * pos[0] + d * pos[1], 0]),
                                 x_range=[-3, 3, 1], y_range=[-2, 2, 1], colors=[look().accent])
        return VGroup(field, text(p.get("label", ""), 24, look().muted).next_to(field, DOWN))
    from .render_stem import STEM_DRAW
    if name in STEM_DRAW:
        return STEM_DRAW[name](p)
    raise ValueError(f"Unknown primitive: {name}")


BODY_W, BODY_H, CAPTION_H = 7.8, 6, 2.6


def frames(t):
    """Seconds as a whole number of video frames. The beat timeline counts frames, never float seconds, so many short
    animations neither drift from the audio nor produce a zero or negative gap."""
    return round(t * config.frame_rate)


def fit_body(body):
    """Scale a visual into the body area and centre it; returns the scale applied (1 when it already fits)."""
    scale = min(1.0, BODY_W / body.width if body.width else 1.0, BODY_H / body.height if body.height else 1.0)
    if scale < 1:
        body.scale(scale)
    body.move_to(UP * 0.7)
    return scale


# Bands of the body area as (centre y, height), all BODY_W wide. Alone, the current picture has FULL. With a stacked
# picture, that one sits at the top and shrinks only as much as it must, to at most TOP_MAX tall, so a free-body
# diagram stays readable; the current picture gets what is left below it, GAP lower.
FULL = (0.7, 6.0)
BODY_TOP, BODY_BOTTOM, TOP_MAX, GAP = 3.7, -2.3, 3.6, 0.2


def stack_bands(above):
    """(top band, lower band) for a natural-size picture that is moving up to the top of a stack."""
    height = min(above.height * min(1.0, BODY_W / above.width if above.width else 1.0), TOP_MAX)
    lower = BODY_TOP - height - GAP - BODY_BOTTOM
    return (BODY_TOP - height / 2, height), (BODY_BOTTOM + lower / 2, lower)
# caption: the sentence left on screen at the end of a beat (None for a screen that was only placed, not played).
Screen = namedtuple("Screen", "top current caption", defaults=(None,))


def fit_into(body, band):
    """Scale a natural-size body (about the origin) to fit band and centre it there; returns (scale, shift)."""
    centre, height = band
    scale = min(1.0, BODY_W / body.width if body.width else 1.0, height / body.height if body.height else 1.0)
    body.scale(scale, about_point=ORIGIN)
    shift = UP * centre - body.get_center()
    body.shift(shift)
    return scale, shift


def _inside(body, band):
    centre, height = band
    eps = 1e-6
    return (body.width <= BODY_W + eps and body.get_top()[1] <= centre + height / 2 + eps
            and body.get_bottom()[1] >= centre - height / 2 - eps)


def _chain_biggest(spec, index):
    from .carry import chain
    beats = spec["beats"]
    magnitudes = [force["magnitude"] for j in chain(spec, index) if beats[j]["visual"]["primitive"] == "free_body"
                  for force in beats[j]["visual"]["params"]["forces"]]
    return max(magnitudes) if magnitudes else None


def _placed(spec, index, band):
    """Beat index's body as drawn at the end of its beat in band. A continue beat reuses the scale and position of the
    beat it continues, so carried parts stay exactly where they were; it refits only when it no longer fits."""
    from .carry import chain
    run = chain(spec, index)
    biggest = _chain_biggest(spec, index)
    placement = None
    for at in run[:run.index(index) + 1]:
        body = primitive(spec["beats"][at]["visual"], biggest)
        if placement is not None:
            body.scale(placement[0], about_point=ORIGIN)
            body.shift(placement[1])
            if _inside(body, band):
                continue_with = placement
            else:
                body = primitive(spec["beats"][at]["visual"], biggest)
                continue_with = fit_into(body, band)
        else:
            continue_with = fit_into(body, band)
        placement = continue_with
    return body


def place_screen(spec, index):
    """What is on screen at the end of beat index: the stacked picture (or None) and the current one, with all parts."""
    from .carry import screen_at
    top, current = screen_at(spec, index)
    if top is None:
        return Screen(None, _placed(spec, current, FULL))
    above = primitive(spec["beats"][top]["visual"], _chain_biggest(spec, top))
    band, lower = stack_bands(above)
    fit_into(above, band)
    return Screen(above, _placed(spec, current, lower))


def caption_mobject(sentence):
    """The caption for one sentence and the scale it needed to fit (1 when it fits at full size)."""
    # No ligatures: karaoke finds each word's glyphs by counting letters, and "fi" must stay two glyphs.
    caption = text(sentence, look().caption_size, width=float("inf"), ligatures=False, wrap_to=7.5)
    scale = min(1.0, 7.5 / caption.width, CAPTION_H / caption.height)
    if scale < 1:
        caption.scale(scale)
    return caption.move_to(DOWN * 4.9), scale


MIN_CAPTION_SCALE = 0.75  # smallest a caption may shrink to stay readable
MAX_CAPTION_PAGES = 3     # past this a sentence is too long to read along with; the model splits it


def caption_pages(sentence):
    """The caption pages for one sentence. A sentence that fits at a readable size is one page; a longer one is halved
    near its middle, at a comma, colon, semicolon or dash where one is close, until every page fits. The audio stays
    one clip: only the caption turns the page. Joining the pages with spaces gives the sentence back."""
    words = sentence.split()
    if len(words) < 2 or caption_mobject(sentence)[1] >= MIN_CAPTION_SCALE:
        return [sentence]
    from .numbers import SCALES, TENS, UNITS
    spoken = {*UNITS, *TENS, *SCALES, "point", "and", "a", "half", "quarter"}

    def number_word(word):
        return word.lower().strip(",;:.") in spoken or word.strip(",;:.").replace(".", "").isdigit()

    middle, best = len(sentence) / 2, None
    for cut in range(1, len(words)):
        left = " ".join(words[:cut])
        clause = left[-1] in ",;:" or words[cut] in ("—", "–")
        # Never between the words of one spoken number: "three hundred | seventy three" reads as two numbers.
        inside_number = not clause and number_word(words[cut - 1]) and number_word(words[cut])
        score = abs(len(left) - middle) / len(sentence) - (0.15 if clause else 0) + (0.3 if inside_number else 0)
        if best is None or score < best[0]:
            best = (score, cut)
    cut = best[1]
    return caption_pages(" ".join(words[:cut])) + caption_pages(" ".join(words[cut:]))


def _caption_words(caption, sentence):
    """Glyph slices of each caption word, or [] if glyphs can't be matched to letters (then no word is lit).

    Text keeps one placeholder glyph per space and newline when ligatures are off (as captions are), and drops
    whitespace otherwise; either way each letter is one glyph, so walk the wrapped text character by character."""
    import re
    shown = str(getattr(caption, "original_text", sentence))
    letters = len(re.sub(r"\s", "", shown))
    keeps_space = len(caption) == len(shown)
    if not keeps_space and len(caption) != letters:
        return []
    slices, at = [], 0
    for match in re.finditer(r"\S+|\s+", shown):
        size = len(match[0])
        if match[0].isspace():
            at += size if keeps_space else 0
            continue
        slices.append(caption[at:at + size])
        at += size
    return slices


def _entrance(body):
    style = look().transition
    if style == "slide":
        return FadeIn(body, shift=LEFT * 0.8)
    if style == "scale":
        return FadeIn(body, scale=0.85)
    return FadeIn(body, shift=UP * 0.15)


def _detach(body):
    """Take a body's parts out of their containers; returns [(key, mobject, container)]. The key (a part's own key, or
    its label) is also set on the mobject so later beats can pair it."""
    out = []
    for label, mobject, container in list(getattr(body, "parts", None) or []):
        mobject.key = getattr(mobject, "key", label)
        # Many primitives name the whole body as a part's container while the part sits deeper (a pedigree's people
        # are in a group inside it). Removing it from the wrong parent did nothing, so the part stayed in the body,
        # faded in twice at once, and a part shown from the start never appeared. Take it from its real parent.
        parent = next((m for m in container.get_family() if mobject in m.submobjects), container)
        parent.remove(mobject)
        out.append((mobject.key, mobject, parent))
    return out


def _words(mobject):
    return [str(getattr(m, "original_text", "")) for m in mobject.get_family() if isinstance(m, Text)]


def _morph(old, new):
    """Animations that turn the old body into the new one: parts with the same key move (duplicate keys pair in order),
    parts only the old one had fade out, and the rest of the body morphs. Returns (animations, new-only parts,
    detached new parts). Both bodies' parts are detached."""
    old_parts, new_parts = _detach(old), _detach(new)
    left = list(old_parts)
    moves, fresh = [], []
    for key, mobject, container in new_parts:
        match = next((item for item in left if item[0] == key), None)
        if match is None:
            fresh.append((key, mobject, container))
        else:
            left.remove(match)
            # A part whose words change (a force's new size) cross-fades: morphing glyphs reads as garbage mid-way.
            same = _words(match[1]) == _words(mobject)
            moves.append((ReplacementTransform if same else FadeTransform)(match[1], mobject))
    # The rest first: a body without parts morphs as a whole (a highlight moving along a byte row).
    return [ReplacementTransform(old, new), *moves, *(FadeOut(m) for _, m, _ in left)], fresh, new_parts


def _word_start(row, k, count):
    """When caption word k of count is spoken in row: from the voice's word timings (mapped by position, since the
    spoken words can differ from the caption), else in proportion to the clip."""
    spoken = row.get("words") or []
    if spoken:
        return spoken[min(len(spoken) - 1, k if len(spoken) == count else k * len(spoken) // count)]["start"]
    return row.get("audioDurationSec", row["durationSec"]) * k / count


def play_beat(scene, spec, index, rows, advance, shown=None):
    """Play beat index of spec and return the Screen it leaves. shown: the Screen the previous beat left (None at the
    start). Under carry "continue" the picture changes in place: carried parts move, never re-fade; under "stack" the
    previous picture moves up and the new one enters below; under "fresh" the screen is cleared first. New parts
    appear on the word that names them, and the caption follows the narration. advance(animations, seconds) plays for
    exactly that long and moves the clock."""
    from .carry import resolve_carry
    from .reveal import reveal_times
    item = look()
    carry = "fresh" if shown is None else resolve_carry(spec)[index]
    screen = place_screen(spec, index)
    current, intro_anims, staged, leaving = screen.current, [], False, []
    if carry == "continue":
        top = shown.top
        intro_anims, reveal, attached = _morph(shown.current, current)
    elif carry == "stack":
        top = screen.top
        if shown.top is not None:
            # The old top leaves first, so it never fades out under the picture rising into its place.
            leaving = [FadeOut(shown.top, shift=UP * 0.4)]
        morph, extra, attached = _morph(shown.current, top)
        intro_anims += morph + [FadeIn(m) for _, m, _ in extra]
        reveal = _detach(current)
        attached = attached + reveal
        # The new picture enters only after the old one has moved up out of its way, so their text never collides.
        staged = True
    else:
        if shown is not None:
            scene.remove(*(m for m in (shown.top, shown.current) if m is not None))
        top = screen.top
        if top is not None:
            scene.add(top)
        reveal = attached = _detach(current)
        intro_anims.append(_entrance(current))
    times = reveal_times([key for key, _, _ in reveal], rows)
    total = frames(sum(row["durationSec"] for row in rows))
    intro = max(1, frames(min(0.5, rows[0]["durationSec"] / 3)))
    events, offset = [], 0.0
    pages = [caption_pages(row["sentence"]) for row in rows]
    for number, row in enumerate(rows):
        events.append((frames(offset), 0, "caption", (number, 0)))
        total_words, before = len(row["sentence"].split()), 0
        for page, text_ in enumerate(pages[number]):
            if page:
                events.append((frames(offset + _word_start(row, before, total_words)), 0, "caption", (number, page)))
            before += len(text_.split())
        if item.caption == "karaoke":
            for k, word in enumerate(row.get("words") or []):
                events.append((frames(offset + word["start"]), 2, "word", (number, k)))
        offset += row["durationSec"]
    early = [mobject for (_, mobject, _), t in zip(reveal, times) if frames(t) <= intro]
    for (_, mobject, _), t in zip(reveal, times):
        if frames(t) > intro:
            events.append((min(frames(t), total - 1), 1, "part", mobject))
    if staged:
        events.append((intro, -1, "enter", None))
    events.sort(key=lambda event: (event[0], event[1]))

    state = {"caption": None, "words": [], "lit": None, "row": None, "page": None, "first": 0}

    def show_caption(number, page=0):
        if state["caption"] is not None:
            scene.remove(state["caption"])
        shown_text = pages[number][page]
        caption, _ = caption_mobject(shown_text)
        first = sum(len(p.split()) for p in pages[number][:page])
        state.update(caption=caption, words=_caption_words(caption, shown_text), lit=None, row=number, page=page,
                     first=first)
        scene.add(caption)

    def light(number, k):
        spoken = rows[number].get("words") or []
        if state["row"] != number or not spoken:
            return
        # Spoken words can differ from the caption (CO2 is voiced "C O 2"): map by position when counts differ.
        count = len(rows[number]["sentence"].split())
        target = k if len(spoken) == count else min(count - 1, k * count // len(spoken))
        local = target - state["first"]
        words = state["words"]
        if not 0 <= local < len(words):
            return  # a word of another page: the page turns on its own event
        if state["lit"] is not None:
            words[state["lit"]].set_color(item.ink)
        words[local].set_color(item.accent)
        state["lit"] = local

    show_caption(0)
    clock = 0
    if leaving:
        lead = max(1, min(frames(0.25), total - intro - 1))
        advance(leaving, lead / config.frame_rate)
        clock = lead
    # One animation per object: a wrapper group would stay in the scene after its children are removed.
    entering = [_entrance(mobject) for mobject in early]
    advance([*intro_anims, *([] if staged else entering)], intro / config.frame_rate)
    clock += intro
    for at, _, kind, payload in events:
        if at > clock:
            advance([], (at - clock) / config.frame_rate)
            clock = at
        if kind == "caption" and payload != (0, 0):
            show_caption(*payload)
        elif kind == "word":
            light(*payload)
        elif kind == "enter" and clock >= total:
            scene.add(current, *early)
        elif kind == "enter":
            fade = max(1, min(frames(0.4), total - clock))
            advance([_entrance(current), *entering], fade / config.frame_rate)
            clock += fade
        elif kind == "part" and clock >= total:
            scene.add(payload)  # no frames left in this beat: show it at once rather than run the clip long
        elif kind == "part":
            fade = max(1, min(frames(0.3), total - clock))
            advance([FadeIn(payload)], fade / config.frame_rate)
            clock += fade
    if total > clock:
        advance([], (total - clock) / config.frame_rate)
    # Put every part back in its body, so the Screen returned is whole and the next beat can move it as one.
    for _, mobject, container in attached:
        scene.remove(mobject)
        container.add(mobject)
    return Screen(top, current, state["caption"])


def header(spec):
    """Series line, title, rule and progress track: the same on every beat of a reel."""
    series = text(f"{spec['series'].upper()}  {spec['episode']} / {spec['total']}", 23, look().muted).move_to(UP * 6.8)
    title = text(spec["title"], 43).next_to(series, DOWN, buff=0.25)
    rule = Line(LEFT * 3.8, RIGHT * 3.8, color=look().accent).next_to(title, DOWN, buff=0.35)
    track = Line(LEFT * 3.8 + DOWN * 7.55, RIGHT * 3.8 + DOWN * 7.55, color=look().track, stroke_width=6)
    return [series, title, rule, track]


class BeatScene(Scene):
    """One beat of a reel, rendered on its own so unchanged beats can be reused. The progress bar is drawn later by
    ffmpeg over the joined clips; the last beat holds for the closing fade, which ffmpeg also draws."""
    spec = None
    timings = None
    beat_index = 0
    is_last = False

    def setup(self):
        self.camera.background_color = use_look(self.spec.get("look")).bg

    def construct(self):
        from .engine import FADE_SEC
        rows = [row for row in self.timings if row["beatIndex"] == self.beat_index]
        self.add(*header(self.spec))

        def advance(animations, seconds):
            # Manim rounds an animation's frame count up (np.arange) but a still frame's down (int()), so the
            # nudge goes opposite ways: either way the clip gets exactly round(seconds * fps) frames.
            if animations:
                self.play(*animations, run_time=seconds - 1e-4, rate_func=linear)
            else:
                self.wait(seconds + 1e-4, frozen_frame=True)
        shown = None
        if self.beat_index > 0:
            from .carry import resolve_carry
            if resolve_carry(self.spec)[self.beat_index] != "fresh":
                # Start from the end of the previous beat, so carried parts are already where they were left.
                shown = place_screen(self.spec, self.beat_index - 1)
                self.add(*(m for m in shown if m is not None))
        play_beat(self, self.spec, self.beat_index, rows, advance, shown)
        if self.is_last:
            self.wait(FADE_SEC + 1e-4, frozen_frame=True)


class SpecScene(Scene):
    """The whole reel as one scene: what the downloadable source renders."""
    spec = None
    timings = None

    def setup(self):
        self.camera.background_color = use_look(self.spec.get("look")).bg

    def construct(self):
        spec, timings = self.spec, self.timings
        duration = sum(row["durationSec"] for row in timings)
        series, title, rule, track = header(spec)
        progress = ValueTracker(0)
        fill = always_redraw(lambda: Line(LEFT * 3.8 + DOWN * 7.55,
            LEFT * 3.8 + RIGHT * max(0.0001, 7.6 * progress.get_value() / duration) + DOWN * 7.55,
            color=look().accent, stroke_width=6))
        self.add(series, title, rule, track, fill)
        clock = {"t": 0.0}

        def advance(animations, seconds):
            clock["t"] += seconds
            # A hair under the frame count, so float error never adds a frame.
            self.play(*animations, progress.animate.set_value(clock["t"]), run_time=seconds - 1e-4, rate_func=linear)

        order = list(dict.fromkeys(row["beatIndex"] for row in timings))
        shown = None
        for index in order:
            rows = [row for row in timings if row["beatIndex"] == index]
            if shown is not None and shown.caption is not None:
                self.remove(shown.caption)
            # Bodies stay: play_beat carries, stacks or clears them.
            shown = play_beat(self, spec, index, rows, advance, shown)
        fill.clear_updaters()
        self.play(*(FadeOut(item) for item in list(self.mobjects)), run_time=1.5)
