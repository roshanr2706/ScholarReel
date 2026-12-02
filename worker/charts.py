"""Data for the bar_chart, scale_bar and preset_graph primitives: tick steps, fixed scales and canonical curves sampled
from closed forms. Pure Python: no Manim."""
import math
from .numbers import fmt


def nice_ticks(lo, hi, n=4):
    """Ticks on a 1-2-5 step covering [lo, hi], about n intervals."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    power = 10 ** math.floor(math.log10(raw))
    step = min((c * power for c in (1, 2, 5, 10)), key=lambda c: abs(math.log(c / raw)))
    start, stop = math.floor(lo / step + 1e-9), math.ceil(hi / step - 1e-9)
    return [round(k * step, 10) for k in range(start, stop + 1)]


# Bar charts ----------------------------------------------------------------------------------------------------

def check_bar_chart(params):
    bars = params["bars"]
    if all(bar["value"] == 0 for bar in bars):
        raise ValueError("bar_chart: every value is 0")
    for bar in bars:
        if bar.get("error", 0) < 0:
            raise ValueError("bar_chart: error must be ≥ 0")
    if params.get("highlight", 0) >= len(bars):
        raise ValueError(f"bar_chart: highlight {params['highlight']} is past the last bar")
    return None


def bar_range(bars):
    lo = min([0.0] + [b["value"] - b.get("error", 0) for b in bars])
    hi = max([0.0] + [b["value"] + b.get("error", 0) for b in bars])
    return nice_ticks(lo, hi)


# Scales --------------------------------------------------------------------------------------------------------

PH_COLORS = ["#d7263d", "#e4572e", "#f0803c", "#f4a259", "#f6c445", "#e9d758", "#bfd96b", "#7fc97f", "#4fb286",
             "#3a9e9b", "#3679a8", "#3d5aa8", "#4b3f9e", "#5b2c8f"]

SCALES = {
    "ph": {"min": 0, "max": 14, "log": False, "unit": None, "title": "pH",
           "bands": [(i, i + 1, None, PH_COLORS[i]) for i in range(14)],
           "ends": ("acidic", "neutral", "basic")},
    "em_spectrum": {"min": 1e-12, "max": 1e3, "log": True, "unit": "m", "title": "wavelength",
                    "bands": [(1e-12, 1e-11, "gamma", "#6c4fd1"), (1e-11, 1e-8, "X-ray", "#5a6fd6"),
                              (1e-8, 4e-7, "UV", "#7a5cc9"), (4e-7, 7e-7, "visible", None),
                              (7e-7, 1e-3, "infrared", "#c2493d"), (1e-3, 0.1, "microwave", "#a86a32"),
                              (0.1, 1e3, "radio", "#7a6a55")]},
    "length": {"min": 1e-10, "max": 1e3, "log": True, "unit": "m", "title": "length",
               "bands": [(1e-10, 1e-6, "nm", "#3a9e9b"), (1e-6, 1e-3, "µm", "#3679a8"), (1e-3, 1, "mm", "#5b5ea6"),
                         (1, 1e3, "m", "#7a5c8f")]},
}

PREFIXES = [(1e-12, "p"), (1e-9, "n"), (1e-6, "µ"), (1e-3, "m"), (1, ""), (1e3, "k")]


def format_si(value, unit):
    """500 nm, 2.5 µm, 3 km; plain numbers when there is no unit."""
    if not unit:
        return fmt(value)
    if value == 0:
        return f"0 {unit}"
    factor, prefix = max((f, p) for f, p in PREFIXES if abs(value) >= f * 0.9999) if abs(value) >= 1e-12 \
        else PREFIXES[0]
    return f"{fmt(value / factor)} {prefix}{unit}"


def scale_for(params):
    kind = params["kind"]
    if kind != "custom_log":
        return SCALES[kind]
    low, high = (params.get("range") or {}).get("min"), (params.get("range") or {}).get("max")
    if low is None or high is None or not 0 < low < high:
        raise ValueError("scale_bar: custom_log needs range with 0 < min < max")
    return {"min": low, "max": high, "log": True, "unit": params.get("unit"), "title": params.get("label") or "",
            "bands": []}


def scale_position(scale, value):
    """0-1 along the bar."""
    if scale["log"]:
        return (math.log10(value) - math.log10(scale["min"])) / (math.log10(scale["max"]) - math.log10(scale["min"]))
    return (value - scale["min"]) / (scale["max"] - scale["min"])


def _short(value):
    """1e5, 2.5e-7, 1000: powers of ten for the very large and very small."""
    if value and (abs(value) >= 1e4 or abs(value) < 1e-3):
        mantissa, exponent = f"{value:e}".split("e")
        return f"{fmt(float(mantissa))}e{int(exponent)}"
    return fmt(value)


def check_scale_bar(params):
    scale = scale_for(params)
    unit = scale["unit"]
    for marker in params["markers"]:
        value = marker["value"]
        if not scale["min"] <= value <= scale["max"] or (scale["log"] and value <= 0):
            shown = f"{_short(value)} {unit}" if unit else _short(value)
            limits = f"{_short(scale['min'])}–{_short(scale['max'])}" + (f" {unit}" if unit else "")
            raise ValueError(f"scale_bar: marker '{marker['label']}' at {shown} is outside the {params['kind']} scale "
                             f"({limits})")
    return None


# Preset graphs -------------------------------------------------------------------------------------------------

def _samples(f, lo, hi, n=160):
    return [(lo + (hi - lo) * i / n, f(lo + (hi - lo) * i / n)) for i in range(n + 1)]


def _ease(a, b, t):
    return a + (b - a) * (1 - math.cos(math.pi * max(0.0, min(1.0, t)))) / 2


def _action_potential(t):
    if t < 0.7:
        return -70.0
    if t < 1.0:
        return _ease(-70, -55, (t - 0.7) / 0.3)
    if t < 1.5:
        return _ease(-55, 40, (t - 1.0) / 0.5)
    if t < 2.3:
        return _ease(40, -80, (t - 1.5) / 0.8)
    return -70 - 10 * math.exp(-(t - 2.3) / 0.5)


HILL_N, P50 = 2.7, 26.0


def hill(p):
    return 100 * p ** HILL_N / (p ** HILL_N + P50 ** HILL_N)


def _enzyme_temperature(t):
    return math.exp((t - 37) / 12) if t <= 37 else max(0.0, 1 - ((t - 37) / 20) ** 2)


def _enzyme_ph(ph):
    return math.exp(-((ph - 7) / 1.3) ** 2 / 2)


K_B, AMU = 1.380649e-23, 1.66053907e-27
N2_MASS = 28 * AMU


def maxwell(v, temperature, mass=N2_MASS):
    a = mass / (2 * K_B * temperature)
    return 4 * math.pi * (a / math.pi) ** 1.5 * v * v * math.exp(-a * v * v)


def most_probable(temperature, mass=N2_MASS):
    return math.sqrt(2 * K_B * temperature / mass)


H, C = 6.62607015e-34, 2.99792458e8
WIEN = 2.897771955e-3


def planck(nm, temperature):
    lam = nm * 1e-9
    return 2 * H * C * C / lam ** 5 / math.expm1(H * C / (lam * K_B * temperature))


def _heating(q):
    for (q0, q1, t0, t1) in ((0, 10, -20, 0), (10, 30, 0, 0), (30, 55, 0, 100), (55, 95, 100, 100), (95, 100, 100, 120)):
        if q <= q1:
            return t0 + (t1 - t0) * (q - q0) / (q1 - q0)
    return 120.0


def _presets():
    out = {}
    out["action_potential"] = {
        "x": {"label": "time", "unit": "ms", "min": 0, "max": 5}, "y": {"label": "membrane potential", "unit": "mV",
                                                                       "min": -90, "max": 50},
        "ticks_x": [0, 1, 2, 3, 4, 5], "ticks_y": [(-70, "−70"), (-55, "−55"), 0, 40],
        "curves": [_samples(_action_potential, 0, 5, 200)], "names": [None],
        "phases": {"resting": {"kind": "span", "x": (0, 0.7)}, "threshold": {"kind": "line", "y": -55},
                   "depolarization": {"kind": "span", "x": (1.0, 1.5)},
                   "repolarization": {"kind": "span", "x": (1.5, 2.3)},
                   "hyperpolarization": {"kind": "span", "x": (2.3, 4.0)}}}
    out["oxygen_dissociation"] = {
        "x": {"label": "pO₂", "unit": "mmHg", "min": 0, "max": 100}, "y": {"label": "hemoglobin saturation", "unit": "%",
                                                                         "min": 0, "max": 100},
        "ticks_x": [0, 26, 40, 100], "ticks_y": [0, 50, 100],
        "curves": [_samples(hill, 0, 100)], "names": [None],
        "phases": {"p50": {"kind": "point", "at": [(P50, 50.0)], "text": "P50 = 26 mmHg"},
                   "tissues": {"kind": "point", "at": [(40, hill(40))], "text": f"tissues: {fmt(hill(40))}%"},
                   "lungs": {"kind": "point", "at": [(100, hill(100))], "text": f"lungs: {fmt(hill(100))}%"}}}
    out["enzyme_temperature"] = {
        "x": {"label": "temperature", "unit": "°C", "min": 0, "max": 70}, "y": {"label": "reaction rate", "min": 0,
                                                                              "max": 1.15},
        "ticks_x": [0, 37, 70], "ticks_y": [],
        "curves": [_samples(_enzyme_temperature, 0, 70)], "names": [None],
        "phases": {"optimum": {"kind": "point", "at": [(37, 1.0)], "text": "optimum 37 °C"},
                   "denaturation": {"kind": "span", "x": (37, 57)}}}
    out["enzyme_ph"] = {
        "x": {"label": "pH", "min": 0, "max": 14}, "y": {"label": "reaction rate", "min": 0, "max": 1.15},
        "ticks_x": [0, 7, 14], "ticks_y": [],
        "curves": [_samples(_enzyme_ph, 0, 14)], "names": [None],
        "phases": {"optimum": {"kind": "point", "at": [(7, 1.0)], "text": "optimum pH 7"},
                   "denaturation": {"kind": "span", "x": (10, 14)}}}
    temps = (300, 800)
    peak = maxwell(most_probable(300), 300)
    out["maxwell_boltzmann"] = {
        "x": {"label": "molecular speed", "unit": "m/s", "min": 0, "max": 2000},
        "y": {"label": "fraction of molecules", "min": 0, "max": 1.15},
        "ticks_x": [0, 1000, 2000], "ticks_y": [],
        "curves": [_samples(lambda v, t=t: maxwell(v, t) / peak, 0, 2000) for t in temps],
        "names": [f"{t} K" for t in temps],
        "phases": {"most_probable": {"kind": "point", "at": [(most_probable(t), maxwell(most_probable(t), t) / peak)
                                                             for t in temps], "text": "most probable speed"},
                   "activation_energy": {"kind": "vline", "x": 1200, "text": "Ea"}}}
    out["heating_curve"] = {
        "x": {"label": "heat added", "min": 0, "max": 100}, "y": {"label": "temperature", "unit": "°C", "min": -40,
                                                                "max": 140},
        "ticks_x": [], "ticks_y": [0, 100],
        "curves": [_samples(_heating, 0, 100, 200)], "names": [None],
        "phases": {"solid": {"kind": "span", "x": (0, 10)}, "melting": {"kind": "span", "x": (10, 30)},
                   "liquid": {"kind": "span", "x": (30, 55)}, "boiling": {"kind": "span", "x": (55, 95)},
                   "gas": {"kind": "span", "x": (95, 100)}}}
    temps = (5000, 4000, 3000)
    top = planck(WIEN / 5000 * 1e9, 5000)
    out["blackbody"] = {
        "x": {"label": "wavelength", "unit": "nm", "min": 100, "max": 3000},
        "y": {"label": "spectral radiance", "min": 0, "max": 1.15},
        "ticks_x": [100, 1000, 2000, 3000], "ticks_y": [],
        "curves": [_samples(lambda nm, t=t: planck(nm, t) / top, 100, 3000, 200) for t in temps],
        "names": [f"{t} K" for t in temps],
        "phases": {"visible": {"kind": "band", "x": (380, 750)},
                   "peak": {"kind": "point", "at": [(WIEN / t * 1e9, planck(WIEN / t * 1e9, t) / top) for t in temps],
                            "text": "λmax = b / T"}}}
    return out


PRESETS = _presets()


def check_preset_graph(params):
    kind, phase = params["kind"], params.get("highlight")
    if phase is not None and phase not in PRESETS[kind]["phases"]:
        names = ", ".join(PRESETS[kind]["phases"])
        raise ValueError(f"preset_graph: {kind} has no phase '{phase}'; use one of {names}")
    return None
