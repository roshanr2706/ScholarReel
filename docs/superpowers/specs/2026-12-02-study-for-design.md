# Study For: quizzes, crowd tags, feed tabs and quiz cards — design

**Status:** approved answers 2026-12-02 · **Date:** 2026-12-02
**Supersedes:** the paused brainstorm `2026-11-26-study-for-design.md` (untracked draft; left as it was).
**Builds on:** accounts and feedback (`2026-11-26-accounts-and-feedback-design.md`), which are in `main`.

## Why
ScholarReel is good for casual scrolling but not yet for studying for something specific, such as "CPSC 313 · Quiz 4". Students should reuse what classmates and past years already made, see what is actually on the quiz, and get active recall (quiz cards) only while they are studying.

Prior art: DoomStudy puts text quiz cards over looping background video. ScholarReel's difference is real narrated explainer reels; quiz cards sit next to them, never replace them.

## Goals
- A **Study** page where a person picks what they're studying for (course + assessment + term), sees the reels for it with a crowd score, sees what past terms used, and finds gaps in a topic list.
- **Crowd classification:** people connect reels to quizzes (automatically and by hand); one person is one vote per reel.
- **Feed tabs:** For You, Upcoming Quizzes, My Courses, each hideable.
- **Quiz cards:** short active-recall cards generated from a reel's validated script, shown after reels while studying, with simple spaced repetition until the quiz date.

**Non-goals:** push notifications; non-admin request fulfilment; AI-written reels from a topic name alone; paid tiers (only the hook for them); community flagging of tags.
**Anti-goals (a failure even if it "works"):**
- A course code, quiz name, "exam", "midterm" or "lecture" appears in a reel's narration, visuals, or a quiz card.
- A topic list or gap auto-starts a render.
- One person inflates a reel's score by producing several signals.
- `/api/state` (polled every 2.5 s by everyone) gets heavier with Study data.

## Answers to the open questions (Roshan, 2026-12-02)
1. **Who fulfils requests:** only the admin, as today.
2. **Notes for requests:** the requester must attach notes. There are no topic-only requests.
3. **Past terms matching:** name + topic overlap (confirmed).
4. **For You adjacency:** co-enrolment first, filled with same-department courses while there aren't enough people.
5. **Signed up:** picking a quiz on Study joins it; Leave removes you and your automatic signals (your manual tags stay).
6. **All feed tabs hidden:** allowed; the feed falls back to For You with a note to unhide tabs.
7. **Moderation:** admin tools only (a Quizzes section and "clear this person's tags"), plus a soft limit of 10 new quizzes per person per day.
8. **Same topic requested twice:** requests stay separate (each has its own notes). The admin's Requests page groups them by quiz + topic with "N want this". Approving one marks the others in its group approved with the same job, so every requester sees it being made.

## Design

### Terms
- Terms are UBC-style: `YYYYW1` (Sep–Dec), `YYYYW2` (Jan–Apr, `YYYY` is the year the session started), `YYYYS` (May–Aug). `termOf(date)` gives the current one; the Study form defaults to it and lets you edit it.
- A reel's term is the term of its `created_at`.

### Quizzes
- A quiz is `course · term · name`, plus a date. **The first person to study for it creates it.**
- **Names are normalized:** `Q4`, `quiz4`, `quiz 4` → `Quiz 4`; `mt1`, `midterm 1` → `Midterm 1`; `final` → `Final`; otherwise trimmed and title-cased. The normalized name is unique per course + term.
- **Near-duplicates:** if the normalized name is new but a quiz in the same course + term has the same number with a different word, or a name within edit distance 2, the server answers 409 with `Did you mean Quiz 4 (Dec 3)?` and the suggestion; the client offers "Use Quiz 4" or "Create anyway" (`force: true`).
- **Autocomplete** lists the course + term's quizzes with date and people count.
- **Date:** each member's join stores the date they believe; the quiz date is the most common of these (ties go to the earliest vote). Members can change their vote.
- A quiz is **upcoming** until the end of its date (local day). After that it leaves Upcoming Quizzes and the Study list, and becomes a past-term entry for later terms.
- **Joining** = picking the quiz on Study. **Leaving** removes the membership and the person's automatic classifications for that quiz; manual tags stay.
- Each person may create at most 10 quizzes per day (429 after that).

