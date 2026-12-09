PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS courses (
  code TEXT PRIMARY KEY,
  title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  data TEXT NOT NULL
);
INSERT OR IGNORE INTO settings VALUES (1, '{"myCourses":[],"voice":"af_heart"}');
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY,
  course_code TEXT NOT NULL REFERENCES courses(code),
  status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
  metadata TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  input TEXT NOT NULL,
  title TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('queued','scripting','voicing','rendering','muxing','draft','failed')),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  video_id TEXT REFERENCES videos(id) ON DELETE SET NULL,
  error TEXT,
  lease_owner TEXT,
  lease_until INTEGER,
  attempts INTEGER NOT NULL DEFAULT 0,
  dismissed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(state, created_at);
CREATE TABLE IF NOT EXISTS reactions (
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('like','save')),
  PRIMARY KEY (video_id, kind)
);
CREATE TABLE IF NOT EXISTS worker_health (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  heartbeat_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pronunciations (
  term TEXT PRIMARY KEY,
  phonemes TEXT,
  spell TEXT,
  source TEXT NOT NULL CHECK (source IN ('wiktionary','deepseek','miss')),
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,
  plan TEXT NOT NULL DEFAULT 'standard',
  limits TEXT NOT NULL DEFAULT '{"generationsPerDay":0}',
  disabled INTEGER NOT NULL DEFAULT 0,
  settings TEXT NOT NULL DEFAULT '{"myCourses":[],"voice":"af_heart"}',
  created_at INTEGER NOT NULL,
  last_active_at INTEGER
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at INTEGER NOT NULL,
  renewed_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS user_reactions (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('like','save')),
  PRIMARY KEY (user_id, video_id, kind)
);
CREATE TABLE IF NOT EXISTS account_links (
  token_hash TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('invite','reset')),
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  created_by TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  used_at INTEGER
);
CREATE TABLE IF NOT EXISTS login_failures (
  key TEXT NOT NULL,
  at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS login_failures_key ON login_failures(key, at);
CREATE TABLE IF NOT EXISTS requests (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  input TEXT NOT NULL,
  title TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('pending','approved','declined')),
  reason TEXT,
  job_id TEXT,
  created_at INTEGER NOT NULL,
  decided_at INTEGER
);
CREATE INDEX IF NOT EXISTS requests_state ON requests(state, created_at);
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('wrong_fact','confusing','mispronounced','visual')),
  sentence_index INTEGER,
  beat_index INTEGER,
  sentence TEXT,
  at_sec REAL,
  note TEXT NOT NULL DEFAULT '',
  reply TEXT,
  reply_by TEXT,
  state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','closed','addressed')),
  addressed_in TEXT,
  created_at INTEGER NOT NULL,
  closed_at INTEGER
);
CREATE INDEX IF NOT EXISTS reports_video ON reports(video_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS reports_one_open ON reports(video_id, user_id, sentence_index)
  WHERE state = 'open' AND sentence_index IS NOT NULL;
CREATE TABLE IF NOT EXISTS dislikes (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, video_id)
);
CREATE TABLE IF NOT EXISTS app_config (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pronunciation_fixes (
  term TEXT PRIMARY KEY,
  say TEXT NOT NULL,
  created_by TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS fix_previews (
  id TEXT PRIMARY KEY,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  result TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  used_at INTEGER
);
CREATE INDEX IF NOT EXISTS fix_previews_video ON fix_previews(video_id, created_at);
CREATE TABLE IF NOT EXISTS quizzes (
  id TEXT PRIMARY KEY,
  course_code TEXT NOT NULL,
  term TEXT NOT NULL,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL,
  date TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE (course_code, term, name_key)
);
CREATE TABLE IF NOT EXISTS quiz_members (
  quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date_vote TEXT,
  joined_at INTEGER NOT NULL,
  PRIMARY KEY (quiz_id, user_id)
);
CREATE INDEX IF NOT EXISTS quiz_members_user ON quiz_members(user_id);
CREATE TABLE IF NOT EXISTS classifications (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
  source TEXT NOT NULL CHECK (source IN ('notes','save','card','tag')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY (user_id, video_id, quiz_id)
);
CREATE INDEX IF NOT EXISTS classifications_quiz ON classifications(quiz_id, video_id);
CREATE TABLE IF NOT EXISTS quiz_topics (
  quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
  topic TEXT NOT NULL,
  topic_key TEXT NOT NULL,
  added_by TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (quiz_id, topic_key)
);
CREATE TABLE IF NOT EXISTS topic_reels (
  quiz_id TEXT NOT NULL,
  topic_key TEXT NOT NULL,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  PRIMARY KEY (quiz_id, topic_key, video_id),
  FOREIGN KEY (quiz_id, topic_key) REFERENCES quiz_topics(quiz_id, topic_key) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE TABLE IF NOT EXISTS quiz_cards (
  id TEXT PRIMARY KEY,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  beat_index INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('mc','tf','short')),
  prompt TEXT NOT NULL,
  choices TEXT,
  answer TEXT NOT NULL,
  explanation TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS quiz_cards_video ON quiz_cards(video_id);
CREATE TABLE IF NOT EXISTS card_runs (
  video_id TEXT PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('running','done','failed')),
  attempts INTEGER NOT NULL DEFAULT 0,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS card_reviews (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  card_id TEXT NOT NULL REFERENCES quiz_cards(id) ON DELETE CASCADE,
  streak INTEGER NOT NULL DEFAULT 0,
  due_at INTEGER NOT NULL,
  retired INTEGER NOT NULL DEFAULT 0,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (user_id, card_id)
);
-- A course at one university: the same code can be a different course elsewhere (UBC's MATH 100 isn't SFU's).
-- courses (above) stays the list of every code in use, which videos refer to.
CREATE TABLE IF NOT EXISTS school_courses (
  school TEXT NOT NULL,
  code TEXT NOT NULL,
  title TEXT NOT NULL,
  PRIMARY KEY (school, code)
);
-- A reel shows at its own university (videos.school, NULL = UBC). Someone at another university can add it to one of
-- their courses after it was suggested to them; then it shows there too, under that course.
CREATE TABLE IF NOT EXISTS reel_links (
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  school TEXT NOT NULL,
  course_code TEXT NOT NULL,
  added_by TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (video_id, school)
);
CREATE INDEX IF NOT EXISTS reel_links_school ON reel_links(school, course_code);
PRAGMA user_version = 1;
