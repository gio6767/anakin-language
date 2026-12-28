"""Runs an ANAKIN program in its own process, so it can be stopped at any time."""

import codecs
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

MAIN = Path(__file__).resolve().parent / "main.py"


def python_executable() -> str:
    """The console version of Python, even if the editor was started with pythonw."""
    path = Path(sys.executable)
    if path.stem.lower() == "pythonw":
        return str(path.with_name("python" + path.suffix))
    return str(path)


class Runner:
    def __init__(self, path: Path | None = None, cwd: Path | None = None) -> None:
        """Run a .ani file, or with no path, the interactive prompt.

        cwd is the folder the program's own file names refer to.
        """
        # A bounded queue makes a program that prints endlessly wait for the reader.
        self.output: queue.Queue[str | None] = queue.Queue(maxsize=100)
        self.process = subprocess.Popen(
            [python_executable(), "-u", str(MAIN), *([str(path.resolve())] if path else [])],
            cwd=cwd or (path.parent if path else None),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "ANAKIN_STUDIO": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.stopped = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        # Read whatever is available: an 'ask' prompt has no newline after it.
        while chunk := os.read(self.process.stdout.fileno(), 4096):
            self._put(decoder.decode(chunk).replace("\r", ""))
        self.process.wait()
        self._put(None)  # marks the end of the program

    def _put(self, item: str | None) -> None:
        while not self.stopped.is_set():
            try:
                self.output.put(item, timeout=0.1)
                return
            except queue.Full:
                pass

    def send(self, line: str) -> None:
        """Answer an 'ask'."""
        try:
            self.process.stdin.write((line + "\n").encode("utf-8"))
            self.process.stdin.flush()
        except (OSError, ValueError):
            pass  # the program has already finished

    def stop(self) -> None:
        self.stopped.set()
        self.process.kill()
        self.process.wait()
