"""Force checks for the free_body primitive. Pure Python: no Manim.

Angles are in degrees, standard position: 0° points along +x and angles grow counter-clockwise.
An incline rises to the right at inclineDeg.
"""
import math

TOLERANCE_DEG = 1.0


def net_force(forces):
    """(magnitude in N, direction in degrees within [0, 360))."""
    x = sum(f["magnitude"] * math.cos(math.radians(f["angleDeg"])) for f in forces)
    y = sum(f["magnitude"] * math.sin(math.radians(f["angleDeg"])) for f in forces)
    magnitude = math.hypot(x, y)
    if magnitude < 1e-9:
        return 0.0, 0.0
    return magnitude, math.degrees(math.atan2(y, x)) % 360


def _close(a, b):
    return abs((a - b + 180) % 360 - 180) <= TOLERANCE_DEG


def check_free_body(params):
    obj, incline = params["object"], params.get("inclineDeg")
    if obj == "block_on_incline" and incline is None:
        raise ValueError("free_body: block_on_incline needs inclineDeg")
    if obj != "block_on_incline" and incline is not None:
        raise ValueError("free_body: inclineDeg only applies to block_on_incline")
    surface = incline or 0
    forces = params["forces"]
    for name in ("gravity", "normal"):
        if sum(1 for f in forces if f["name"] == name) > 1:
            raise ValueError(f"free_body: only one {name} force")
    for force in forces:
        name, angle = force["name"], force["angleDeg"]
        if name == "gravity" and not _close(angle, 270):
            raise ValueError("free_body: gravity must point straight down (270°)")
        if name == "normal" and not _close(angle, 90 + surface):
            raise ValueError(f"free_body: the normal force must be perpendicular to the surface ({90 + surface:g}°)")
        if name == "friction" and not (_close(angle, surface) or _close(angle, surface + 180)):
            raise ValueError("free_body: friction must point along the surface")
    magnitude, _ = net_force(forces)
    return {"label": "net force", "value": magnitude, "unit": "N", "inputs": [f["magnitude"] for f in forces]}
