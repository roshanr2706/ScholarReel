import tempfile
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
from worker.import_video import import_video, probe


class UploadValidationTests(unittest.TestCase):
    def test_import_reference_cannot_escape_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Invalid upload reference"):
                import_video({"uploadFile": "../../private.mp4"}, "id", directory, lambda _: None, threading.Event())

    def test_probe_requires_real_video_and_bounded_duration(self):
        for output in ['{"streams":[],"format":{"duration":"60","format_name":"mp4"}}',
                       '{"streams":[{"codec_type":"video"}],"format":{"duration":"3600","format_name":"mp4"}}',
                       '{"streams":[{"codec_type":"video"}],"format":{"duration":"60","format_name":"matroska"}}']:
            with patch("worker.import_video.run", return_value=output):
                with self.assertRaises(ValueError): probe(Path("file.mp4"), threading.Event())

    def test_speech_becomes_a_transcript_and_a_fix_replaces_its_reel(self):
        import json
        from worker import import_video as module
        video = {"codec_name": "h264", "pix_fmt": "yuv420p"}
        audio = {"codec_name": "aac"}

        def fake_run(command, stop, timeout=None):
            Path(command[-1]).write_bytes(b"x")  # the imported mp4, then the poster
            return ""
        heard = {"beats": [{"segment": "hook", "narration": "Why?", "primitive": "video", "durationSec": 4, "pacing": 1}],
                 "sayRows": [{"beatIndex": 0, "segment": "hook", "sentence": "Why?", "say": "Why?", "audioDurationSec": 1,
                              "durationSec": 4, "pacing": 4}], "topics": ["caches"], "measured": True}
        with tempfile.TemporaryDirectory() as directory:
            name = "0" * 8 + "-0000-0000-0000-" + "0" * 12 + ".mp4"
            (Path(directory) / "uploads").mkdir()
            (Path(directory) / "uploads" / name).write_bytes(b"x")
            job = {"uploadFile": name, "courseCode": "CPSC 213", "title": "Caches", "replaces": "old-id", "version": 3}
            with patch.object(module, "probe", return_value=(video, audio, 4.0)), \
                    patch.object(module, "run", side_effect=fake_run), \
                    patch("worker.transcribe.hear", return_value=[]), \
                    patch("worker.transcribe.transcript_metadata", return_value=heard) as described:
                meta = import_video(job, "new-id", directory, lambda _: None, threading.Event())
            described.assert_called_once()
            self.assertEqual((meta["topics"], meta["beats"], meta["sayRows"]), (["caches"], heard["beats"], heard["sayRows"]))
            self.assertEqual((meta["replaces"], meta["version"], meta["measured"]), ("old-id", 3, True))
            self.assertEqual(json.loads((Path(directory) / "work" / "new-id" / "metadata.json").read_text())["replaces"], "old-id")


if __name__ == "__main__": unittest.main()
