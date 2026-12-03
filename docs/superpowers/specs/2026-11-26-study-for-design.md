# Study For page, feed tabs and quiz cards — brainstorm notes

**Status:** Draft brainstorm, paused 2026-11-26. Accounts shipped 2026-11-26 (branch `accounts`, deployed to can-west-5); **How accounts work today** below records what this design builds on. Not yet approved as a design; open questions are listed at the end.

## Why

Make ScholarReel useful when you're actively studying for something specific (e.g. "CPSC 313 Quiz 4"), not just for casual scrolling. Reuse what classmates (and past years) already made, show what's actually on the quiz, and add active recall only when the person is studying.

Prior art: DoomStudy (doomstudyapp.com, MIT, open source) does text quiz cards over looping background video. ScholarReel's difference is real narrated explainer reels; quiz cards are added on top of them, not instead.

## How accounts work today (what this builds on)

Shipped on 2026-11-26 in `server/auth.ts`, `server/auth-routes.ts`, `server/admin.ts`, `server/app.ts`, `server/db.ts` and `shared/schema.sql`.

**People**
- Username and password only. There is one admin, set by `ADMIN_USERNAME`/`ADMIN_PASSWORD` in `.env`. There is no open sign-up: the admin makes 7-day single-use invite links and 24-hour reset links.
- `users` has `plan` (default `'standard'`), `limits` JSON (`{"generationsPerDay": 0}` for most people, `null` = unlimited) and `disabled`. The admin flips **Can generate** (sets `generationsPerDay` to `null` or `0`) and can disable an account, which ends its sessions.
- Per-person `settings` JSON holds `myCourses` and `voice`. The `courses` list is global, and anyone can add to it.

**The one permission check**
- `can(db, user, 'generate' | 'admin')` in `server/auth.ts`.
  - Today it answers yes or no, and `generate` counts the person's jobs since local midnight against `generationsPerDay`.
  - The UI reads `user.canGenerate` and shows **Make a reel** or **Request a reel**.
- This is the entitlement check proposed under *Permissions and future tiers*. To support it:
  - widen it to return `generate | request | upgrade`;
  - read limits from `plan` instead of per-user overrides.
- Every caller already goes through it, so tiers are new plans and limits, not new checks.

**Reels and visibility**
- `videos.owner_id`: the person whose job made the reel. A trigger copies it from `jobs.owner_id`. Reels include `authorId`, `authorName` and `mine`.
- Who sees what:
  - Drafts are visible only to their owner; anyone else gets 404.
  - Published reels are visible to everyone.
  - `removed_at` hides a reel from everyone (soft delete; only the author or admin can remove, only the admin can restore).
- Likes and saves are per person in `user_reactions(user_id, video_id, kind)`. Kind is `like` or `save`, with no context of *why*.

**Requests**
- `requests(owner_id, input, title, state pending|approved|declined, reason, job_id)`.
  - `input` is a full reel job (course, notes, voice…), so **notes are required today**.
  - Each person can have up to 5 pending requests.
- **Only the admin fulfils requests.** Approving enqueues a job owned by the *requester*, so the reel lands in their drafts. Declining shows the reason on their shelf.
- Nothing merges duplicates or counts supporters.

**Updates and notifications**
- None. The UI polls `GET /api/state` every 2.5 s, and that one snapshot carries reels, jobs, courses, settings, likes, saves, requests and the user.
- Request status shows on the shelf (*Waiting for the admin / Approved: being made / Declined*).

**Plumbing to reuse**
- Schema changes go in `shared/schema.sql` with `IF NOT EXISTS`.
- New columns are added in `db.migrate()` via `PRAGMA table_info` checks; don't use `user_version`, because the Python worker re-runs schema.sql.
- `db.transaction` can nest.
- HTTP tests use `server/testkit.ts` (`fixture()`, `userCaller()`).

