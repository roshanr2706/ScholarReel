import unittest

from worker.pronounce import ipa_to_misaki, rewrite, risky_terms


class PronounceCoreTests(unittest.TestCase):
    def test_risky_terms(self):
        self.assertEqual(risky_terms("Use htonl, MESI and IPv4 on x86 caches."), ["MESI", "IPv4", "x86"])

    def test_risky_terms_are_unique_and_ignore_single_capitals(self):
        self.assertEqual(risky_terms("A CPU reads. The CPU writes."), ["CPU"])

    def test_ipa_to_misaki(self):
        self.assertEqual(ipa_to_misaki("/ˈɛn.di.ən.nəs/"), "ˈɛndiənnəs")
        self.assertEqual(ipa_to_misaki("/keɪʃ/"), "kAʃ")
        self.assertEqual(ipa_to_misaki("/ˈɔɪlər/"), "ˈYləɹ")
        self.assertIsNone(ipa_to_misaki("/ʘ/"))

    def test_ipa_variants_and_optional_sounds(self):
        self.assertEqual(ipa_to_misaki("/(h)wɪtʃ/"), "wɪʧ")
        self.assertEqual(ipa_to_misaki("[ˈaɪɡənˌvɛktɚ]"), "ˈIɡənˌvɛktəɹ")
        self.assertEqual(ipa_to_misaki("/fəʊˈtəʊ/"), "fOˈtO")
        self.assertIsNone(ipa_to_misaki(""))

    def test_rewrite_whole_words_once(self):
        chosen = {"endianness": {"phonemes": "ˈɛndiənnəs", "spell": None, "source": "list"},
                  "htonl": {"phonemes": None, "spell": "H to N L", "source": "list"}}
        self.assertEqual(rewrite("Endianness matters; htonl fixes endianness.", chosen),
                         "[Endianness](/ˈɛndiənnəs/) matters; H to N L fixes [endianness](/ˈɛndiənnəs/).")
        self.assertEqual(rewrite("endiannessy", chosen), "endiannessy")

    def test_rewrite_prefers_longest_term_and_never_nests(self):
        chosen = {"cache": {"phonemes": "kˈæʃ", "spell": None, "source": "list"},
                  "cache line": {"phonemes": "kˈæʃ lˈIn", "spell": None, "source": "list"}}
        self.assertEqual(rewrite("A cache line holds one block of the cache.", chosen),
                         "A [cache line](/kˈæʃ lˈIn/) holds one block of the [cache](/kˈæʃ/).")
        self.assertEqual(rewrite("cacheline", chosen), "cacheline")


if __name__ == "__main__":
    unittest.main()
