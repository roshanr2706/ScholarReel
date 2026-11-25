# Pronunciation of hard terms: short design

**Status:** awaiting approval · **Date:** 2026-11-25

## Why
Kokoro mispronounces some terms, which makes reels sound amateur. Example: it stresses "endianness" as en-DEE-an-ness instead of EN-dee-an-ness, and reads `htonl` as one word. The platform is for people who can't fix this themselves, so the right pronunciation has to come out automatically.

## What we verified
- Kokoro on can-west-5 honours inline overrides: `[endianness](/ˈɛndiənnəs/)` is spoken exactly as written. Local CPU Kokoro uses the same text-to-phoneme engine (misaki), so both voice paths work.
- Respelling doesn't work: "EN-dee-un-ness" came out worse. Overrides must be phonetic.
- Wiktionary has US/UK pronunciations for many words but **none** for "endianness" or "eigenvector", and it **rate-limits** after a few quick requests.

## Goals
- Hard terms in narration are spoken correctly without anyone noticing a problem first.
- The same term sounds the same in every reel.
- A wrong pronunciation can be fixed once and stays fixed.

**Non-goals:** changing the voices; other languages; on-screen text (it keeps the original spelling).
**Anti-goals:** a voice job failing or stalling because a dictionary is slow or down. Pronunciation help is best-effort and never blocks a reel.

## Approaches considered
1. **Dictionary lookup only:** simple, but CS jargon (`htonl`, `MESI`, "endianness") isn't in it.
2. **DeepSeek only:** covers jargon, but invents pronunciations for real words that a dictionary has right.
3. **Layered (chosen):** shared list → dictionary → DeepSeek. Each covers the others' gaps.

## Design
**Finding hard terms.** The script step asks DeepSeek to list terms a speech engine might get wrong. Each one gets an IPA pronunciation, or is marked "spell out" for acronyms like `htonl`, which becomes "H to N L". A simple check adds words that look risky anyway: all caps, mixed case, or containing digits.

**Choosing a pronunciation, first match wins:**
1. **Shared list:** today's `shared/say-table.json` gains a `pronunciations` section (term → IPA or spell-out), seeded with the terms we know are wrong. This always wins, and it's how corrections stick.
2. **Saved lookups:** a new SQLite table holds every earlier result, including "not found", so a term is looked up at most once.
3. **Wiktionary:** the US pronunciation if there is one. At most 1 request per second, with a 5 s timeout; a 429 or error just counts as "not found".
4. **DeepSeek's suggestion** from the script step.
5. Nothing: Kokoro's default.

**Applying it.** At voicing time each sentence goes through the existing SAY step, which then writes overrides as `[term](/phonemes/)`. IPA from Wiktionary or DeepSeek is converted to Kokoro's phoneme notation (for example eɪ→A, aɪ→I, oʊ→O, aʊ→W, ɔɪ→Y, r→ɹ). If the conversion doesn't produce valid phonemes, that term is left as is.

**Visible to people.** The Script tab already shows "Spoken as" per sentence. It will show the respelled or overridden terms in plain words.

## Builder's calls
The exact list of risky-word patterns, the IPA→phoneme mapping details, the table schema, and the order the new checks run in relative to the planned A+B pre-render checks.

## Later
An in-app way to fix a pronunciation ("this sounds wrong → type how it should sound"), which writes to the saved lookups. v1 corrections go into the shared list file.