### Classifications (crowd tags)
- A classification is "person P says reel R is on quiz Q". It is metadata only; nothing about it reaches a prompt that writes narration.
- **Sources** (one row per person, reel and quiz, whatever the source; the first source is kept):
  - `notes` — the reel was made from notes uploaded for that quiz (the creator's vote, written when the reel is published).
  - `save` — the person saved the reel while studying for the quiz (the save call carries the quiz).
  - `card` — the person answered one of the reel's cards right while studying for the quiz.
  - `tag` — the person tagged it by hand. Anyone can tag any reel they can see to any quiz, and remove their own tag.
- **Score** for (R, Q): `voters / max(members, voters)`, where voters are distinct people with a row for (R, Q) and members are Q's members. Shown as "78% say this is on Quiz 4" **only when Q has more than 5 members**; below that, reels show "Tagged by N".
- Only published, non-removed, current-version reels count. Removing a reel drops it from every score; restoring brings it back.
- **Versions:** publishing a new version moves classifications to it, like likes and saves; removing the new version moves them back.

### Topics and gaps
- Each quiz has a **topic list** that anyone studying it can add to (one topic per line, up to 30 per paste, each ≤ 80 characters). The list stays on the quiz, so the next student gets it pre-filled.
- Adding topics runs a **match**: one DeepSeek text call gets the topics and up to 200 candidate reels (published reels of the same course, any author, any term: id, title, series, topics) and returns the reels that teach each topic. Topic text is untrusted and the prompt says so. Without an API key, or if the call fails, a keyword-overlap match is used instead.
- A reel made from notes uploaded for a quiz topic is linked to that topic when it's published.
- The Study page shows a **checklist**: each topic with "✓ 3 reels" or "⚠ none yet".
- A gap never auto-generates. Its action follows the person's **entitlement**:
  - `generate` → **Generate one**: opens Create with the course, quiz and topic filled in.
  - `request` → **Request this reel**: opens Create in request mode with the same fields; notes are required.
  - `upgrade` → **Upgrade to generate** (no plan returns this during the beta; it's the hook for paid tiers).

### Entitlement
- `entitlement(db, user, generationEnabled)` in `server/auth.ts` returns `generate | request | upgrade | none` and is exposed on `PublicUser`. It wraps `can(db, user, 'generate')`: generate when allowed, request otherwise, none for disabled accounts. Every gap button reads it.

### Requests (admin only, as today)
- Job and request inputs may carry `studyFor: { quizId, topic? }`. The worker ignores it (it only reads named keys); it never reaches a prompt.
- The admin's Requests page shows each request's quiz and topic, and groups pending requests with the same quiz + topic with "N want this".
- Approving one enqueues the job (owned by that requester, as today) and marks the others in its group approved with the same job id.

### Past terms
- For quiz Q (course C, term T), past quizzes are quizzes of course C in other, earlier terms whose date has passed.
- Each gets `match = 0.5 × nameMatch + 0.5 × topicOverlap`, where nameMatch is 1 for the same normalized name and topicOverlap is the share of Q's topics also on the old quiz (keys compared case- and space-blind). Ones with `match > 0` are listed by match, labelled e.g. "2025W1 · Quiz 4 · 60% topic overlap", each with its reels and their scores from that term.
- This is a separate, visually distinct section under the current reels.

### Feed tabs
- The Watch tab's switcher becomes three tabs: **For You**, **Upcoming**, **My Courses**.
  - **For You:** published reels from the person's interest courses (followed courses, courses of quizzes they joined, courses of reels they liked or saved) plus adjacent courses. Adjacent = courses other people who follow the same courses also follow, ranked by overlap, filled up to 5 with same-department courses (same subject prefix). With no interests yet, it's every published reel. No quiz cards.
  - **Upcoming:** reels classified to the person's upcoming quizzes, best score first, with chips per course (All · CPSC 313 · CPSC 310). 1–2 quiz cards after each reel, spaced repetition until the quiz date.
  - **My Courses:** as today. Light quiz cards: one every 5 reels, no repetition schedule.
- **Study For feed:** "Study now" on a quiz opens the Watch tab on that quiz alone, with a "Studying CPSC 313 · Quiz 4 ×" pill. Cards as in Upcoming.
- **Settings** (gear, top right of the feed): show/hide each tab, stored per person in `settings.hiddenFeeds`. With all hidden, the feed shows For You and a note "All feeds are hidden. Turn one back on in feed settings."
- A reel opened from a link or Explore always shows, even if the current tab wouldn't include it.
- Feed lists come from `GET /api/study/feed`, fetched when the tab changes, never from `/api/state`.

### Quiz cards
- Generated from the reel's validated script (beats' narration) by one DeepSeek text call from Node (no render, no worker change): 3–5 cards of types multiple choice (4 choices), true/false, and short answer, each tied to a beat.
- Made when a reel is published, and lazily for an older reel the first time a studying feed needs it. At most one run per reel at a time; failed runs retry after an hour, at most 3 times.
- Every card is checked with the worker's generic-content rule (no course codes, "lecture N", "slide N", "exam", "midterm", "final exam", "professor") plus no quiz names such as "Quiz 4"; failing cards are dropped.
- **Answering:** multiple choice and true/false check the choice; short answer shows the answer and the person marks "Got it" / "Missed it".
- **Spaced repetition** (Upcoming and Study For only): a missed card comes back 3 reels later in the same session and is due again the next day; a right answer pushes it to the next day, and two right answers in a row retire it. After the quiz date the card stops being scheduled for that quiz. A right answer while studying also writes a `card` classification.
- A new reel version gets new cards; old cards stay with the old version.

### Study page (new bottom-nav tab "Study")
- **Pick:** course (followed courses first), quiz name with autocomplete, date, term (defaults to current, editable). Submitting joins or creates the quiz.
- **Your upcoming quizzes:** each with date, people count, "Study now".
- **Quiz page:** title `CPSC 313 · Quiz 4`, date (your vote, editable), people studying, Leave; **Study now**; **Upload notes** (opens Create tagged with the quiz); **Add topics**; then the topic checklist, **Reels for this quiz** (score or tag count, a "On this quiz" toggle for your own tag), and **From past terms**.
- **Tagging from the feed:** a rail button opens "Add to a quiz", listing your upcoming quizzes with a toggle each.

### Admin
- **Quizzes:** every quiz with course, term, date, members, reels; rename, set date, merge into another quiz (moves members, classifications and topics; duplicates collapse), delete.
- **People:** "Clear tags" removes all of a person's manual tags.

### Data
New tables (all in `shared/schema.sql`, `IF NOT EXISTS`):
- `quizzes(id, course_code, term, name, name_key, created_by, created_at)`, unique `(course_code, term, name_key)`.
- `quiz_members(quiz_id, user_id, date_vote, joined_at)`, PK `(quiz_id, user_id)`.
- `classifications(user_id, video_id, quiz_id, source, created_at)`, unique `(user_id, video_id, quiz_id)`.
- `quiz_topics(quiz_id, topic, topic_key, added_by, created_at)`, PK `(quiz_id, topic_key)`; `topic_reels(quiz_id, topic_key, video_id)`, PK all three.
- `quiz_cards(id, video_id, beat_index, kind, prompt, choices, answer, explanation, created_at)`; `card_runs(video_id PK, state, attempts, updated_at)`.
- `card_reviews(user_id, card_id, streak, due_at, retired, updated_at)`, PK `(user_id, card_id)`.
- New columns via `db.migrate()`: `requests.quiz_id`, `requests.topic`.
- Per-person `settings` gains `hiddenFeeds: ('foryou'|'upcoming'|'mine')[]`.

## Builder's calls
API shapes; table details; the topic-match and card prompts; the edit-distance and name rules above; exact UI layout within the current study-app look; the demo-only fake Study AI (`SCHOLARREEL_FAKE_STUDY_AI=1`, ignored in production).

## Later
Push notifications when a requested reel is made; paid tiers (`upgrade`); community flags on tags; topic adjacency for For You.
