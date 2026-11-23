"""Short multi-beat render for visually checking scene cleanup and the closing fade."""
from worker.render_spec import SpecScene


class TimelineSmoke(SpecScene):
    spec = {
        "series": "Scene cleanup", "episode": 1, "total": 1, "title": "Distinct visuals per beat",
        "beats": [
            {"visual": {"primitive": "byte_row", "params": {"bytes": ["01", "02"], "startAddress": 256}}},
            {"visual": {"primitive": "title_card", "params": {"text": "Only this title should be visible"}}},
            {"visual": {"primitive": "code_block", "params": {"lines": ["only_code_here()", "no_previous_title()"]}}},
            {"visual": {"primitive": "equation", "params": {"expression": "Only the equation remains"}}},
        ],
    }
    timings = [{"beatIndex": index, "segment": segment, "sentence": "A separate visual for this beat.", "durationSec": 1}
               for index, segment in enumerate(["hook", "concept", "walkthrough", "takeaway"])]
