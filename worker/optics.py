"""Thin lenses and spherical mirrors for the ray_diagram primitive. Pure Python: no Manim.

Converging lenses and concave mirrors have f > 0, diverging lenses and convex mirrors f < 0, and 1/f = 1/do + 1/di.
A positive di is a real image: past a lens, in front of a mirror.
"""
from .numbers import fmt

CONVERGING = {"converging_lens", "concave_mirror"}
MIRRORS = {"concave_mirror", "convex_mirror"}
MAX_RATIO = 10


def signed_focal(element, focal):
    return focal if element in CONVERGING else -focal


def image(element, f, do, ho):
    """f signed. {"di", "m", "hi", "real", "upright"}."""
    if abs(do - f) < 1e-9 * max(1.0, abs(f)):
        raise ValueError("ray_diagram: the object is at the focal point, so no image forms")
    di = 1 / (1 / f - 1 / do)
    m = -di / do
    return {"di": di, "m": m, "hi": m * ho, "real": di > 0, "upright": m > 0}


def image_x(element, di):
    """Where the image sits on the axis with the element at 0 and the object on the left."""
    return -di if element in MIRRORS else di


RAY_FIND = {"image_distance": ("image distance", "di", True), "magnification": ("magnification", "m", False),
            "image_height": ("image height", "hi", True)}


def check_ray_diagram(params):
    element, unit = params["element"], params.get("unit", "cm")
    f = signed_focal(element, params["focal"])
    do, ho = params["objectDistance"], params["objectHeight"]
    result = image(element, f, do, ho)
    ratio = abs(result["di"]) / do
    if ratio > MAX_RATIO:
        raise ValueError(f"ray_diagram: the image is {round(ratio)}× farther than the object; move the object away "
                         "from the focal point")
    label, key, has_unit = RAY_FIND[params.get("find", "image_distance")]
    inputs = [params["focal"], do, ho, abs(result["di"]), abs(result["m"]), abs(result["hi"])]
    return {"label": label, "value": result[key], "unit": unit if has_unit else None, "inputs": inputs}


def describe(result, unit):
    """'30 cm, real, inverted, 2× bigger'."""
    m = abs(result["m"])
    size = "same size" if abs(m - 1) < 1e-6 else (f"{fmt(m)}× bigger" if m > 1 else f"{fmt(m)}× the size")
    return (f"{fmt(abs(result['di']))} {unit}, {'real' if result['real'] else 'virtual'}, "
            f"{'upright' if result['upright'] else 'inverted'}, {size}")
