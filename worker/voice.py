import math
from .engine import FPS, GAP_SEC, apply_say_table, check_sync, sentences

_pipeline = None


def synthesize(spec, voice, work_dir, stop):
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
    rows = []
    for beat_index, beat in enumerate(spec["beats"]):
        for sentence in sentences(beat["narration"]):
            if stop.is_set():
                raise InterruptedError("Worker is stopping")
            spoken = apply_say_table(sentence)
            chunks = [audio.cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio)
                      for _, _, audio in _pipeline(spoken, voice=voice)]
            if not chunks:
                raise ValueError("Kokoro returned no audio")
            audio = np.concatenate(chunks).astype(np.float32)
            audio_sec = len(audio) / 24000
            if audio_sec <= 0:
                raise ValueError("Kokoro returned empty audio")
            # Quantize every beat to whole video frames; mux uses these exact padded WAVs.
            duration = math.ceil((audio_sec + GAP_SEC) * FPS) / FPS
            padded = np.pad(audio, (0, round(duration * 24000) - len(audio)))
            filename = f"{len(rows):03}.wav"
            sf.write(work_dir / filename, padded, 24000, subtype="PCM_16")
            rows.append({"beatIndex": beat_index, "segment": beat["segment"], "sentence": sentence,
                         "say": spoken, "audioDurationSec": audio_sec, "durationSec": duration,
                         "pacing": duration / audio_sec, "file": filename})
    check_sync(rows)
    return rows
