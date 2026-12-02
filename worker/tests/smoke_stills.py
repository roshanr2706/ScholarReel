"""Still PNGs of every primitive example, one per look, for looking at fit and labels by eye.

python worker/tests/smoke_stills.py OUT_DIR [look ...] [--only name,name] [--sheet]
Writes OUT_DIR/<look>/<name>.png at 540x960 with the visual fitted into the body area, and with --sheet one contact
sheet per look. Needs Manim.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from manim import Scene, tempconfig  # noqa: E402
from worker.looks import LOOKS, use_look  # noqa: E402
from worker.render_spec import fit_body, primitive  # noqa: E402

EXAMPLES = json.loads((ROOT / "shared" / "primitive-examples.json").read_text(encoding="utf-8"))


def still(visual, look_name, path):
    from PIL import Image

    class Still(Scene):
        def construct(self):
            self.camera.background_color = use_look(look_name).bg
            body = primitive(visual)
            fit_body(body)
            self.add(body)

    with tempconfig({"pixel_width": 540, "pixel_height": 960, "frame_rate": 15, "write_to_movie": False,
                     "save_last_frame": False, "disable_caching": True, "verbosity": "ERROR", "progress_bar": "none"}):
        scene = Still()
        scene.render()
        Image.fromarray(scene.renderer.get_frame()).save(path)


def main(argv):
    out = Path(argv[0])
    looks = [a for a in argv[1:] if a in LOOKS] or list(LOOKS)
    only = next((a.split("=", 1)[1] for a in argv if a.startswith("--only=")), None)
    names = only.split(",") if only else list(EXAMPLES)
    for look_name in looks:
        folder = out / look_name
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            still(EXAMPLES[name]["visual"], look_name, folder / f"{name}.png")
        if "--sheet" in argv:
            from PIL import Image
            tiles = [Image.open(folder / f"{name}.png").crop((0, 0, 540, 700)) for name in names]
            columns = 4
            rows = (len(tiles) + columns - 1) // columns
            sheet = Image.new("RGB", (columns * 270, rows * 350))
            for index, tile in enumerate(tiles):
                sheet.paste(tile.resize((270, 350)), ((index % columns) * 270, (index // columns) * 350))
            sheet.save(out / f"sheet-{look_name}.png")
    use_look(None)


if __name__ == "__main__":
    main(sys.argv[1:])
