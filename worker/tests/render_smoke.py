"""Fast render exercising all primitives in every look, separate from the full narration pipeline."""
import json
from pathlib import Path
from manim import Scene, FadeIn
from worker.looks import use_look
from worker.render_spec import SpecScene, fit_body, primitive

EXAMPLES = json.loads((Path(__file__).resolve().parents[2] / "shared" / "primitive-examples.json").read_text(encoding="utf-8"))
VISUALS = [example["visual"] for example in EXAMPLES.values()]


class PrimitiveSmoke(Scene):
    look = "night"

    def setup(self):
        self.camera.background_color = use_look(self.look).bg

    def construct(self):
        for visual in VISUALS:
            body = primitive(visual)
            fit_body(body)
            self.play(FadeIn(body), run_time=0.5)
            self.wait(0.5)
            self.remove(body)


class PrimitiveSmokeNight(PrimitiveSmoke):
    look = "night"


class PrimitiveSmokePaper(PrimitiveSmoke):
    look = "paper"


class PrimitiveSmokeChalk(PrimitiveSmoke):
    look = "chalk"


class PrimitiveSmokeBold(PrimitiveSmoke):
    look = "bold"


def _carry_reel():
    """An equation, then a free-body diagram stacked under it that gains a force in place."""
    import copy
    forces = copy.deepcopy(EXAMPLES["free_body"]["visual"])
    fewer = copy.deepcopy(forces)
    fewer["params"]["forces"] = fewer["params"]["forces"][:2]
    fewer["params"].pop("showNet", None)
    fewer["params"].pop("claimed", None)
    beats = [(EXAMPLES["equation"]["visual"], None), (fewer, "stack"), (forces, "continue")]
    spec = {"series": "Smoke", "episode": 1, "total": 1, "title": "Carry", "hookStyle": "puzzle", "topics": ["x"],
            "beats": []}
    for visual, carry in beats:
        beat = {"segment": "concept", "narration": "A sentence about this picture.", "visual": visual}
        if carry:
            beat["carry"] = carry
        spec["beats"].append(beat)
    timings = [{"beatIndex": i, "sentence": "A sentence about this picture.", "durationSec": 1.5,
                "audioDurationSec": 1.3, "words": []} for i in range(len(beats))]
    return spec, timings


class CarrySmoke(SpecScene):
    """Carried and stacked visuals: render with manim -ql worker/tests/render_smoke.py CarrySmoke."""
    spec, timings = _carry_reel()
