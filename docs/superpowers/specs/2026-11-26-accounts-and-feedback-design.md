# Accounts, feedback and "regenerate with fixes": design

**Status:** awaiting approval · **Date:** 2026-11-26

## Why
ScholarReel is about to go on the public internet at `https://scholarreel.artemiswest.duckdns.org`, and it has no login. Today anyone who finds it could spend the owner's DeepSeek credit, or publish and delete any reel. The owner also wants other people (invited friends and classmates) to use it like a TikTok account. Those people, often without deep subject knowledge, should be able to say when a reel is wrong or confusing, and authors should be able to fix it without starting over.

## Goals
- Only invited people can use the app. Each person has their own shelf, saves, likes, courses and default voice.
- The admin (credentials in `.env`) manages people without ever seeing their passwords.
- Generating with DeepSeek is a privilege the admin grants per account. Everyone else can still *request* reels.
- Viewers can report problems at the exact moment they happen. Once enough reports pile up, the author can regenerate a fixed version after previewing what will change.

**Non-goals:** open sign-up; email, social login or 2FA; private messages; following other users; anything that physically deletes video files.
**Anti-goals (a failure even if it "works"):**
- One wrong comment "fixes" a correct reel into an incorrect one.
- An uninvited person can watch, generate, or reach media files.
- A user can see or recover another user's password.
- A removed reel's files are actually deleted.

## Constraints
- Same stack: Express + SQLite (`node:sqlite` in `server/db.ts`, also opened by the Python worker), React UI, Python worker. No new external services.
- Never log or return password hashes or reset/invite tokens, except the single response that creates a link for the admin.
- Must work over plain http on the LAN (`http://192.168.1.165:3017`) and over https behind Nginx Proxy Manager. The Secure cookie flag is set only when the request came over https (`X-Forwarded-Proto`).
- Existing data must survive. Reels, jobs and the global settings row from before accounts belong to the admin account.

## Approaches considered (feedback)
1. **Simple comments:** a free-text note with each dislike, and DeepSeek rewrites the whole reel. Cheapest, but vague notes give poor fixes and a full rewrite breaks parts that were right.
2. **Pinned error reports:** the viewer pins a moment and picks a type, and only the flagged parts are rewritten. Fixes are better targeted, but the author still can't stop a wrong report from being acted on.
3. **Pinned reports plus an author preview (chosen):** like 2, but before regenerating the author sees a plain-language list of what will be fixed or clarified and can untick items. This protects against the first anti-goal, and it suits authors who don't know the subject deeply.

## Design

### Accounts and sign-in
- **Admin:** `ADMIN_USERNAME` / `ADMIN_PASSWORD` in `.env`. On start, the server makes sure that account exists and keeps its password in sync with `.env` (changing `.env` and restarting resets it). The admin is a normal account with a shelf, plus admin powers, and can always generate. If either variable is missing, the server refuses to start in production mode and prints why.
- **Invites:** the admin creates an invite link (valid 7 days, single use). The person opens it, picks a username (3–24 characters: letters, digits, `_` `.` `-`, case-insensitive unique) and a password (at least 10 characters), and is signed in. There is no other way to get an account.
- **Password reset:** the admin presses "Reset link" next to a user, which gives a one-time link valid for 24 hours. Opening it lets that user set a new password. Using it signs out that user's other sessions. Creating a new link cancels any earlier unused one.
- **Sessions:** an http-only, SameSite=Lax cookie holding a random token. The database stores only a hash of the token. Sessions last 30 days and renew on use. Signing out ends the current session.
- **Password storage:** Node's built-in `crypto.scrypt` with a per-user salt (no new dependency), compared in constant time.
- **Brute force:** after 5 failed sign-ins for a username or an IP within 15 minutes, that username/IP waits 15 minutes. The error message is the same whether the username exists or not.
- **What needs sign-in:** everything except the sign-in page, the invite and reset pages, `/healthz` and `/readyz`, and the static app shell (manifest, icons, service worker, voice samples). `/media/*` needs sign-in too, so a leaked video URL doesn't play for strangers. The service worker must not cache API responses for signed-out use.
- **Disabling:** the admin can disable an account. That ends its sessions and stops it signing in. Its published reels stay up.

### What belongs to whom
- **Per user:** the courses they follow ("my courses"), default voice, likes, saves, dislikes, reports. *Builder's call:* the course catalog (code → title) stays shared, so a code means the same course for everyone and shared feeds and search are unchanged.
- **Per reel:** an author (the account that asked for or generated it). The Watch and Explore feeds show every listed, published reel from everyone. "My study shelf" shows the user's own reels, drafts, requests and saves.
- **Removing a reel:** only its author (or the admin) can remove it. Removing sets it to *removed*, which hides it from everyone, its author included. The files stay. The admin can see removed reels and restore them.
- **Uploading a finished video** (the existing Upload tab) needs the generation switch, the same as generating.

