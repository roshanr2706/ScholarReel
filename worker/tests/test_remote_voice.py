import base64
import io
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

try:
    import numpy as np
    import soundfile as sf
except ImportError:  # The worker image has both; skip on hosts without audio libraries.
    np = sf = None

from worker import voice


def _wav(seconds, rate):
    buffer = io.BytesIO()
    t = np.arange(int(seconds * rate)) / rate
    sf.write(buffer, (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


@unittest.skipIf(sf is None, "numpy/soundfile not installed")
class StreamedWavTests(unittest.TestCase):
    """A server that streams its WAV never fills in the data length; every byte to the end is still the audio."""
    def test_unfilled_lengths_read_every_sample(self):
        honest = _wav(0.5, 24000)
        data_at = honest.index(b"data")
        for size in (b"\x00\x00\x00\x00", b"\xff\xff\xff\xff"):
            with self.subTest(size=size):
                audio, rate = voice._streamed_wav(honest[:data_at + 4] + size + honest[data_at + 8:])
                self.assertEqual((rate, len(audio)), (24000, 12000))

    def test_honest_files_are_left_to_soundfile(self):
        self.assertIsNone(voice._streamed_wav(_wav(0.5, 24000)))
        self.assertIsNone(voice._streamed_wav(b"not a wav"))


@unittest.skipIf(sf is None, "numpy/soundfile not installed")
class RemoteVoiceTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.captions = None  # None: the server has no captioned endpoint
        tests = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                tests.requests.append((self.path, self.headers.get("Authorization"), body))
                if self.path == "/dev/captioned_speech":
                    if tests.captions == "broken":
                        self.send_response(500)
                        self.end_headers()
                        return
                    if tests.captions is None:
                        self.send_response(404)
                        self.end_headers()
                        return
                    pcm = np.zeros(50 * 24000, dtype="<i2").tobytes()  # 50 s: long enough for check_sync
                    data = json.dumps({"audio": base64.b64encode(pcm).decode(), "audio_format": "pcm",
                                       "timestamps": tests.captions}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                data = _wav(25.0, 22050)  # Different rate on purpose: the worker must resample to 24 kHz.
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}/v1"

    def speech_requests(self):
        return [r for r in self.requests if r[0] == "/v1/audio/speech"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_remote_synthesis_writes_24k_clips(self):
        spec = {"beats": [{"segment": "hook", "narration": "MESI keeps caches coherent. Why does it matter?"}]}
        env = {"KOKORO_BASE_URL": self.base + "/", "KOKORO_API_KEY": "test-only"}
        with mock.patch.dict(os.environ, env), tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "am_adam", Path(tmp), threading.Event())
            self.assertEqual(len(rows), 2)
            for row in rows:
                audio, rate = sf.read(Path(tmp) / row["file"])
                self.assertEqual(rate, 24000)
                self.assertAlmostEqual(row["audioDurationSec"], 25.0, places=2)
                self.assertAlmostEqual(len(audio) / rate, row["durationSec"], places=3)
        self.assertEqual(self.requests[0][0], "/dev/captioned_speech")  # tried first, 404 here
        path, auth, body = self.speech_requests()[0]
        self.assertEqual(path, "/v1/audio/speech")
        self.assertEqual(auth, "Bearer test-only")
        self.assertEqual(body["voice"], "am_adam")
        self.assertEqual(body["response_format"], "wav")
        self.assertEqual(body["input"], "[M](/ˈɛm/) [E](/ˈi/) [S](/ˈɛs/) I keeps caches coherent.")

    def test_readings_choose_how_heteronyms_sound(self):  # Kokoro guessed "read" and "close" wrong one time in five
        spec = {"beats": [{"segment": "hook", "narration": "Read the file. Then close it.",
                           "readings": ["read|past", "close|shut"]}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())
        self.assertEqual([body["input"] for _, _, body in self.speech_requests()],
                         ["[Read](/ɹˈɛd/) the file.", "Then [close](/klˈOz/) it."])
        self.assertEqual([row["sentence"] for row in rows], ["Read the file.", "Then close it."])

    def test_pronunciations_rewrite_the_spoken_text(self):
        import sqlite3
        from worker import pronounce
        spec = {"beats": [{"segment": "hook", "narration": "Endianness matters. Use htonl and TLB today."}],
                "pronunciations": [{"term": "TLB", "spell": "T L B"}, {"term": "today", "ipa": "/ʘ/"}]}
        conn = sqlite3.connect(":memory:")
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}),                 mock.patch.object(pronounce, "wiktionary_ipa", return_value=None),                 tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event(), conn=conn)
        self.assertEqual([body["input"] for _, _, body in self.speech_requests()],
                         ["[Endianness](/ˈɛndiənnəs/) matters.", "Use H to N L and T L B today."])
        self.assertEqual(rows[0]["sentence"], "Endianness matters.")
        self.assertEqual(rows[0]["say"], "[Endianness](/ˈɛndiənnəs/) matters.")

    def test_pronunciation_errors_never_fail_the_voice(self):
        spec = {"beats": [{"segment": "hook", "narration": "Endianness matters. Why does it matter?"}]}
        broken = mock.Mock()
        broken.execute.side_effect = RuntimeError("database is locked")
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            voice.synthesize(spec, "af_heart", Path(tmp), threading.Event(), conn=broken)
        self.assertEqual(self.speech_requests()[0][2]["input"], "Endianness matters.")

    def test_remote_uses_captioned_speech(self):
        self.captions = [{"word": "Hello", "start_time": 0.05, "end_time": 0.4},
                         {"word": "there", "start_time": 0.4, "end_time": 0.9}, {"word": ".", "start_time": 0.9, "end_time": 1.0}]
        spec = {"beats": [{"segment": "hook", "narration": "Hello there."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())
        path, _, body = self.requests[0]
        self.assertEqual(path, "/dev/captioned_speech")
        self.assertEqual((body["stream"], body["response_format"], body["voice"]), (False, "pcm", "af_heart"))
        self.assertEqual(self.speech_requests(), [])
        self.assertAlmostEqual(rows[0]["audioDurationSec"], 50.0, places=3)
        self.assertEqual(rows[0]["words"], [{"word": "Hello", "start": 0.05, "end": 0.4}, {"word": "there", "start": 0.4, "end": 0.9}])

    def test_remote_falls_back_without_captions(self):
        spec = {"beats": [{"segment": "hook", "narration": "Hello there. Bye now."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())
        self.assertEqual([row["words"] for row in rows], [[], []])
        self.assertAlmostEqual(rows[0]["audioDurationSec"], 25.0, places=2)
        # The missing endpoint is remembered: only the first sentence tries it.
        self.assertEqual([r[0] for r in self.requests].count("/dev/captioned_speech"), 1)

    def test_captioned_server_error_falls_back_for_that_sentence(self):  # review: a 500 used to fail the reel
        self.captions = "broken"
        spec = {"beats": [{"segment": "hook", "narration": "Hello there. Bye now."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())
        self.assertEqual([row["words"] for row in rows], [[], []])
        # A server error is not "no endpoint": the next sentence tries captions again.
        self.assertEqual([r[0] for r in self.requests].count("/dev/captioned_speech"), 2)

    def test_audio_cache_hit_skips_the_server(self):
        self.captions = [{"word": "Hello", "start_time": 0.05, "end_time": 0.4}]
        spec = {"beats": [{"segment": "hook", "narration": "Hello there."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            (Path(tmp) / "a").mkdir()
            (Path(tmp) / "b").mkdir()
            first = voice.synthesize(spec, "af_heart", Path(tmp) / "a", threading.Event(), cache_dir=cache)
            seen = len(self.requests)
            second = voice.synthesize(spec, "af_heart", Path(tmp) / "b", threading.Event(), cache_dir=cache)
            self.assertEqual(len(self.requests), seen)
            self.assertEqual(first, second)
            self.assertTrue((Path(tmp) / "b" / second[0]["file"]).exists())

    def test_unreachable_server_has_clear_error(self):
        spec = {"beats": [{"segment": "hook", "narration": "Hello there."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": "http://127.0.0.1:1/v1", "KOKORO_TIMEOUT_SEC": "2"}), \
                tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "unreachable"):
                voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())


if __name__ == "__main__":
    unittest.main()
