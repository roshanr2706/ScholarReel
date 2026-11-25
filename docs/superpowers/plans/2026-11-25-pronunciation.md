# Pronunciation of Hard Terms Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hard terms in narration are spoken correctly and consistently, using a shared list, then saved lookups, then Wiktionary, then DeepSeek's suggestion.

**Architecture:** A new pure module `worker/pronounce.py` finds risky terms, picks a pronunciation through the layers, converts IPA to Kokoro (misaki) phonemes, and rewrites the spoken sentence with `[term](/phonemes/)` or a spelled-out form. The script step adds an optional `pronunciations` list to the scene spec. `voice.synthesize` calls the module per sentence; the saved-lookup cache is a SQLite table shared with the server.

**Tech Stack:** Python 3 worker (stdlib `urllib`, `sqlite3`), JSON Schema, React/TypeScript display.

**Spec:** `docs/superpowers/specs/2026-11-25-pronunciation-design.md`

## Global Constraints

- Never block or fail a voice job because of pronunciation. Any lookup error or timeout means "not found".
- Wiktionary: at most 1 request per second per worker, 5 s timeout, User-Agent `ScholarReel/0.1 (pronunciation lookup)` with no personal details; prefer the US/GA pronunciation.
- Precedence: shared list → saved lookups → Wiktionary → DeepSeek → Kokoro default.
- Overrides are phonetic (`[term](/phonemes/)`) or spelled out. Never respell, e.g. "EN-dee-un-ness".
- On-screen text keeps the original spelling; only the spoken string changes.
- A term is looked up online at most once; misses are cached too.

## Review Focus

- A term inside a longer word ("cache" inside "cacheline") must not be replaced; whole words only, case-insensitive matching, original casing kept on screen.
- Wiktionary returns 429 or times out mid-job: the job continues with the next layer, and the miss is cached so the next reel doesn't retry for 7 days.
- IPA with UK/US variants, parentheses, syllable dots or stress-less forms (`/kæʃ/`, `/ˈɛn.di.ən.nəs/`, `/(h)wɪtʃ/`) converts to valid misaki phonemes or is skipped.
- DeepSeek returns a malformed `pronunciations` entry: the spec still validates without that entry rather than failing the script.
- A sentence repeats a term or contains two overridden terms: every occurrence is rewritten exactly once, with no nested markup.

---

### Task 1: Pronunciation core (detection, IPA conversion, rewriting)

**Files:**
- Create: `worker/pronounce.py`
- Test: `worker/tests/test_pronounce.py`

**Interfaces:**
- Produces:
  - `risky_terms(text: str) -> list[str]`: unique whole words that are all caps (≥2 letters), mixed case inside the word (`htonl` is not; `IPv4` is), or contain digits mixed with letters. Plain lowercase words are not risky here; DeepSeek flags those.
  - `ipa_to_misaki(ipa: str) -> str | None`: strips `/ [ ] . ( )` and optional sounds, maps `eɪ→A aɪ→I oʊ→O əʊ→O aʊ→W ɔɪ→Y ɝ→ɜɹ ɚ→əɹ r→ɹ g→ɡ ː→(drop)`, and keeps `ˈ ˌ`. Returns None if any character remains outside the misaki inventory (define `MISAKI_CHARS` from the Kokoro phonemes seen in `/dev/phonemize` output plus `A I O W Y ᵊ`).
  - `Pron = TypedDict('Pron', {'phonemes': str | None, 'spell': str | None, 'source': str})`
  - `rewrite(sentence: str, chosen: dict[str, Pron]) -> str`: replaces whole-word, case-insensitive occurrences with `[orig](/phonemes/)` or `spell`, longest terms first, never inside markup it already wrote.

- [ ] **Step 1: Write the failing tests**

