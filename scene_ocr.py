"""Windows build: text of each automatic scene, read locally (nothing leaves the computer).

Beautify cannot look at the pictures; it gets the .txt next to each one. The engine is the one
built into Windows (ocr_windows.ps1): well under a second per picture in its own low-priority
process, so it neither slows the live transcription down nor can take the recording with it.
If Windows has no Spanish/English OCR language, the scenes go to *fallback* (easyocr in main.py).
"""

from __future__ import annotations

import base64
import queue
import subprocess
import sys
import threading
from pathlib import Path

SCRIPT = Path(__file__).with_name("ocr_windows.ps1")
TIMEOUT_SEC = 30
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)


class WindowsOcr:
    """One PowerShell process answering line by line; started on first use."""

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.answers: queue.Queue = queue.Queue()

    def _start(self):
        self.proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(SCRIPT)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", creationflags=FLAGS)
        self.answers = answers = queue.Queue()

        def read(out):
            for line in out:
                answers.put(line.strip())
            answers.put("ERR the OCR process ended")
        threading.Thread(target=read, args=(self.proc.stdout,), daemon=True).start()
        first = self._answer()
        if not first.startswith("READY"):
            self.close()
            raise RuntimeError(first)

    def _answer(self) -> str:
        try:
            return self.answers.get(timeout=TIMEOUT_SEC)
        except queue.Empty:
            self.close()            # its late answer must not be taken for the next picture's
            return "ERR timeout"

    def read(self, path: str) -> str:
        if self.proc is None or self.proc.poll() is not None:
            self._start()
        self.proc.stdin.write(base64.b64encode(str(Path(path).resolve()).encode("utf-8")).decode("ascii") + "\n")
        self.proc.stdin.flush()
        ans = self._answer()
        if not ans.startswith("OK"):
            raise ValueError(ans)
        return base64.b64decode(ans[2:].strip()).decode("utf-8")

    def close(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc = None


class SceneOcr:
    """put(scene id, picture) from the frames thread; writes <picture>.txt in the background."""

    def __init__(self, fallback=None):
        self.fallback = fallback            # callable(path) when Windows OCR is not available
        self.engine: WindowsOcr | None = WindowsOcr()
        self.pending: dict[int, str] = {}   # latest picture per scene: a scene that keeps
        self.cv = threading.Condition()     # changing is read once, not at every change
        self.busy = False
        self.closing = False
        self.done = 0
        self.thread = threading.Thread(target=self._loop, daemon=True, name="scene-ocr")
        self.thread.start()

    def put(self, scene_id: int, path: str):
        with self.cv:
            self.pending[scene_id] = path
            self.cv.notify_all()

    def _loop(self):
        while True:
            with self.cv:
                while not self.pending and not self.closing:
                    self.cv.wait()
                if not self.pending:
                    return
                sid = next(iter(self.pending))
                path = self.pending.pop(sid)
                self.busy = True
            try:
                self._one(path)
            finally:
                with self.cv:
                    self.busy = False
                    self.cv.notify_all()

    def _one(self, path: str):
        if not Path(path).exists():
            return
        if self.engine is not None:
            try:
                Path(path).with_suffix(".txt").write_text(self.engine.read(path), encoding="utf-8")
                self.done += 1
                return
            except ValueError as e:         # this picture only
                print(f"[scene OCR] {Path(path).name}: {e}", file=sys.stderr)
                return
            except Exception as e:
                print(f"[scene OCR] Windows OCR not available ({e}); using easyocr", file=sys.stderr)
                self.engine.close()
                self.engine = None
        if self.fallback:
            self.fallback(path)

    def close(self, timeout: float = 60.0):
        """Finish what is queued (at most *timeout* seconds) and stop the engine."""
        with self.cv:
            self.closing = True
            self.cv.notify_all()
        self.thread.join(timeout)
        if self.engine is not None:
            self.engine.close()


if __name__ == "__main__":      # python scene_ocr.py picture.jpg …
    import time
    eng = WindowsOcr()
    for p in sys.argv[1:]:
        t0 = time.time()
        txt = eng.read(p)
        sys.stdout.reconfigure(encoding="utf-8")
        print(f"--- {p} ({time.time() - t0:.2f}s, {len(txt)} chars)\n{txt}")
    eng.close()
