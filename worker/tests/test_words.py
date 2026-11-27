import unittest
from worker.voice import audio_cache_key, parse_words

RECORDED = [{"word": "Two", "start_time": 0.018291666666666706, "end_time": 0.23079166666666667},
            {"word": "amps", "start_time": 0.23079166666666667, "end_time": 0.5182916666666667},
            {"word": "through", "start_time": 0.5182916666666667, "end_time": 0.7057916666666667},
            {"word": "three", "start_time": 0.7057916666666667, "end_time": 0.9432916666666666},
            {"word": "ohms", "start_time": 0.9432916666666666, "end_time": 1.2682916666666666},
            {"word": "gives", "start_time": 1.2682916666666666, "end_time": 1.4932916666666667},
            {"word": "six", "start_time": 1.4932916666666667, "end_time": 1.7432916666666667},
            {"word": "volts", "start_time": 1.7432916666666667, "end_time": 2.3432916666666666},
            {"word": ".", "start_time": 2.3432916666666666, "end_time": 2.493291666666667}]  # live server, 2026-11-27


class WordTests(unittest.TestCase):
    def test_parse_words_drops_punctuation(self):
        words = parse_words(RECORDED)
        self.assertEqual(len(words), 8)
        self.assertEqual(words[0], {"word": "Two", "start": 0.018, "end": 0.231})
        self.assertEqual(words[-1]["word"], "volts")

    def test_parse_words_tolerates_junk(self):
        self.assertEqual(parse_words(None), [])
        self.assertEqual(parse_words([{"word": "x"}, "bad", {"word": "ok", "start_time": 1, "end_time": 2}]),
                         [{"word": "ok", "start": 1.0, "end": 2.0}])

    def test_cache_key_covers_text_voice_and_server(self):
        key = audio_cache_key("Hi.", "af_heart", "http://a/v1")
        self.assertEqual(key, audio_cache_key("Hi.", "af_heart", "http://a/v1"))
        self.assertNotEqual(key, audio_cache_key("Hi!", "af_heart", "http://a/v1"))
        self.assertNotEqual(key, audio_cache_key("Hi.", "am_adam", "http://a/v1"))
        self.assertNotEqual(key, audio_cache_key("Hi.", "af_heart", None))


if __name__ == "__main__":
    unittest.main()
