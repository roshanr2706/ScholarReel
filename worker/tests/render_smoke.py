"""Fast render exercising all primitives in every look, separate from the full narration pipeline."""
import json
from pathlib import Path
from manim import Scene, FadeIn
from worker.looks import use_look
from worker.render_spec import fit_body, primitive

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
