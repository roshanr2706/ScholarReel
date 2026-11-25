import io
import json
import math
import os
import urllib.error
import urllib.request

from .engine import FPS, GAP_SEC, apply_say_table, check_sync, sentences

SAMPLE_RATE = 24000
_pipeline = None


def remote_url():
    """Base URL of an OpenAI-compatible Kokoro server (e.g. Kokoro-FastAPI), or None for local synthesis."""
    return os.environ.get("KOKORO_BASE_URL", "").strip().rstrip("/") or None


def _local_audio(spoken, voice):
    import numpy as np
    from kokoro import KPipeline
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
    chunks = [audio.cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio)
              for _, _, audio in _pipeline(spoken, voice=voice)]
    if not chunks:
        raise ValueError("Kokoro returned no audio")
    return np.concatenate(chunks).astype(np.float32)


def _remote_audio(base, spoken, voice):
    import numpy as np
    import soundfile as sf
    body = json.dumps({"model": os.environ.get("KOKORO_MODEL", "kokoro"), "input": spoken, "voice": voice,
                       "response_format": "wav", "speed": 1.0}).encode()
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("KOKORO_API_KEY", "").strip():
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{base}/audio/speech", data=body, headers=headers, method="POST")
    timeout = float(os.environ.get("KOKORO_TIMEOUT_SEC", "120"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read(300).decode("utf-8", "replace")
        raise RuntimeError(f"Remote Kokoro returned HTTP {error.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Remote Kokoro at {base} is unreachable: {getattr(error, 'reason', error)}") from None
    try:
        audio, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    except Exception:
        raise RuntimeError("Remote Kokoro did not return a readable WAV file") from None
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if rate != SAMPLE_RATE:
        # Linear resample so every clip shares one rate for concatenation and muxing.
        target = round(len(audio) * SAMPLE_RATE / rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, target), np.arange(len(audio)), audio).astype(np.float32)
    return audio


def synthesize(spec, voice, work_dir, stop, conn=None):
    import numpy as np
    import soundfile as sf
    from .pronounce import for_spec, rewrite
    base = remote_url()
    chosen = for_spec(spec, conn) if conn is not None else {}
    rows = []
    for beat_index, beat in enumerate(spec["beats"]):
        for sentence in sentences(beat["narration"]):
            if stop.is_set():
                raise InterruptedError("Worker is stopping")
            spoken = rewrite(apply_say_table(sentence), chosen)
            audio = _remote_audio(base, spoken, voice) if base else _local_audio(spoken, voice)
            audio_sec = len(audio) / SAMPLE_RATE
            if audio_sec <= 0:
                raise ValueError("Kokoro returned empty audio")
            # Quantize every beat to whole video frames; mux uses these exact padded WAVs.
            duration = math.ceil((audio_sec + GAP_SEC) * FPS) / FPS
            padded = np.pad(audio, (0, round(duration * SAMPLE_RATE) - len(audio)))
            filename = f"{len(rows):03}.wav"
            sf.write(work_dir / filename, padded, SAMPLE_RATE, subtype="PCM_16")
            rows.append({"beatIndex": beat_index, "segment": beat["segment"], "sentence": sentence,
                         "say": spoken, "audioDurationSec": audio_sec, "durationSec": duration,
                         "pacing": duration / audio_sec, "file": filename})
    check_sync(rows)
    return rows