```python
def test_risky_terms():
    assert risky_terms("Use htonl, MESI and IPv4 on x86 caches.") == ["MESI", "IPv4", "x86"]
def test_ipa_to_misaki():
    assert ipa_to_misaki("/ˈɛn.di.ən.nəs/") == "ˈɛndiənnəs"
    assert ipa_to_misaki("/keɪʃ/") == "kAʃ"
    assert ipa_to_misaki("/ˈɔɪlər/") == "ˈYləɹ"
    assert ipa_to_misaki("/ʘ/") is None
def test_rewrite_whole_words_once():
    chosen = {"endianness": {"phonemes": "ˈɛndiənnəs", "spell": None, "source": "list"},
              "htonl": {"phonemes": None, "spell": "H to N L", "source": "list"}}
    assert rewrite("Endianness matters; htonl fixes endianness.", chosen) == \
        "[Endianness](/ˈɛndiənnəs/) matters; H to N L fixes [endianness](/ˈɛndiənnəs/)."
    assert rewrite("endiannessy", chosen) == "endiannessy"
```

- [ ] **Step 2: Run to verify failure:** `python -m unittest worker.tests.test_pronounce -v`, expected ImportError.
- [ ] **Step 3: Implement the three functions in `worker/pronounce.py`.**
- [ ] **Step 4: Run tests, expected PASS.**
- [ ] **Step 5: Commit** `feat(worker): pronunciation detection, IPA conversion and rewriting`

### Task 2: Layered lookup (shared list, saved lookups, Wiktionary)

**Files:**
- Modify: `shared/say-table.json` (add `"pronunciations"`), `shared/schema.sql` (new table), `worker/pronounce.py`
- Test: `worker/tests/test_pronounce.py`

**Interfaces:**
- Consumes: `ipa_to_misaki`, `Pron` from Task 1.
- Produces:
  - Table `pronunciations(term TEXT PRIMARY KEY, phonemes TEXT, spell TEXT, source TEXT NOT NULL, updated_at INTEGER NOT NULL)`, with `term` lowercased. Source is one of `wiktionary`, `deepseek` or `miss`. Created with `CREATE TABLE IF NOT EXISTS` in `schema.sql`, and also by the worker on first use (`ensure_table(conn)`) so the worker never depends on server start order.
  - `say-table.json` → `"pronunciations": {"endianness": {"ipa": "/ˈɛndiənnəs/"}, "htonl": {"spell": "H to N L"}, "ntohl": {"spell": "N to H L"}, "eigenvector": {"ipa": "/ˈaɪɡənˌvɛktər/"}}`
  - `wiktionary_ipa(term: str, fetch=_http_get) -> str | None`: Wiktionary `action=parse&prop=wikitext`, `==English==` section (stop at the next level-2 heading), first `{{IPA|en|…}}` value preferring `a=GA`/`US`; throttled by a module-level 1 s gate.
  - `choose(terms: list[str], suggestions: dict[str, Pron], conn, fetch=_http_get) -> dict[str, Pron]`: applies the precedence; saves Wiktionary results, DeepSeek suggestions and misses (miss rows expire after 7 days).

- [ ] **Step 1: Write the failing tests** (in-memory sqlite, fake `fetch`)

```python
def test_precedence_and_caching():
    conn = sqlite3.connect(":memory:"); ensure_table(conn)
    calls = []
    def fetch(url): calls.append(url); return WIKITEXT_EIGEN  # fixture with {{IPA|en|/ˈaɪɡənˌvɛktɚ/|a=GA}}
    got = choose(["endianness", "mitochondria", "MESI"], {"MESI": {"phonemes": None, "spell": "M E S I", "source": "deepseek"}}, conn, fetch)
    assert got["endianness"]["source"] == "list"
    assert got["mitochondria"]["source"] == "wiktionary"
    assert got["MESI"]["spell"] == "M E S I"
    choose(["mitochondria"], {}, conn, fetch)
    assert len(calls) == 1          # second time served from saved lookups
def test_wiktionary_failure_is_a_cached_miss():
    conn = sqlite3.connect(":memory:"); ensure_table(conn)
    def fetch(url): raise TimeoutError
    assert choose(["photosynthesis"], {}, conn, fetch) == {}
    assert conn.execute("SELECT source FROM pronunciations").fetchone()[0] == "miss"
```

