"""Fast render exercising all primitives, separate from the full narration pipeline."""
import json
from pathlib import Path
from manim import Scene, FadeIn
from worker.render_spec import primitive

EXAMPLES = json.loads((Path(__file__).resolve().parents[2] / "shared" / "primitive-examples.json").read_text(encoding="utf-8"))
VISUALS = [example["visual"] for example in EXAMPLES.values()]


class PrimitiveSmoke(Scene):
    def construct(self):
        for visual in VISUALS:
            body = primitive(visual)
            if body.width > 7.8:
                body.scale_to_fit_width(7.8)
            if body.height > 6:
                body.scale_to_fit_height(6)
            self.play(FadeIn(body), run_time=0.5)
            self.wait(0.5)
            self.remove(body)
