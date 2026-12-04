import base64
import hashlib
import io
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

from .engine import FPS, GAP_SEC, apply_say_table, check_sync, sentences

SAMPLE_RATE = 24000
_pipeline = None
_NO_CAPTIONS = set()  # voice servers seen without /dev/captioned_speech in this process


def remote_url():
    """Base URL of an OpenAI-compatible Kokoro server (e.g. Kokoro-FastAPI), or None for local synthesis."""
    return os.environ.get("KOKORO_BASE_URL", "").strip().rstrip("/") or None


def parse_words(timestamps):
    """Kokoro word timestamps -> [{word, start, end}], dropping punctuation-only and malformed entries."""
    words = []
    for item in timestamps if isinstance(timestamps, list) else []:
        try:
            word, start, end = item["word"], float(item["start_time"]), float(item["end_time"])
        except (TypeError, KeyError, ValueError):
            continue
        if isinstance(word, str) and any(ch.isalnum() for ch in word):
            words.append({"word": word, "start": round(start, 3), "end": round(end, 3)})
    return words


def audio_cache_key(spoken, voice, base):
    return hashlib.sha256(json.dumps([spoken, voice, base or "local"], ensure_ascii=False).encode("utf-8")).hexdigest()


def _local_audio(spoken, voice):
    import numpy as np
    from kokoro import KPipeline
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
    chunks, words, offset = [], [], 0.0
    for result in _pipeline(spoken, voice=voice):
        audio = result[2] if isinstance(result, tuple) else getattr(result, "audio", None)
        if audio is None:
            continue
        audio = audio.cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio)
        # KPipeline results carry tokens with start_ts/end_ts (seconds within the chunk) when timing is available.
        for token in getattr(result, "tokens", None) or []:
            start, end = getattr(token, "start_ts", None), getattr(token, "end_ts", None)
            if start is not None and end is not None:
                words.append({"word": token.text, "start_time": offset + start, "end_time": offset + end})
        chunks.append(audio)
        offset += len(audio) / SAMPLE_RATE
    if not chunks:
        raise ValueError("Kokoro returned no audio")
    return np.concatenate(chunks).astype(np.float32), parse_words(words)


def _post(base, url, payload, missing_ok=False):
    """POST JSON to the voice server. With missing_ok, a 404/405/422 returns None instead of raising."""
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("KOKORO_API_KEY", "").strip():
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    timeout = float(os.environ.get("KOKORO_TIMEOUT_SEC", "120"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if missing_ok and error.code in (404, 405, 422):
            return None
        detail = error.read(300).decode("utf-8", "replace")
        raise RuntimeError(f"Remote Kokoro returned HTTP {error.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Remote Kokoro at {base} is unreachable: {getattr(error, 'reason', error)}") from None


def _captioned(base, spoken, voice):
    """Audio plus word timings from Kokoro-FastAPI's /dev/captioned_speech, or None when the server lacks it."""
    import numpy as np
    if base in _NO_CAPTIONS:
        return None
    root = base[:-3] if base.endswith("/v1") else base
    try:
        data = _post(base, f"{root}/dev/captioned_speech",
                     {"model": os.environ.get("KOKORO_MODEL", "kokoro"), "input": spoken, "voice": voice,
                      "response_format": "pcm", "stream": False, "speed": 1.0}, missing_ok=True)
    except RuntimeError as error:
        # A server error or timeout on the /dev endpoint: voice this sentence the plain way, try captions again next.
        print(f"captioned speech failed, using plain speech for this sentence: {error}", flush=True)
        return None
    try:
        reply = json.loads(data) if data is not None else None
        pcm = base64.b64decode(reply["audio"]) if reply else None
    except (ValueError, TypeError, KeyError):
        reply = pcm = None
    if not pcm:
        _NO_CAPTIONS.add(base)
        return None
    # PCM is raw 16-bit little-endian mono at Kokoro's native 24 kHz.
    audio = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
    return audio, parse_words(reply.get("timestamps"))


def _streamed_wav(data):
    """(audio, rate) for a 16-bit PCM WAV whose data length was never filled in (0 or 0xFFFFFFFF, as a server that
    streams its WAV writes it), reading every byte to the end. None for any other file, which soundfile reads."""
    import struct
    import numpy as np
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    offset, fmt = 12, None
    while offset + 8 <= len(data):
        chunk, size = data[offset:offset + 4], struct.unpack("<I", data[offset + 4:offset + 8])[0]
        if chunk == b"fmt ":
            fmt = struct.unpack("<HHIIHH", data[offset + 8:offset + 24])
        elif chunk == b"data":
            if fmt is None or fmt[0] != 1 or fmt[5] != 16 or 0 < size <= len(data) - offset - 8:
                return None  # not 16-bit PCM, or an honest length soundfile handles
            pcm = data[offset + 8:]
            audio = np.frombuffer(pcm[:len(pcm) // (2 * fmt[1]) * 2 * fmt[1]], dtype="<i2").astype(np.float32) / 32768
            return (audio.reshape(-1, fmt[1]) if fmt[1] > 1 else audio), fmt[2]
        offset += 8 + size + (size & 1)
    return None


def _remote_audio(base, spoken, voice):
    import numpy as np
    import soundfile as sf
    captioned = _captioned(base, spoken, voice)
    if captioned is not None:
        return captioned
    data = _post(base, f"{base}/audio/speech", {"model": os.environ.get("KOKORO_MODEL", "kokoro"), "input": spoken,
                                                "voice": voice, "response_format": "wav", "speed": 1.0})
    try:
        audio, rate = _streamed_wav(data) or sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    except Exception:
        raise RuntimeError("Remote Kokoro did not return a readable WAV file") from None
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if rate != SAMPLE_RATE:
        # Linear resample so every clip shares one rate for concatenation and muxing.
        target = round(len(audio) * SAMPLE_RATE / rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, target), np.arange(len(audio)), audio).astype(np.float32)
    return audio, []


def _voiced(base, spoken, voice, cache_dir):
    """(audio, words) for one sentence, from the cache when this exact text and voice were voiced before."""
    import numpy as np
    path = Path(cache_dir) / f"{audio_cache_key(spoken, voice, base)}.npz" if cache_dir else None
    if path and path.exists():
        try:
            with np.load(path) as stored:
                return stored["audio"].astype(np.float32), json.loads(str(stored["words"]))
        except (OSError, ValueError, KeyError):
            pass  # a damaged entry is just voiced again
    audio, words = _remote_audio(base, spoken, voice) if base else _local_audio(spoken, voice)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.stem + ".partial.npz")
        np.savez(partial, audio=audio, words=json.dumps(words))
        os.replace(partial, path)
    return audio, words


def synthesize(spec, voice, work_dir, stop, conn=None, cache_dir=None):
    import numpy as np
    import soundfile as sf
    from .pronounce import for_spec, rewrite
    base = remote_url()
    chosen = for_spec(spec, conn) if conn is not None else {}
    rows = []
    from .heteronyms import protect
    for beat_index, beat in enumerate(spec["beats"]):
        readings = iter(beat.get("readings", []))
        for sentence in sentences(beat["narration"]):
            if stop.is_set():
                raise InterruptedError("Worker is stopping")
            # Words with two readings say the one the script chose; the clean-up and term fixes never see them.
            held, restore = protect(sentence, readings)
            spoken = restore(rewrite(apply_say_table(held), chosen))
            audio, words = _voiced(base, spoken, voice, cache_dir)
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
                         "pacing": duration / audio_sec, "file": filename, "words": words})
    check_sync(rows)
    return rows
