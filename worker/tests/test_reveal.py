import unittest
from worker.reveal import active_word, reveal_times


def row(text, audio, step=0.4, start=0.1, duration=None):
    words, t = [], start
    for word in text.split():
        words.append({"word": word.strip(",."), "start": round(t, 3), "end": round(t + step, 3)})
        t += step
    return {"sentence": text, "audioDurationSec": audio, "durationSec": duration or audio + 0.2, "words": words}


class RevealTests(unittest.TestCase):
    def test_named_parts_appear_on_their_word(self):
        rows = [row("The weight pulls down, the normal force pushes up", 4.0)]
        weight, normal = rows[0]["words"][1]["start"], rows[0]["words"][5]["start"]
        self.assertEqual(reveal_times(["Weight", "Normal force"], rows), [weight, normal])

    def test_plural_and_numbers_match(self):
        rows = [row("Two forces act and 3 cells divide", 3.0)]
        self.assertEqual(reveal_times(["force", "three"], rows), [rows[0]["words"][1]["start"], rows[0]["words"][4]["start"]])

    def test_unnamed_parts_are_spread_evenly(self):
        rows = [row("Nothing here matches at all", 3.0)]
        self.assertEqual(reveal_times(["alpha", "beta", "gamma"], rows), [0.0, 1.0, 2.0])

    def test_no_words_means_even(self):
        rows = [{"sentence": "Old timing row.", "audioDurationSec": 2.0, "durationSec": 2.2}]
        self.assertEqual(reveal_times(["a", "b"], rows), [0.0, 1.0])

    def test_named_parts_keep_their_own_times(self):  # list order means nothing for forces
        rows = [row("Normal force first then weight", 3.0)]
        words = rows[0]["words"]
        self.assertEqual(reveal_times(["weight", "normal"], rows), [words[4]["start"], words[0]["start"]])

    def test_later_rows_are_clamped_to_the_first_sentence(self):
        rows = [row("Look at this block", 2.0), row("Friction acts here", 2.0)]
        self.assertEqual(reveal_times(["friction"], rows), [2.0])

    def test_empty(self):
        self.assertEqual(reveal_times([], [row("Hi", 1.0)]), [])

    def test_active_word(self):
        words = [{"word": "a", "start": 0.1, "end": 0.4}, {"word": "b", "start": 0.4, "end": 0.8}]
        self.assertEqual([active_word(words, t) for t in (0.0, 0.2, 0.5, 2.0)], [None, 0, 1, 1])


if __name__ == "__main__":
    unittest.main()
