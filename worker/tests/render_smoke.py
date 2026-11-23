"""Fast render exercising all primitives, separate from the full narration pipeline."""
from manim import Scene, FadeIn
from worker.render_spec import primitive

VISUALS = [
    {"primitive": "title_card", "params": {"text": "A visual explanation"}},
    {"primitive": "equation", "params": {"expression": "∇f · u", "label": "Slope in a direction"}},
    {"primitive": "byte_row", "params": {"bytes": ["01", "02", "03", "04"], "startAddress": 256, "highlight": 2}},
    {"primitive": "code_block", "params": {"lines": ["irmovq $10, %rax", "rrmovq %rax, %rbx"], "highlight": 1}},
    {"primitive": "pipeline_grid", "params": {"instructions": ["irmovq", "rrmovq", "addq"], "stages": ["F", "D", "E", "M", "W"], "cycles": 7}},
    {"primitive": "cache_fsm", "params": {"activeState": "M", "transition": "S->M"}},
    {"primitive": "vector_field", "params": {"matrix": [1, 0, 0, 1], "label": "Outward gradient"}},
]


class PrimitiveSmoke(Scene):
    def construct(self):
        for visual in VISUALS:
            body = primitive(visual)
            self.play(FadeIn(body), run_time=0.5)
            self.wait(0.5)
            self.remove(body)
