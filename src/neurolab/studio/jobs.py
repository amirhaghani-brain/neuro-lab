"""Commands and scripts that run for the Studio, several at once, each as a process of its own."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from time import time
from typing import Any, Deque, Dict, List, Optional, Sequence
from collections import deque

from ..core.package import PACKAGE, WINDOWS, only_neurolab, ourselves
from ..engine.stage import FOLDER

SCRATCH = "neurolab-studio-"
MOST_TEXT = 400_000        # characters of output that are kept
MOST_JOBS = 60             # finished ones that are remembered
_PROGRESS = re.compile(r"^\x1e([\d.]+) (.*)")
_MARK = re.compile(r"^\x1e(SAVED|SHOW|LINE) (.*)")


@dataclass
class Job:
    id: str
    title: str
    words: List[str]
    kind: str = "command"                 # or "script"
    state: str = "waiting"                # waiting, running, done, failed, stopped
    made: float = field(default_factory=time)
    began: float = 0.0
    ended: float = 0.0
    part: float = 0.0
    step: str = ""
    text: str = ""
    cut: int = 0                          # characters that were dropped from the front
    saved: List[str] = field(default_factory=list)
    pages: List[str] = field(default_factory=list)
    bad_line: int = 0                     # the line of a script where it stopped
    code: Optional[int] = None
    stage: Optional[Path] = None
    process: Optional[subprocess.Popen] = None
    tag: str = ""

    def told(self, since: int = 0) -> Dict[str, Any]:
        begin = max(0, since - self.cut)
        return {"id": self.id, "title": self.title, "command": "lab " + _joined(self.words) if self.kind == "command" else "", "kind": self.kind, "state": self.state,
                "made": self.made, "seconds": round((self.ended or time()) - self.began, 2) if self.began else 0.0, "part": self.part, "step": self.step,
                "text": self.text[begin:], "length": self.cut + len(self.text), "saved": self.saved, "pages": len(self.pages), "line": self.bad_line, "code": self.code, "tag": self.tag}


def _joined(words: Sequence[str]) -> str:
    import shlex

    return shlex.join(words)


class Jobs:
    """Starts them, listens to them, stops them. As many run at once as the computer has cores to spare."""

    def __init__(self, workspace: Path, at_once: int = 0):
        self.workspace = workspace
        self.at_once = at_once or max(2, min(6, (os.cpu_count() or 2) - 1))
        self.all: Dict[str, Job] = {}
        self.waiting: Deque[Job] = deque()
        self.lock = threading.RLock()
        self.count = 0
        _sweep()
        self.scratch = Path(tempfile.mkdtemp(prefix=f"{SCRATCH}{os.getpid()}-"))
        self.changed = 0

    def command(self, words: List[str], tag: str = "") -> Job:
        return self._add(Job(self._id(), " ".join(words[:4]), words, "command", tag=tag))

    def script(self, path: Path, title: str, tag: str = "", python: str = "") -> Job:
        job = Job(self._id(), title, [python or sys.executable, "-u", str(PACKAGE / "studio" / "runner.py"), str(path)], "script", tag=tag)
        return self._add(job)

    def _id(self) -> str:
        with self.lock:
            self.count += 1
            return str(self.count)

    def _add(self, job: Job) -> Job:
        with self.lock:
            job.stage = self.scratch / job.id
            job.stage.mkdir()
            self.all[job.id] = job
            self.waiting.append(job)
            finished = [j for j in self.all.values() if j.ended]
            for old in finished[: max(0, len(finished) - MOST_JOBS)]:
                self.all.pop(old.id, None)
                if old.stage:
                    shutil.rmtree(old.stage, ignore_errors=True)
        self._next()
        return job

    def _next(self) -> None:
        with self.lock:
            while self.waiting and sum(j.state == "running" for j in self.all.values()) < self.at_once:
                job = self.waiting.popleft()
                if job.state != "waiting":
                    continue
                self._start(job)
            self.changed += 1

    def _start(self, job: Job) -> None:
        env = {**os.environ, "COLUMNS": "92", "LINES": "40", "FORCE_COLOR": "1", "COLORTERM": "truecolor", "TERM": "xterm-256color",
               "NEUROLAB_PROGRESS": "1", "NEUROLAB_STUDIO": "1", FOLDER: str(job.stage), "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg", "PYTHONUNBUFFERED": "1",
               "NEUROLAB_WORKSPACE": str(self.workspace)}
        env.pop("NO_COLOR", None)
        env["PYTHONPATH"] = os.pathsep.join([only_neurolab(self.scratch), *filter(None, [env.get("PYTHONPATH")])])
        words = job.words if job.kind == "script" else ourselves("-w", str(self.workspace), *job.words)
        job.began, job.state = time(), "running"
        try:
            job.process = subprocess.Popen(words, cwd=self.workspace, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           text=True, encoding="utf-8", errors="replace", start_new_session=True)
        except OSError as error:
            job.state, job.ended, job.text = "failed", time(), f"It could not start: {error}\n"
            return
        threading.Thread(target=self._watch, args=(job,), daemon=True).start()

    def _watch(self, job: Job) -> None:
        process = job.process
        assert process is not None
        readers = [threading.Thread(target=self._listen, args=(job, stream), daemon=True) for stream in (process.stdout, process.stderr)]
        for reader in readers:
            reader.start()
        for reader in readers:
            reader.join()
        job.code = process.wait()
        with self.lock:
            job.ended = time()
            if job.state == "running":
                job.state = "done" if job.code == 0 else "failed"
            job.part = 1.0 if job.state == "done" else job.part
            job.step = ""
        self._next()

    def _listen(self, job: Job, stream: Any) -> None:
        for line in stream:
            found = _PROGRESS.match(line)
            mark = _MARK.match(line)
            with self.lock:
                if found:
                    job.part, job.step = min(1.0, float(found[1])), found[2].strip()
                elif mark:
                    what, value = mark[1], mark[2].strip()
                    if what == "SAVED":
                        job.saved.append(value)
                    elif what == "SHOW":
                        job.pages.append(value)
                    elif value.isdigit():
                        job.bad_line = int(value)
                else:
                    job.text += line
                    if len(job.text) > MOST_TEXT:
                        extra = len(job.text) - MOST_TEXT // 2
                        job.text, job.cut = job.text[extra:], job.cut + extra

    def stop(self, id: str) -> bool:
        job = self.all.get(id)
        if job is None or job.ended:
            return False
        with self.lock:
            was, job.state = job.state, "stopped"
            if was == "waiting":
                job.ended = time()
                return True
        if job.process is not None:
            _end(job.process)
        return True

    def close(self) -> None:
        for job in list(self.all.values()):
            if job.process is not None and job.process.poll() is None:
                job.state = "stopped"
                _end(job.process)
        shutil.rmtree(self.scratch, ignore_errors=True)


def _sweep() -> None:
    """Remove what a Studio left behind that was cut off, by a power cut for example."""
    for folder in Path(tempfile.gettempdir()).glob(SCRATCH + "*-*"):
        number = folder.name[len(SCRATCH):].split("-")[0]
        try:
            if number.isdigit() and not folder.is_symlink() and (WINDOWS or folder.stat().st_uid == os.getuid()) and not _runs(int(number)):
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def _runs(number: int) -> bool:
    """Whether there is a process with this number."""
    if WINDOWS:                              # there os.kill would end it, or press Ctrl C in it
        import ctypes
        from ctypes import wintypes

        system = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        system.OpenProcess.restype = wintypes.HANDLE
        found = system.OpenProcess(0x00100000, False, number)                            # only to wait for it
        if not found:
            return ctypes.get_last_error() == 5                                          # type: ignore[attr-defined]  # it is somebody else's
        try:
            return system.WaitForSingleObject(wintypes.HANDLE(found), 0) != 0
        finally:
            system.CloseHandle(wintypes.HANDLE(found))
    try:
        os.kill(number, 0)
    except ProcessLookupError:
        return False
    return True


def _end(process: subprocess.Popen) -> None:
    """Ask a process and everything it started to stop, and insist after two seconds."""
    if WINDOWS:                              # there nobody can ask, and an open file cannot be deleted: so end them all, and wait
        try:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            process.terminate()
        try:
            process.wait(2.0)
        except subprocess.TimeoutExpired:
            process.terminate()
        return

    def send(what: int) -> None:
        try:
            os.killpg(process.pid, what)
        except (ProcessLookupError, PermissionError, AttributeError):
            process.terminate()

    send(signal.SIGTERM)

    def insist() -> None:
        try:
            process.wait(2.0)
        except subprocess.TimeoutExpired:
            send(getattr(signal, "SIGKILL", signal.SIGTERM))

    threading.Thread(target=insist, daemon=True).start()
