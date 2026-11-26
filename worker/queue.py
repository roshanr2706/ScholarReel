import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from .engine import SHARED


def now_ms():
    return int(time.time() * 1000)


@contextmanager
def connect(data_dir):
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(Path(data_dir) / "scholarreel.sqlite", timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript((SHARED / "schema.sql").read_text(encoding="utf-8"))
    try:
        yield db
    finally:
        db.close()


def heartbeat(data_dir, owner):
    with connect(data_dir) as db:
        now = now_ms()
        db.execute("INSERT INTO worker_health VALUES (1,?) ON CONFLICT(id) DO UPDATE SET heartbeat_at=excluded.heartbeat_at", (now,))
        db.execute("UPDATE jobs SET lease_until=? WHERE lease_owner=? AND state NOT IN ('draft','failed')", (now + 60000, owner))


def claim(data_dir, owner):
    with connect(data_dir) as db:
        db.execute("BEGIN IMMEDIATE")
        now = now_ms()
        db.execute("""UPDATE jobs SET state=CASE WHEN attempts>=2 THEN 'failed' ELSE 'queued' END,
                      error=CASE WHEN attempts>=2 THEN 'Processing was interrupted twice. Try submitting again.' ELSE NULL END,
                      lease_owner=NULL,lease_until=NULL,updated_at=?
                      WHERE state NOT IN ('queued','draft','failed') AND lease_until < ?""", (now, now))
        job = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created_at,id LIMIT 1").fetchone()
        if job:
            state = "rendering" if json.loads(job["input"]).get("kind") == "upload" else "scripting"
            db.execute("UPDATE jobs SET state=?,lease_owner=?,lease_until=?,attempts=attempts+1,updated_at=?,error=NULL WHERE id=?",
                       (state, owner, now + 60000, now, job["id"]))
        db.commit()
        return dict(job) if job else None


def transition(data_dir, job_id, owner, state, error=None):
    with connect(data_dir) as db:
        result = db.execute("UPDATE jobs SET state=?,error=?,updated_at=? WHERE id=? AND lease_owner=? AND lease_until>=?",
                            (state, error, now_ms(), job_id, owner, now_ms()))
        if result.rowcount != 1:
            raise InterruptedError("Job lease was lost")


def finish(data_dir, job_id, owner, metadata):
    with connect(data_dir) as db:
        db.execute("BEGIN IMMEDIATE")
        owned = db.execute("SELECT id FROM jobs WHERE id=? AND lease_owner=? AND lease_until>=?", (job_id, owner, now_ms())).fetchone()
        if not owned:
            raise InterruptedError("Job lease was lost")
        metadata["createdAt"] = now_ms()
        db.execute("INSERT INTO videos (id,course_code,status,metadata,created_at) VALUES (?,?,?,?,?)", (metadata["id"], metadata["courseCode"], "draft", json.dumps(metadata), metadata["createdAt"]))
        db.execute("UPDATE jobs SET state='draft',video_id=?,title=?,updated_at=?,lease_owner=NULL,lease_until=NULL WHERE id=?",
                   (metadata["id"], metadata["title"], now_ms(), job_id))
        db.commit()


def release(data_dir, owner):
    with connect(data_dir) as db:
        db.execute("UPDATE jobs SET state='queued',lease_owner=NULL,lease_until=NULL WHERE lease_owner=? AND state NOT IN ('draft','failed')", (owner,))
