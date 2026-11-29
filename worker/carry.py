"""How each beat follows the previous one, and what is on screen when. Pure Python: beat indexes, never mobjects.

continue: the same picture stays and changes in place.
stack:    the previous picture moves to a top band; the new one fills the rest (at most two on screen).
fresh:    a cleared screen and a new picture.
"""

CARRIES = ("continue", "stack", "fresh")


def resolve_carry(spec):
    """One carry per beat. Beat 0 is always fresh; a missing carry continues an identical visual, else is fresh."""
    beats = spec["beats"]
    resolved = []
    for index, beat in enumerate(beats):
        carry = beat.get("carry")
        if index == 0:
            carry = "fresh"
        elif carry not in CARRIES:
            carry = "continue" if beat["visual"] == beats[index - 1]["visual"] else "fresh"
        resolved.append(carry)
    return resolved


def screen_at(spec, index):
    """(top, current) beat indexes on screen during beat index."""
    top = current = None
    for at, carry in enumerate(resolve_carry(spec)[:index + 1]):
        if carry == "fresh":
            top = None
        elif carry == "stack":
            top = current
        current = at
    return top, current


def screen_before(spec, index):
    """(top, current) on screen when beat index starts: what the previous beat left."""
    return (None, None) if index == 0 else screen_at(spec, index - 1)


def chain(spec, index):
    """The run of beats joined by continue that contains index."""
    carries = resolve_carry(spec)
    start = end = index
    while start > 0 and carries[start] == "continue":
        start -= 1
    while end + 1 < len(carries) and carries[end + 1] == "continue":
        end += 1
    return list(range(start, end + 1))


def depends_on(spec, index):
    """Beats whose visual or carry change how beat index looks: its continue chain, and the chain of any picture
    stacked above it."""
    top, _ = screen_at(spec, index)
    beats = set(chain(spec, index))
    if top is not None:
        beats |= set(chain(spec, top))
    return sorted(beats)


def carry_problems(spec):
    beats = spec["beats"]
    problems = []
    for index, carry in enumerate(resolve_carry(spec)):
        if index and carry == "continue":
            before, now = beats[index - 1]["visual"]["primitive"], beats[index]["visual"]["primitive"]
            if before != now:
                problems.append(f'beat {index}: carry "continue" needs the same visual type as beat {index - 1} '
                                f'({before}), not {now}; continue only changes the picture of the beat right before, '
                                'so use "stack" or "fresh"')
    return problems
