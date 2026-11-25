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
PRAGMA user_version = 1;
