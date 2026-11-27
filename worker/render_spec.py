"""Fixed Manim primitives. All generated strings are drawn as plain text."""
import textwrap
import numpy as np
from manim import (
    Scene, VGroup, Text, Line, Rectangle, RoundedRectangle, Circle, Arrow, ArrowVectorField,
    FadeIn, FadeOut, ValueTracker, always_redraw, config, linear,
    UP, DOWN, LEFT, RIGHT,
)
from .looks import look, use_look

config.frame_width = 9
config.frame_height = 16


def text(value, size=32, color=None, mono=False, width=7.5):
    color = color or look().ink
    wrapped = "\n".join(textwrap.wrap(value, 34 if not mono else 30, replace_whitespace=False))
    obj = Text(wrapped, font=look().mono if mono else look().body_font, font_size=size, color=color,
               disable_ligatures=mono, line_spacing=0.8, weight="NORMAL" if mono else look().weight)
    if obj.width > width:
        obj.scale_to_fit_width(width)
    return obj


def primitive(visual):
    name, p = visual["primitive"], visual["params"]
    if name == "title_card":
        return VGroup(text(p["text"], 46))
    if name == "equation":
        if p.get("formula"):
            from .render_stem import draw_equation
            return draw_equation(p)
        items = [text(p["expression"], 42)]
        if p.get("label"):
            items.append(text(p["label"], 26, look().muted))
        return VGroup(*items).arrange(DOWN, buff=0.5)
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


class SpecScene(Scene):
    spec = None
    timings = None

    def setup(self):
        self.camera.background_color = use_look(self.spec.get("look")).bg

    def construct(self):
        spec, timings = self.spec, self.timings
        duration = sum(row["durationSec"] for row in timings)
        series = text(f"{spec['series'].upper()}  {spec['episode']} / {spec['total']}", 23, look().muted).move_to(UP * 6.8)
        title = text(spec["title"], 43).next_to(series, DOWN, buff=0.25)
        rule = Line(LEFT * 3.8, RIGHT * 3.8, color=look().accent).next_to(title, DOWN, buff=0.35)
        progress = ValueTracker(0)
        track = Line(LEFT * 3.8 + DOWN * 7.55, RIGHT * 3.8 + DOWN * 7.55, color=look().track, stroke_width=6)
        fill = always_redraw(lambda: Line(LEFT * 3.8 + DOWN * 7.55,
            LEFT * 3.8 + RIGHT * max(0.0001, 7.6 * progress.get_value() / duration) + DOWN * 7.55,
            color=look().accent, stroke_width=6))
        self.add(series, title, rule, track, fill)
        elapsed = 0
        for index, row in enumerate(timings):
            beat = spec["beats"][row["beatIndex"]]
            body = primitive(beat["visual"])
            if body.width > 7.8: body.scale_to_fit_width(7.8)
            if body.height > 6: body.scale_to_fit_height(6)
            body.move_to(UP * 0.7)
            badge = text(row["segment"].upper(), 19, look().accent, True).move_to(DOWN * 3.3)
            caption = text(row["sentence"], 28).move_to(DOWN * 4.9)
            if caption.height > 2.6: caption.scale_to_fit_height(2.6)
            elapsed += row["durationSec"]
            reveal = min(0.5, row["durationSec"] / 3)
            self.add(badge, caption)
            # Animate the group itself so Scene.remove(body) removes every visual.
            # Animating its children separately leaves those children in the scene.
            self.play(FadeIn(body, shift=UP * 0.15),
                      progress.animate.set_value(elapsed - row["durationSec"] + reveal), run_time=reveal, rate_func=linear)
            self.play(progress.animate.set_value(elapsed), run_time=row["durationSec"] - reveal, rate_func=linear)
            if index < len(timings) - 1:
                self.remove(body, badge, caption)
        fill.clear_updaters()
        self.play(*(FadeOut(item) for item in list(self.mobjects)), run_time=1.5)
