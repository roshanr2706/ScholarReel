import os
import signal
import subprocess
import time


def run(command, stop, timeout=1800, cwd=None):
    # Argument arrays only: model-provided strings never enter a shell or a command line.
    import tempfile
    with tempfile.TemporaryFile() as log:
        child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, cwd=cwd,
                                 start_new_session=os.name != "nt")
        start = time.monotonic()
        while child.poll() is None:
            if stop.is_set() or time.monotonic() - start > timeout:
                if os.name != "nt":
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
                child.wait()
                if stop.is_set():
                    raise InterruptedError("Worker is stopping")
                raise TimeoutError(f"{command[0]} exceeded its time limit")
            stop.wait(0.25)
        log.seek(0, 2)
        size = log.tell()
        log.seek(max(0, size - 8000))
        output = log.read().decode("utf-8", errors="replace")
        if child.returncode:
            raise RuntimeError(f"{command[0]} failed: {output[-3000:]}")
        return output
