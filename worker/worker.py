import json
import logging
import os
from pathlib import Path
import signal
import threading
import uuid
from .pipeline import generate, regenerate
from .import_video import import_video
from .queue import claim, finish, heartbeat, release, transition


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data_dir = Path(os.environ.get("DATA_DIR", "data")).resolve()
    # Layout checks build Manim text in this process, and Manim caches it under ./media. In the image the working
    # directory (/app) isn't writable, so point the cache into the data volume.
    try:
        from manim import config
        config.media_dir = str(data_dir / "work" / "manim")
    except ImportError:
        pass
    stop = threading.Event()
    owner = str(uuid.uuid4())
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    def pulse():
        while not stop.is_set():
            try:
                heartbeat(data_dir, owner)
            except Exception:
                logging.exception("Worker heartbeat failed")
            stop.wait(10)

    heartbeat(data_dir, owner)
    thread = threading.Thread(target=pulse, daemon=True)
    thread.start()
    logging.info("Generation worker started")
    try:
        while not stop.is_set():
            job = claim(data_dir, owner)
            if not job:
                stop.wait(2)
                continue
            try:
                logging.info("Processing job %s", job["id"])
                job_input = json.loads(job["input"])
                pipeline = {"upload": import_video, "regenerate": regenerate}.get(job_input.get("kind"), generate)
                metadata = pipeline(job_input, job["id"], data_dir,
                    lambda stage: transition(data_dir, job["id"], owner, stage), stop)
                finish(data_dir, job["id"], owner, metadata)
                if job_input.get("kind") == "upload":
                    try:
                        (data_dir / "uploads" / job_input["uploadFile"]).unlink(missing_ok=True)
                    except OSError:
                        logging.warning("Could not remove the temporary upload for %s", job["id"])
                logging.info("Draft ready for job %s", job["id"])
            except InterruptedError:
                if not stop.is_set():
                    logging.warning("Job lease lost: %s", job["id"])
            except Exception as error:
                # Provider errors can contain request details; store a useful bounded reason, never credentials.
                message = str(error).replace(os.environ.get("DEEPSEEK_API_KEY") or "\0", "[redacted]")[:1500]
                logging.error("Job %s failed: %s", job["id"], message)
                transition(data_dir, job["id"], owner, "failed", message)
    finally:
        stop.set()
        thread.join(timeout=5)
        release(data_dir, owner)


if __name__ == "__main__":
    main()
