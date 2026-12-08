# Classifying videos for manifest.csv

Hand this file and `manifest-template.csv` to whoever (or whichever Claude) fills in the manifest. Put the finished
`manifest.csv` in the same folder as the MP4s. `python scripts/seed-reels.py FOLDER --dry-run` checks every row.

One row per video. The header row must stay exactly as in the template. Quote any value that contains a comma
(`"Trees, part 1"`). Save as UTF-8.

| column | required | rule |
|---|---|---|
| `file` | yes | The MP4's exact file name, extension included (`heaps-part1.mp4`). A row whose file isn't in the folder is reported. |
| `course` | yes | Subject letters then a 3-digit number, with an optional letter: `CPSC 221`, `MATH 100`, `BIOL 112`. Use the course the video teaches, not a guess at a similar one. |
| `course_title` | no | The course's full name, up to 160 characters. Only used the first time a course appears on the site. Leave it out after that, or keep it the same on every row. |
| `title` | yes | What a student sees on the reel, up to 100 characters. Say the idea, not the file name: "Why binary search halves the work". Without it the file name becomes the title. |
| `series` | no | A name shared by videos that are parts of one lesson ("Heaps"). Leave empty for a standalone video. |
| `episode` | no | Part number in the series, 1 to 100. |
| `total` | no | Number of parts in the series, 1 to 100, never less than `episode`. Every row of a series has the same `total`. |
| `hook` | no | How the video opens (the feed mixes openings so they don't repeat). One of the values below. Empty means `question`. |

Hook values:

- `question`: opens by asking something ("Why does…?")
- `problem`: opens with a task or a bug to solve
- `puzzle`: opens with a riddle or a counter-intuitive setup
- `analogy`: opens with a comparison to everyday life
- `surprising_number`: opens with a striking figure or statistic

## How to classify

Watch or skim each video, or read its file name and any notes beside it. Fill in `course` and `title` from what is
taught. Group videos into a series only when they are clearly parts of one lesson and are meant to be watched in order.
If the course isn't clear, leave the row out and list the file separately rather than guessing. A wrong course puts the
reel in front of the wrong students.

Topics, the transcript and study cards are not in the manifest. The server makes them from the video's speech after
upload.
