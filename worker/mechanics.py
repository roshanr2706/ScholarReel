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


# Vector addition -----------------------------------------------------------------------------------------------

def resultant(vectors):
    """(magnitude, direction in degrees within [0, 360)) of the vector sum."""
    x = sum(v["magnitude"] * math.cos(math.radians(v["angleDeg"])) for v in vectors)
    y = sum(v["magnitude"] * math.sin(math.radians(v["angleDeg"])) for v in vectors)
    magnitude = math.hypot(x, y)
    if magnitude < 1e-9:
        return 0.0, 0.0
    return magnitude, math.degrees(math.atan2(y, x)) % 360


def check_vector_add(params):
    magnitude, _ = resultant(params["vectors"])
    return {"label": "resultant", "value": magnitude, "unit": params["unit"],
            "inputs": [v["magnitude"] for v in params["vectors"]]}


# Projectiles ---------------------------------------------------------------------------------------------------

def trajectory(v0, angle_deg, height=0.0, g=9.81, n=80):
    """Range, apex and flight time; the flight time is the positive root of h + v·sinθ·t − ½gt² = 0."""
    theta = math.radians(angle_deg)
    vx, vy = v0 * math.cos(theta), v0 * math.sin(theta)
    flight = (vy + math.sqrt(vy * vy + 2 * g * height)) / g
    apex_t = vy / g
    points = [(vx * t, height + vy * t - g * t * t / 2) for t in (flight * i / n for i in range(n + 1))]
    return {"range": vx * flight, "max_height": height + vy * vy / (2 * g), "apex_x": vx * apex_t,
            "flight_time": flight, "points": points}


PROJECTILE_FIND = {"range": ("range", "m"), "max_height": ("max height", "m"), "flight_time": ("flight time", "s")}


def check_projectile(params):
    height = params.get("height", 0)
    if params["angleDeg"] == 0 and height == 0:
        raise ValueError("projectile: launched flat from the ground it never leaves it")
    path = trajectory(params["v0"], params["angleDeg"], height, params.get("g", 9.81))
    find = params.get("find", "range")
    label, unit = PROJECTILE_FIND[find]
    others = [path[k] for k in PROJECTILE_FIND if k != find]
    return {"label": label, "value": path[find], "unit": unit,
            "inputs": [params["v0"], params["angleDeg"], height, params.get("g", 9.81), *others]}


# Collisions ----------------------------------------------------------------------------------------------------

def collide(m1, v1, m2, v2, kind):
    """(v1', v2', kinetic energy lost) for a head-on collision along one line."""
    if kind == "perfectly_inelastic":
        v = (m1 * v1 + m2 * v2) / (m1 + m2)
        after = (v, v)
    else:
        after = (((m1 - m2) * v1 + 2 * m2 * v2) / (m1 + m2), ((m2 - m1) * v2 + 2 * m1 * v1) / (m1 + m2))
    lost = (m1 * v1 ** 2 + m2 * v2 ** 2 - m1 * after[0] ** 2 - m2 * after[1] ** 2) / 2
    return after[0], after[1], max(0.0, lost)


def check_collision(params):
    (a, b), kind = params["bodies"], params["type"]
    if a["velocity"] <= b["velocity"]:
        raise ValueError("collision: body 1 must move toward body 2 (v1 > v2; right is positive)")
    v1, v2, lost = collide(a["mass"], a["velocity"], b["mass"], b["velocity"], kind)
    find = params.get("find", "v2")
    value, other = (v1, v2) if find == "v1" else (v2, v1)
    body = a if find == "v1" else b
    label = "final velocity" if kind == "perfectly_inelastic" else f"final velocity of {body['label']}"
    momentum = a["mass"] * a["velocity"] + b["mass"] * b["velocity"]
    return {"label": label, "value": value, "unit": "m/s",
            "inputs": [a["mass"], b["mass"], a["velocity"], b["velocity"], other, momentum, lost]}


# Energy bars ---------------------------------------------------------------------------------------------------

ENERGY_KINDS = ("KE", "PEg", "PEs", "thermal")


def energy_total(snapshot):
    return sum(snapshot.get(kind, 0) for kind in ENERGY_KINDS)


def check_energy_bars(params):
    snapshots = params["snapshots"]
    first = energy_total(snapshots[0])
    largest = max(energy_total(s) for s in snapshots)
    for snapshot in snapshots[1:]:
        expected = first + snapshot.get("work", 0)
        total = energy_total(snapshot)
        if abs(total - expected) > max(0.02 * largest, 0.5):
            raise ValueError(f"energy_bars: '{snapshot['label']}' totals {total:g} J, but the first snapshot's {first:g} J "
                             f"plus {snapshot.get('work', 0):g} J of work should give {expected:g} J; energy must go "
                             "somewhere, such as thermal")
    inputs = [s.get(k, 0) for s in snapshots for k in ENERGY_KINDS] + [s.get("work", 0) for s in snapshots]
    return {"label": "total energy", "value": first, "unit": "J", "inputs": inputs}


# Oscillators ---------------------------------------------------------------------------------------------------

def oscillator_state(phase):
    """Displacement, velocity and acceleration as -1, 0 or 1 times their maxima, for x = A cos ωt (positive is right).
    At 0 the mass is at +A, at rest, pulled back toward the centre."""
    return {"0": {"x": 1, "v": 0, "a": -1}, "quarter": {"x": 0, "v": -1, "a": 0},
            "half": {"x": -1, "v": 0, "a": 1}, "three_quarter": {"x": 0, "v": 1, "a": 0}}[phase]


def check_oscillator(params):
    if params["kind"] == "spring" and "amplitudeDeg" in params:
        raise ValueError("oscillator: a spring takes amplitude in m, not amplitudeDeg")
    if params["kind"] == "pendulum" and "amplitude" in params:
        raise ValueError("oscillator: a pendulum takes amplitudeDeg, not amplitude")
