"""Visual looks for reels. Renderers read colours and fonts from the active look at draw time, never at import."""
from dataclasses import dataclass
import hashlib


@dataclass(frozen=True)
class Look:
    name: str
    bg: str
    ink: str
    muted: str
    accent: str
    curves: tuple
    track: str
    serif: str
    sans: str
    mono: str
    caption: str          # "sentence" or "karaoke"
    caption_size: int
    transition: str       # "fade_up", "slide" or "scale"
    panel: str = "#0F172A"  # fill behind objects (blocks, ramps)
    weight: str = "NORMAL"

    @property
    def body_font(self):
        return self.serif if self.name in ("night", "paper") else self.sans

    @property
    def stages(self):
        """Five distinct colours for step-by-step grids."""
        return (*self.curves, self.ink, self.muted)


LOOKS = {
    "night": Look("night", "#080B10", "#FFFFFF", "#94A3B8", "#38BDF8", ("#38BDF8", "#34D399", "#FBBF24"), "#334155",
                  "CMU Serif", "DejaVu Sans", "JetBrains Mono", "sentence", 28, "fade_up"),
    "paper": Look("paper", "#F5F1E8", "#1F2937", "#4B5563", "#0F766E", ("#0F766E", "#B45309", "#7C3AED"), "#D6CFC0",
                  "CMU Serif", "DejaVu Sans", "JetBrains Mono", "sentence", 28, "slide", "#E7E0D0"),
    "chalk": Look("chalk", "#1E3A2F", "#F1F5F0", "#B7C9BE", "#FDE68A", ("#FDE68A", "#F9A8D4", "#93C5FD"), "#2F5243",
                  "CMU Serif", "Comic Neue", "JetBrains Mono", "karaoke", 30, "fade_up", "#24463A"),
    "bold": Look("bold", "#000000", "#FFFFFF", "#A3A3A3", "#A3E635", ("#A3E635", "#F472B6", "#38BDF8"), "#262626",
                 "CMU Serif", "DejaVu Sans", "JetBrains Mono", "karaoke", 36, "scale", "#111111", "BOLD"),
}
_active = LOOKS["night"]


def pick_look(series):
    """The same series always gets the same look, so every episode matches."""
    digest = hashlib.sha256(series.strip().casefold().encode("utf-8")).digest()
    return list(LOOKS)[int.from_bytes(digest[:4], "big") % len(LOOKS)]


def use_look(name):
    global _active
    _active = LOOKS.get(name or "night", LOOKS["night"])
    return _active


def look():
    return _active


def _luminance(color):
    channels = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    """WCAG contrast ratio of two #RRGGBB colours."""
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)
