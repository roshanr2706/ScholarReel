import json
import sqlite3
import time
import unittest
from unittest import mock

from worker import pronounce
from worker.pronounce import choose, ensure_table, ipa_to_misaki, rewrite, risky_terms, wiktionary_ipa


def _api(wikitext):
    return json.dumps({"parse": {"title": "x", "wikitext": wikitext}})


MITO = _api("""==English==
===Pronunciation===
* {{a|UK}} {{IPA|en|/ˌmaɪtəʊˈkɒndɹiə/}}
* {{a|US}} {{IPA|en|/ˌmaɪtoʊˈkɑndɹiə/}}
===Noun===
==French==
* {{IPA|fr|/mitɔkɔ̃dʁi/}}
""")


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


class LayeredLookupTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        ensure_table(self.conn)
        patcher = mock.patch.object(pronounce, "WIKTIONARY_INTERVAL_SEC", 0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_admin_fix_wins(self):
        self.conn.execute("INSERT INTO pronunciation_fixes VALUES ('kubernetes','koo ber net eez','root',?)", (int(time.time() * 1000),))
        def fail(url):
            raise AssertionError("must not fetch")
        chosen = choose(["Kubernetes"], {}, self.conn, fetch=fail)
        self.assertEqual(chosen["Kubernetes"]["spell"], "koo ber net eez")
        self.assertEqual(chosen["Kubernetes"]["source"], "admin")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM pronunciations WHERE term='kubernetes'").fetchone())

    def test_wiktionary_prefers_us_english(self):
        self.assertEqual(wiktionary_ipa("mitochondria", lambda url: MITO), "/ˌmaɪtoʊˈkɑndɹiə/")
        self.assertIsNone(wiktionary_ipa("htonl", lambda url: json.dumps({"error": {"code": "missingtitle"}})))

    def test_precedence_and_caching(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return MITO
        got = choose(["endianness", "mitochondria", "MESI"],
                     {"MESI": {"phonemes": None, "spell": "M E S I", "source": "deepseek"}}, self.conn, fetch)
        self.assertEqual(got["endianness"]["source"], "list")
        self.assertEqual(got["endianness"]["phonemes"], "ˈɛndiənnəs")
        self.assertEqual(got["mitochondria"], {"phonemes": "ˌmItOˈkɑndɹiə", "spell": None, "source": "wiktionary"})
        self.assertEqual(got["MESI"]["spell"], "M E S I")
        self.assertEqual(len(calls), 1)  # acronyms skip the dictionary
        again = choose(["Mitochondria"], {}, self.conn, fetch)
        self.assertEqual(len(calls), 1)  # served from saved lookups
        self.assertEqual(again["Mitochondria"]["phonemes"], "ˌmItOˈkɑndɹiə")

    def test_capitalized_term_looks_up_the_lowercase_page(self):
        pages = []
        def fetch(url):
            pages.append(url)
            return MITO if "page=mitochondria&" in url else json.dumps({"error": {"code": "missingtitle"}})
        got = choose(["Mitochondria", "mitochondria"], {}, self.conn, fetch)
        self.assertEqual(got["Mitochondria"]["source"], "wiktionary")
        self.assertEqual(len(pages), 1)  # lowercase first, and one lookup per term regardless of case

    def test_proper_noun_falls_back_to_the_page_as_written(self):
        got = choose(["Mitochondria"], {}, self.conn,
                     lambda url: MITO if "page=Mitochondria&" in url else json.dumps({"error": {"code": "missingtitle"}}))
        self.assertEqual(got["Mitochondria"]["source"], "wiktionary")

    def test_saved_result_beats_new_suggestion(self):
        choose(["IPv4"], {"IPv4": {"phonemes": None, "spell": "I P v 4", "source": "deepseek"}}, self.conn, lambda u: "{}")
        got = choose(["IPv4"], {"IPv4": {"phonemes": None, "spell": "eye pee vee four", "source": "deepseek"}}, self.conn, lambda u: "{}")
        self.assertEqual(got["IPv4"]["spell"], "I P v 4")

    def test_wiktionary_failure_is_a_cached_miss(self):
        def fetch(url):
            raise TimeoutError
        self.assertEqual(choose(["photosynthesis"], {}, self.conn, fetch), {})
        self.assertEqual(self.conn.execute("SELECT source FROM pronunciations").fetchone()[0], "miss")
        calls = []
        choose(["photosynthesis"], {}, self.conn, lambda u: calls.append(u) or MITO)
        self.assertEqual(calls, [])  # misses are not retried within 7 days
        self.conn.execute("UPDATE pronunciations SET updated_at=?", (int((time.time() - 8 * 86400) * 1000),))
        choose(["photosynthesis"], {}, self.conn, lambda u: calls.append(u) or MITO)
        self.assertEqual(len(calls), 1)  # an old miss is retried


if __name__ == "__main__":
    unittest.main()
