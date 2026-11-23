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


if __name__ == "__main__": unittest.main()
