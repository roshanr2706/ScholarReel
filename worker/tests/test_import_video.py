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

    def test_upload_is_only_ever_read_as_a_local_mp4(self):
        # A playlist disguised as an MP4 must not make ffmpeg guess its format or open other files or URLs.
        from worker import import_video as module
        commands = []

        def fake_run(command, stop, timeout=None):
            commands.append(command)
            if command[0] == "ffprobe":
                return '{"streams":[{"codec_type":"video","codec_name":"h264","pix_fmt":"yuv420p"}],"format":{"duration":"4","format_name":"mov,mp4,m4a,3gp,3g2,mj2"}}'
            Path(command[-1]).write_bytes(b"x")
            return ""
        with tempfile.TemporaryDirectory() as directory:
            name = "1" * 8 + "-0000-0000-0000-" + "1" * 12 + ".mp4"
            (Path(directory) / "uploads").mkdir()
            source = Path(directory) / "uploads" / name
            source.write_bytes(b"x")
            with patch.object(module, "run", side_effect=fake_run):
                import_video({"uploadFile": name, "courseCode": "CPSC 213", "title": "Caches"}, "vid", directory, lambda _: None, threading.Event())
        reads_upload = [c for c in commands if str(source.resolve()) in c]
        self.assertEqual([c[0] for c in reads_upload], ["ffprobe", "ffmpeg"])
        for command in reads_upload:
            at = command.index(str(source.resolve()))
            before = command[:at]
            self.assertIn(["-f", "mov"], [before[i:i + 2] for i in range(len(before))])
            self.assertIn(["-protocol_whitelist", "file"], [before[i:i + 2] for i in range(len(before))])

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


class TopicMergeTests(unittest.TestCase):
    def test_named_topics_come_first_and_heard_ones_fill_the_room(self):
        from worker.import_video import merge_topics
        self.assertEqual(merge_topics(["Greedy", "exchange argument"], ["greedy", "Interval scheduling", " exchange  argument "]),
                         ["Greedy", "exchange argument", "Interval scheduling"])
        self.assertEqual(merge_topics(None, ["caches", "caches"]), ["caches"])  # none named: the transcript's, as before
        self.assertEqual(merge_topics([], []), [])
        named = [f"topic {i}" for i in range(7)]
        self.assertEqual(merge_topics(named, ["heard one", "heard two"]), named + ["heard one"])  # 8 at most
        self.assertEqual(merge_topics([f"named {i}" for i in range(8)], ["heard"])[-1], "named 7")

    def test_an_upload_keeps_its_named_topics_ahead_of_the_transcript(self):
        from worker import import_video as module

        def fake_run(command, stop, timeout=None):
            Path(command[-1]).write_bytes(b"x")
            return ""
        with tempfile.TemporaryDirectory() as directory:
            name = "1" * 8 + "-0000-0000-0000-" + "0" * 12 + ".mp4"
            (Path(directory) / "uploads").mkdir()
            (Path(directory) / "uploads" / name).write_bytes(b"x")
            job = {"uploadFile": name, "courseCode": "CPSC 320", "title": "Greedy", "topics": ["exchange argument"]}
            heard = {"beats": [], "topics": ["greedy algorithms", "Exchange argument"]}
            with patch.object(module, "probe", return_value=({"codec_name": "h264", "pix_fmt": "yuv420p"}, {"codec_name": "aac"}, 4.0)),                     patch.object(module, "run", side_effect=fake_run),                     patch("worker.transcribe.hear", return_value=[]),                     patch("worker.transcribe.transcript_metadata", return_value=heard):
                meta = import_video(job, "vid", directory, lambda _: None, threading.Event())
            self.assertEqual(meta["topics"], ["exchange argument", "greedy algorithms"])


if __name__ == "__main__": unittest.main()
