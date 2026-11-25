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
class RemoteVoiceTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        tests = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                tests.requests.append((self.path, self.headers.get("Authorization"), body))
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
        path, auth, body = self.requests[0]
        self.assertEqual(path, "/v1/audio/speech")
        self.assertEqual(auth, "Bearer test-only")
        self.assertEqual(body["voice"], "am_adam")
        self.assertEqual(body["response_format"], "wav")
        self.assertEqual(body["input"], "M E S I keeps caches coherent.")

    def test_pronunciations_rewrite_the_spoken_text(self):
        import sqlite3
        from worker import pronounce
        spec = {"beats": [{"segment": "hook", "narration": "Endianness matters. Use htonl and TLB today."}],
                "pronunciations": [{"term": "TLB", "spell": "T L B"}, {"term": "today", "ipa": "/ʘ/"}]}
        conn = sqlite3.connect(":memory:")
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}),                 mock.patch.object(pronounce, "wiktionary_ipa", return_value=None),                 tempfile.TemporaryDirectory() as tmp:
            rows = voice.synthesize(spec, "af_heart", Path(tmp), threading.Event(), conn=conn)
        self.assertEqual([body["input"] for _, _, body in self.requests],
                         ["[Endianness](/ˈɛndiənnəs/) matters.", "Use H to N L and T L B today."])
        self.assertEqual(rows[0]["sentence"], "Endianness matters.")
        self.assertEqual(rows[0]["say"], "[Endianness](/ˈɛndiənnəs/) matters.")

    def test_pronunciation_errors_never_fail_the_voice(self):
        spec = {"beats": [{"segment": "hook", "narration": "Endianness matters. Why does it matter?"}]}
        broken = mock.Mock()
        broken.execute.side_effect = RuntimeError("database is locked")
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": self.base}), tempfile.TemporaryDirectory() as tmp:
            voice.synthesize(spec, "af_heart", Path(tmp), threading.Event(), conn=broken)
        self.assertEqual(self.requests[0][2]["input"], "Endianness matters.")

    def test_unreachable_server_has_clear_error(self):
        spec = {"beats": [{"segment": "hook", "narration": "Hello there."}]}
        with mock.patch.dict(os.environ, {"KOKORO_BASE_URL": "http://127.0.0.1:1/v1", "KOKORO_TIMEOUT_SEC": "2"}), \
                tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "unreachable"):
                voice.synthesize(spec, "af_heart", Path(tmp), threading.Event())


if __name__ == "__main__":
    unittest.main()