### What that means for this design
- **Classifications** need a new table such as `classifications(user_id, video_id, quiz_id, source)` with `UNIQUE(user_id, video_id, quiz_id)`, which gives "one person = one vote". Only published, non-removed reels count, so removing a reel drops it from every score and restoring brings it back. Store the creator's vote as an ordinary row.
- **"Saving a reel while studying for it"** isn't visible in `user_reactions` today. Either the save call carries the active quiz (and writes a classification) or saves made while a Study For feed is open are tagged. Keep likes and saves themselves unchanged.
- **Quizzes and sign-ups** are new: `quizzes(id, course_code, term, name, date, created_by)` and `quiz_members(quiz_id, user_id)`. The "more than 5 people" threshold counts `quiz_members`. Nothing has a term yet; `videos.created_at` gives the term a reel was made in.
- **The gap action's three states** map directly onto the widened `can()`. A disabled person gets nothing, as today.
- **Combined requests** need `request_supporters(request_id, user_id)`, plus a topic-only request whose `input` has no notes, which means answering open question 2 first. The cap of 5 pending requests should count requests you *started*, not ones you joined.
- **Who fulfils requests** (open question 1): today it's the admin's Requests page. A demand-sorted board for anyone with Can generate means:
  - a non-admin approve path;
  - checking `can(fulfiller,'generate')` (and `generationEnabled`, which approve doesn't check today);
  - choosing whose quota a job uses and who owns the reel. Today it's the requester; the fulfiller may want it on their own shelf.
- **"Requesters are notified"**: with no notifications, the first version is the shelf status plus the reel showing up in their Study For feed. Push notifications come later.
- **Feed tabs and hidden feeds** belong in per-person `settings` (`hiddenFeeds`, active quiz ids). That also answers half of open question 6: the default is per user.
- **Moderation** (open question 7): the admin can already disable accounts and remove any reel. Quizzes and tags will need an admin "merge/delete quiz" and "clear this person's tags" in the Admin page, which already has People, Requests and Removed sections.
- **Load.** `/api/state` is polled every 2.5 s for everyone. Study For data (scores, quiz lists, past terms) should come from its own endpoints fetched on demand, not from the snapshot.
- **Feedback plan (plan 2)** will add "regenerate with fixes", where the old version becomes unlisted. Classifications and quiz cards should follow the reel to its new version (a `superseded_by` link) so scores aren't reset.
- **Generic-content rule** is unchanged: quiz and course names stay in metadata and never reach prompts that write narration.

## Decided

### Study For page
- User enters what they're studying for: course + assessment (e.g. `CPSC 313 · Quiz 4`). Term defaults to the current one (e.g. `2026W1`), editable.
- Shows:
  - **Reels for this quiz** with a crowd score, e.g. "78% say this is on Quiz 4". The score is only shown once **more than 5 people** are signed up for that quiz; below that, reels show without a number.
  - **From past terms**: a separate, visually distinct section with what earlier terms classified as this quiz.
- Two ways to contribute:
  - **Upload notes**: auto-tagged with course, term and quiz, then turned into reels.
  - **Upload just topics**: AI matches each topic to existing reels (this course, others' reels, past terms).

### Tags (never in the video)
Tags are metadata only. The generic-content rule still applies: narration and visuals never mention course codes, quiz names, lectures, etc.

Two kinds (proposal, agreed in spirit):
- **Facts about the reel**, set once: course, topic(s), type (proof, walkthrough, worked example…), term created.
- **Classifications**: "user U says reel R is on `CPSC 313 · 2026W1 · Quiz 4`". The % score comes from these. Keeping them separate lets one reel belong to Quiz 4 this year and the midterm next year without editing the reel.

### How classifications are counted
- **Automatic signals:** uploading notes under the quiz, saving a reel while studying for it, answering its quiz cards correctly.
- **Manual tagging:** anyone can tag any reel (theirs or others') to a quiz, and remove their own tag.
- **One person = one vote per reel**, however many signals they produce. The creator's tag also counts once.
- Score = share of people studying for the quiz who connected the reel to it.

### Past terms matching (my call, not yet confirmed)
Match earlier terms by **quiz name + topic overlap**, labelled e.g. "2025W1 Quiz 4 · 60% topic overlap", so renumbered quizzes still appear and name-only coincidences rank lower.

### Quiz entities
- **The first student who studies for it creates it**: name + date.
- Autocomplete shows existing quizzes for the term, with date and number of people studying.
- Names are normalized ("Q4", "quiz4" → "Quiz 4"); near-duplicates prompt "Did you mean Quiz 4 (Dec 3)?" before creating.
- Date is editable; if people disagree, the most common date wins.
- After the date passes, the quiz leaves Upcoming Quizzes and becomes a past-term entry (feeds "From past terms" next year).

### Feed page
- Tabs at the top:
  - **For You**: all courses you've shown interest in plus adjacent ones. Bored-but-productive scrolling.
  - **Upcoming Quizzes**: separated per course (CPSC 313, CPSC 310, …).
  - **My Courses**: the courses you're enrolled in.
- **Settings (top right)**: hide/unhide each feed.
- Existing app already has a `My Courses | For You` switcher (top-left); this extends it.

### Quiz cards (active recall)
- Generated from the reel's validated script (one extra LLM call, no rendering).
- Types: multiple choice, true/false, short Q&A.
- Tied to reels: 1–2 cards right after the reel they're about.

| Tab | Quiz cards |
|---|---|
| For You | None |
| My Courses | Light: one card every 4–5 reels, no repetition schedule |
| Upcoming Quizzes | 1–2 after each reel, spaced repetition until the quiz date |
| Study For feed | Same as Upcoming Quizzes |

Spaced repetition: missed cards come back a few reels later and the next day, until the quiz date; cards you get right fade out.

### Topic list → gaps
- Results come back as a **topic checklist**: each topic with its matched reels and coverage ("✓ 3 reels" / "⚠ none yet").
- Topics are saved on the quiz so the next student gets them pre-filled; they also feed past-term topic-overlap matching.
- A topic with no reel shows the gap and an action, never auto-generates (renders are CPU-heavy and serial).

### Permissions and future tiers
The gap action depends on what the user may do:
- **Can generate** → "Generate one"
- **Can only request** → "Request this reel"
- **Future (paid tiers, after beta)** → "Upgrade to generate"

Build for tiers now (proposal; the `plan` column and single `can()` check already exist, see above):
- Each account has a **plan** (beta generator, beta requester; later free/paid). The plan defines capabilities (generate, request) and limits (e.g. generations per month, open requests).
- **One entitlement check** returns `generate | request | upgrade`; every button uses it. Adding paid tiers = new plans and limits, not feature rewrites.
- **Requests are combined**: requesting an already-requested topic adds you to it ("👥 12 want this"). Counts show what to make first.
- Requesters are notified when the reel is made, and it appears in their Study For feed.

## Open questions (resume here)

1. **Who fulfils requests?** Any user who can generate (a request board sorted by demand, my pick) vs only admins (what accounts do today). Was the question on the table when paused. If anyone can: whose shelf gets the reel, and whose daily limit does it use?
2. **Notes for requests.** The pipeline generates from notes; a request is often just a topic. Does the fulfiller have to attach notes, or may the AI write from general knowledge (risk: doesn't match what the class covers)?
3. **Past-terms matching**: confirm name + topic overlap vs name only.
4. **For You "adjacencies"**: how adjacent courses are found (prerequisites, co-enrolment of other users, topic overlap?).
5. **"Signed up for a quiz"**: is it just entering it on Study For, and can you leave?
6. **Hidden feeds**: if all tabs are hidden, what shows? (Per user: it goes in `settings`.)
7. **Moderation / abuse** of manual tags and quiz creation (wrong dates, junk quizzes).

## Next steps after accounts land
1. Answer the open questions above.
2. Lay out build approaches and pick one.
3. Turn this into an approved design, then a plan.