### Generation switch and requests
- The admin turns "Can generate" on or off per account. With it, Create works as it does today.
- **Built for plans later, shown as a switch now.** Free accounts will later be limited, for example to watching plus one generation a day. So the account stores *what it may do*, not a bare yes/no. For example, a `plan` name plus limits such as `generationsPerDay` (none = unlimited, 0 = cannot generate), and every generation records who started it and when, so a daily count is one query. All permission checks go through one server function (`can(user, "generate")`) that reads those limits. Today the admin UI shows only a **Can generate** yes/no, which sets the limit to unlimited or 0. Nothing about plans, quotas or upgrades appears anywhere in the UI.
- Without it, Create turns into **Request a reel**. The notes go to the admin's **Requests** queue, and nothing runs yet. The admin approves the request, which starts the normal job (the requester is the author), or declines it with a short reason that the requester sees on their shelf.
- When the draft is ready, the requester reviews and publishes it, as today.

### Feedback
- **Like / dislike:** a reel can have one of these per user, and dislikes count only when they come with a report. Like and dislike counts are shown only to the author and the admin.
- **Report a problem:** from the reel (or the Script tab), the viewer taps the sentence or moment that's wrong. The default is the beat on screen when they tapped. They pick a type: *Wrong fact*, *Confusing*, *Mispronounced* or *Visual problem*, and add a note (required for Wrong fact and Confusing, up to 500 characters). Each user can make at most one open report per sentence. Authors can't report their own reels. Uploaded videos have no script, so a report on one pins a timestamp instead of a sentence.
- **Reports are public** under the reel, like comments. Each shows the type, the quoted sentence, the note and the reporter's username.
- **Mispronounced** reports go into an admin list, where the admin can add a fix to the saved pronunciations. They don't count toward regeneration, because pronunciation can be fixed without one.
- **Author replies:** the author can reply once to a report, which closes it. A closed report still counts toward the threshold, and its dislike stays. At regeneration it counts as "viewers found this confusing; the author explained: …", so the fix makes that point clearer rather than changing the facts.

### Regenerate with fixes
- **When:** at least `FEEDBACK_THRESHOLD` **different people** (never the author) have reports on the reel, open or closed, not counting Mispronounced. *Builder's call:* counting people rather than reports means one viewer can't unlock regeneration alone. Uploaded videos never offer it, since there is no script to fix. Their reports stay visible to the author. It defaults to 3 and the admin can change it in admin settings. Only its author sees **Regenerate with fixes**.
- **Preview:** a DeepSeek call that is cheap and does not render reads the current script and all reports. It returns a plain list of proposed changes, each linked to the reports it answers. Each item is either **Fix** (the report is right) or **Clarify** (closed or "Confusing" reports), or it's listed under **Not changing** with a one-line reason (the report seems wrong). The author unticks anything they disagree with and confirms. *Builder's call on cost:* any eligible author can run the preview, because it's a single short text call with no voice or render. It's limited to 3 previews per reel per day. Authors without the generation switch then send their confirmed list to the admin's Requests queue, and the render only runs on approval.
- **Regeneration:** the worker rewrites only the beats that the ticked items point to, keeping the rest of the spec as is. Then it runs the usual validation (and the A+B pre-render checks once they exist) and renders a new reel.
- **Versions:** the new reel is version n+1 of **that one episode** (*builder's call*). Other episodes in the series keep their own versions, and series navigation always shows each episode's newest published version. The new reel and its author reviews and publishes it like any draft. On publishing:
  - The old version becomes **unlisted**. It's gone from feeds and search, but its link still works.
  - Opening the old version by link shows a popup, "A new version of this video is available", with a button to open it.
  - Reports on the old version are marked "addressed in version n+1", and the new version starts with no feedback.
  - Likes and saves move to the new version. Saves also keep a pointer so a user's shelf shows the newest version.

### Admin pages (inside the app, admin only)
- **People:** username, joined date, last active, can-generate switch, disabled switch, reel count, and buttons for an invite link and a reset link. Password hashes are never shown or sent.
- **Requests:** new-reel and regeneration requests, each with Approve and Decline (with a reason).
- **Pronunciations:** open Mispronounced reports, each with a field to add a saved pronunciation.
- **Removed reels:** each with Restore.
- **Settings:** feedback threshold.

## The builder's calls
Table layout and migrations; API shapes; exact UI layout, within the existing cute-study-app style; the preview prompt and how it answers "which beats"; rate-limit storage; how saves follow versions. Accounts ship first as their own plan, then feedback and regeneration as a second plan built on them.

## Later
Account plans and quotas (for example free = watch plus 1 generation a day), using the limits and the per-generation records above; open sign-up with admin approval; per-user generation quotas; emailed resets; following people.