- [ ] **Step 2: Run, expected FAIL.**
- [ ] **Step 3: Implement `ensure_table`, `wiktionary_ipa`, `choose`; add the JSON section and the SQL table.**
- [ ] **Step 4: Run tests, expected PASS.** Also run `npm test` (the server applies `schema.sql`).
- [ ] **Step 5: Commit** `feat(worker): layered pronunciation lookup with saved results`

### Task 3: DeepSeek suggests pronunciations

**Files:**
- Modify: `shared/scene-spec.schema.json`, `worker/script.py`, `worker/engine.py` (`validate_spec`)
- Test: `worker/tests/test_pipeline.py`

**Interfaces:**
- Produces: optional top-level spec field `pronunciations: [{ "term": str ≤40, "ipa"?: str ≤80, "spell"?: str ≤80 }]`, max 20 items, exactly one of `ipa`/`spell`. `validate_spec` drops invalid entries instead of raising (Review Focus).
- Prompt addition in `script.py`: "List up to 20 terms in the narration that a text-to-speech voice might mispronounce (jargon, names, acronyms). Give US English IPA, or `spell` for acronyms read letter by letter (e.g. htonl → 'H to N L')."

- [ ] **Step 1: Failing test:** `examples/memory.spec.json` plus `pronunciations` with one valid and one invalid entry validates, keeping only the valid one.
- [ ] **Step 2: Run, expected FAIL** (schema rejects the extra property).
- [ ] **Step 3: Implement the schema field, filtering in `validate_spec`, and the prompt line.**
- [ ] **Step 4: Run `python -m unittest discover -s worker/tests`, expected PASS.**
- [ ] **Step 5: Commit** `feat(worker): script step suggests pronunciations`

### Task 4: Voice step applies pronunciations

**Files:**
- Modify: `worker/voice.py` (`synthesize`), `worker/pipeline.py:33`
- Test: `worker/tests/test_remote_voice.py`

**Interfaces:**
- Consumes: `risky_terms`, `choose`, `rewrite`; spec `pronunciations`.
- Produces: `synthesize(spec, voice, work_dir, stop, conn=None)`. When `conn` is given, the candidate terms are `risky_terms(all narration)` plus the spec's suggested terms, resolved once per job via `choose`, then each sentence's `say = rewrite(apply_say_table(sentence), chosen)`. `pipeline.generate` passes `connect(data_dir)`. The say row stores the rewritten string.

- [ ] **Step 1: Failing test:** with the fake Kokoro server, a spec whose narration contains "Endianness matters." sends `input` == `"[Endianness](/ˈɛndiənnəs/) matters."`.
- [ ] **Step 2: Run, expected FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all worker tests, expected PASS.**
- [ ] **Step 5: Commit** `feat(worker): apply pronunciations when voicing`

### Task 5: Friendly "Spoken as" in the Script tab

**Files:**
- Modify: `src/lib/engine.ts` (new `describeSay`), `src/components/SeeMoreDrawer.tsx`
- Test: `server/app.test.ts` (shared TS helpers are tested there)

**Interfaces:**
- Produces: `describeSay(say: string): string`, which turns `[endianness](/ˈɛndiənnəs/)` into `endianness (ˈɛndiənnəs)`. The drawer shows `Spoken as: “…”` using it.

- [ ] **Step 1: Failing test:** `describeSay('Read [endianness](/ˈɛndiənnəs/) first.') === 'Read endianness (ˈɛndiənnəs) first.'`
- [ ] **Step 2: Run `npm test`, expected FAIL.**
- [ ] **Step 3: Implement and use it in the drawer.**
- [ ] **Step 4: `npm test && npm run typecheck`, expected PASS.**
- [ ] **Step 5: Commit** `feat(ui): show pronunciations in the Script tab`

### Task 6: Live check on can-west-5

- [ ] **Step 1:** Deploy (`DEPLOY.local.md` steps) and submit the byte-order notes again.
- [ ] **Step 2:** Confirm the job reaches `draft`, the say rows contain `[Endianness](/ˈɛndiənnəs/)` and `H to N L`, and `/dev/phonemize` on one rewritten sentence returns `ˈɛndiənnəs`.
- [ ] **Step 3:** Commit any doc updates (`README.md` pronunciation paragraph).
