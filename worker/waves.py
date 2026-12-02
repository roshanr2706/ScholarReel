"""Waves the primitives draw: travelling, standing and superposed. Pure Python: no Manim."""
import math


def standing_wavelength(length, harmonic):
    return 2 * length / harmonic


def superpose_amplitude(a1, l1, a2, l2, phase_deg):
    """The largest displacement the sum ever reaches. Equal wavelengths add as phasors; different ones are sampled
    over many wavelengths, where the beats reach their peak."""
    phase = math.radians(phase_deg)
    if math.isclose(l1, l2, rel_tol=1e-9):
        return abs(complex(a1, 0) + a2 * complex(math.cos(phase), math.sin(phase)))
    span = 40 * max(l1, l2)
    return max(abs(a1 * math.sin(2 * math.pi * x / l1) + a2 * math.sin(2 * math.pi * x / l2 + phase))
               for x in (span * i / 20000 for i in range(20001)))


def check_wave(params):
    mode = params["mode"]
    if mode in ("traveling", "superpose") and "wavelength" not in params:
        raise ValueError("wave: traveling and superpose need wavelength")
    if mode == "standing" and not ("length" in params and "harmonic" in params):
        raise ValueError("wave: standing needs length and harmonic")
    if mode == "superpose" and "second" not in params:
        raise ValueError("wave: superpose needs second")
    if "frequency" in params and mode != "traveling":
        raise ValueError("wave: give frequency only for traveling")
    if mode == "traveling":
        if "frequency" not in params:
            return None
        return {"label": "speed", "value": params["frequency"] * params["wavelength"], "unit": "m/s",
                "inputs": [params["frequency"], params["wavelength"], params["amplitude"]]}
    if mode == "standing":
        return {"label": "wavelength", "value": standing_wavelength(params["length"], params["harmonic"]), "unit": "m",
                "inputs": [params["length"], params["amplitude"]]}
    second = params["second"]
    value = superpose_amplitude(params["amplitude"], params["wavelength"], second["amplitude"], second["wavelength"],
                                second.get("phaseDeg", 0))
    return {"label": "resultant amplitude", "value": value, "unit": "m",
            "inputs": [params["amplitude"], second["amplitude"], params["wavelength"], second["wavelength"]]}


def wave_samples(params, n=240):
    """{"span", "curves": [[(x, y)]], "nodes": [x], "antinodes": [x], "wavelength"}. Curve 0 is the main curve (the
    sum when superposed, the upper envelope when standing)."""
    mode, a = params["mode"], params["amplitude"]
    if mode == "standing":
        length, harmonic = params["length"], params["harmonic"]
        xs = [length * i / n for i in range(n + 1)]
        top = [(x, a * math.sin(harmonic * math.pi * x / length)) for x in xs]
        return {"span": length, "curves": [top, [(x, -y) for x, y in top]], "wavelength": 2 * length / harmonic,
                "nodes": [length * k / harmonic for k in range(harmonic + 1)],
                "antinodes": [length * (k + 0.5) / harmonic for k in range(harmonic)]}
    wavelength = params["wavelength"]
    if mode == "traveling":
        span = 2.25 * wavelength
        xs = [span * i / n for i in range(n + 1)]
        return {"span": span, "curves": [[(x, a * math.sin(2 * math.pi * x / wavelength)) for x in xs]],
                "wavelength": wavelength, "nodes": [], "antinodes": []}
    second = params["second"]
    phase = math.radians(second.get("phaseDeg", 0))
    span = 2 * max(wavelength, second["wavelength"])
    xs = [span * i / n for i in range(n + 1)]
    one = [(x, a * math.sin(2 * math.pi * x / wavelength)) for x in xs]
    two = [(x, second["amplitude"] * math.sin(2 * math.pi * x / second["wavelength"] + phase)) for x in xs]
    total = [(x, y1 + y2) for (x, y1), (_, y2) in zip(one, two)]
    return {"span": span, "curves": [total, one, two], "wavelength": wavelength, "nodes": [], "antinodes": []}
