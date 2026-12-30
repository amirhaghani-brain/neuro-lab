"""The canvas: a process for every open flow, which keeps what its blocks gave and does only the changed ones again.

The Studio talks to it in lines of JSON. ``python -m neurolab.studio.flows FOLDER`` is that process.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from time import time
from typing import Any, Dict, List, Mapping, Optional

from ..core.package import only_neurolab
from .jobs import _end

MOST_OPEN = 8                       # processes at once
QUIET = 1800.0                      # seconds after which an unused one is closed
MOST_NEWS = 4000


class Canvas:
    """One open flow, and the process that works on it."""

    def __init__(self, workspace: Path, scratch: Path):
        self.workspace, self.folder = workspace, scratch / f"flow-{secrets.token_hex(6)}"
        self.folder.mkdir(parents=True)
        self.news: List[Dict[str, Any]] = []
        self.cut = 0                                       # how many old ones were dropped
        self.turn = self.ended = 0
        self.answers: Dict[int, Any] = {}
        self.count = 0
        self.used = time()
        self.change = threading.Condition()
        self.process: Optional[subprocess.Popen] = None

    def _start(self) -> None:
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([only_neurolab(self.folder), *filter(None, [os.environ.get("PYTHONPATH")])]), "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg",
               "NEUROLAB_WORKSPACE": str(self.workspace), "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        self.process = subprocess.Popen([sys.executable, "-u", "-m", "neurolab.studio.flows", str(self.folder)], cwd=self.folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", start_new_session=True)
        threading.Thread(target=self._listen, args=(self.process,), daemon=True).start()

    def _listen(self, process: subprocess.Popen) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            try:
                said = json.loads(line)
            except ValueError:
                continue
            with self.change:
                if "answer" in said:
                    self.answers[said["answer"]] = said
                elif said.get("end"):
                    self.ended = max(self.ended, said["turn"])
                    self.news.append(said)
                else:
                    self.news.append(said)
                if len(self.news) > MOST_NEWS:
                    self.cut += MOST_NEWS // 2
                    del self.news[: MOST_NEWS // 2]
                self.change.notify_all()
        process.wait()
        with self.change:
            if self.process is process and self.ended < self.turn:          # it did not end by itself
                self.news.append({"turn": self.turn, "end": True, "broke": True})
                self.ended = self.turn
            self.change.notify_all()

    @property
    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def _say(self, thing: Mapping[str, Any]) -> None:
        if not self.alive:
            self._start()
        assert self.process is not None and self.process.stdin is not None
        self.used = time()
        try:
            self.process.stdin.write(json.dumps(thing) + "\n")
            self.process.stdin.flush()
        except (BrokenPipeError, OSError):
            raise ValueError("This canvas has stopped. Press Run to start it again.") from None

    def run(self, flow: Any, scripts: bool) -> Dict[str, int]:
        """Ask for a run. Its news begin at ``at``."""
        with self.change:
            self.turn += 1
            told = {"turn": self.turn, "at": self.cut + len(self.news)}
        self._say({"do": "run", "turn": told["turn"], "flow": flow, "scripts": scripts})
        return told

    def ask(self, wait: float = 60.0, **what: Any) -> Dict[str, Any]:
        """Something about a result that is there already."""
        if not self.alive:
            raise ValueError("Press Run first.")
        with self.change:
            self.count += 1
            mine = self.count
        self._say({**what, "ask": mine})
        until = time() + wait
        with self.change:
            while mine not in self.answers:
                if time() > until or not self.alive:
                    raise ValueError("That took too long. Try again when the canvas has finished.")
                self.change.wait(0.5)
            said = self.answers.pop(mine)
        if said.get("error"):
            raise ValueError(said["error"])
        return said["value"]

    def since(self, at: int, wait: float = 0.8) -> Dict[str, Any]:
        self.used = time()
        with self.change:
            if at >= self.cut + len(self.news) and self.ended < self.turn:
                self.change.wait(wait)
            got = self.news[max(0, at - self.cut):]
            return {"news": got, "next": self.cut + len(self.news), "busy": self.ended < self.turn}

    def stop(self) -> None:
        if self.alive:
            assert self.process is not None
            _end(self.process)

    def close(self) -> None:
        self.stop()
        shutil.rmtree(self.folder, ignore_errors=True)


class Canvases:
    def __init__(self, workspace: Path, scratch: Path):
        self.workspace, self.scratch = workspace, scratch
        self.all: Dict[str, Canvas] = {}
        self.lock = threading.RLock()

    def get(self, name: str, make: bool = False) -> Canvas:
        if not re.fullmatch(r"[\w-]{4,60}", name):
            raise ValueError("Which canvas?")
        with self.lock:
            now = time()
            for key, c in list(self.all.items()):
                if key != name and now - c.used > QUIET:
                    self.all.pop(key).close()
            if name not in self.all:
                if not make:
                    raise ValueError("Press Run first.")
                while len(self.all) >= MOST_OPEN:
                    self.all.pop(min(self.all, key=lambda k: self.all[k].used)).close()
                self.all[name] = Canvas(self.workspace, self.scratch)
            return self.all[name]

    def close(self, name: str = "") -> None:
        with self.lock:
            for key in [name] if name else list(self.all):
                c = self.all.pop(key, None)
                if c:
                    c.close()


# -- the process ------------------------------------------------------------------------------------------------------------

def _plain(value: Any) -> Any:
    """Numbers that JSON does not have become null."""
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "tolist"):
        return _plain(value.tolist())
    return value


def main(folder: Path) -> None:
    import queue

    from ..flow.run import Runner, Stopped

    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                                             # what a script writes past Python does not disturb the conversation
    said = threading.Lock()

    def say(thing: Dict[str, Any]) -> None:
        with said:
            out.write(json.dumps(_plain(thing), ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
            out.flush()

    workspace = Path(os.environ.get("NEUROLAB_WORKSPACE") or ".")
    os.chdir(workspace)                                       # only now: a file there named json.py must not be taken for Python's own
    runner = Runner(workspace)
    todo: "queue.Queue[Any]" = queue.Queue()
    newest = [0]

    def hear() -> None:
        for line in sys.stdin:
            asked = json.loads(line)
            if asked["do"] == "run":
                newest[0] = asked["turn"]
                todo.put(asked)
                continue
            try:
                say({"answer": asked["ask"], "value": _answer(runner, asked, folder)})
            except Exception as error:  # noqa: BLE001 - the page shows it
                say({"answer": asked["ask"], "error": str(error) or type(error).__name__})
        os._exit(0)                                            # the Studio is gone

    threading.Thread(target=hear, daemon=True).start()
    while True:
        asked = todo.get()
        turn = asked["turn"]
        if turn < newest[0]:
            say({"turn": turn, "end": True, "newer": True})
            continue
        end: Dict[str, Any] = {"turn": turn, "end": True}
        try:
            runner.run(asked["flow"], lambda news: say({"turn": turn, **news}), scripts=bool(asked.get("scripts")), stop=lambda: newest[0] > turn)
        except Stopped:
            end["newer"] = True
        except Exception as error:  # noqa: BLE001 - a flow that cannot run at all says why
            end["error"] = str(error) or type(error).__name__
        say(end)


def _answer(runner: Any, asked: Mapping[str, Any], folder: Path) -> Any:
    out = runner.kept.get(runner.made.get(str(asked.get("block"))) or "")
    if out is None:
        raise ValueError("This block has no result yet.")
    what = asked["do"]
    if what == "panels":
        return {"panels": out.panels, "text": out.text, "notes": out.notes}
    if what == "scene":
        from ..engine import stage

        if out.scene is None:
            raise ValueError("There is nothing to see in 3D here.")
        name = runner.made[str(asked["block"])]
        if not (folder / f"{name}.json").is_file():
            head, frames, tail = stage.scene(out.scene)
            (folder / f"{name}.bin").write_bytes(frames)
            (folder / f"{name}.end").write_text(stage._text(tail), encoding="utf-8")
            (folder / f"{name}.json").write_text(stage._text(head), encoding="utf-8")
        return {"name": name}
    if what == "table":
        return {"text": as_csv(out.outs[str(asked["out"])])}
    raise ValueError("What?")


def as_csv(value: Any) -> str:
    """Whatever travels on a wire, as rows that any program can read."""
    import csv
    import io

    text = io.StringIO()
    w = csv.writer(text)
    if value.kind == "signal":
        w.writerow(["time (ms)", *[f"{n or 'value'}{f' ({value.unit})' if value.unit else ''}" for n in value.names]])
        w.writerows([f"{t:.10g}", *[f"{v:.8g}" for v in row]] for t, row in zip(value.times.tolist(), value.values.T.tolist()))
    elif value.kind == "spikes":
        w.writerow(["neuron", "time (ms)"])
        w.writerows([name, f"{t:.10g}"] for name, train in zip(value.names, value.trains) for t in train.tolist())
    elif value.kind == "table":
        w.writerow(value.columns)
        w.writerows(zip(*[c.tolist() for c in value.columns.values()]))
    elif value.kind == "examples":
        w.writerow([*(value.columns or [f"x{i + 1}" for i in range(value.x.shape[1])]), "answer", "set aside"])
        for row, y, away in zip(value.x.tolist(), value.y.tolist(), value.aside.tolist()):
            w.writerow([*[f"{v:.6g}" for v in row], value.names[int(y)] if value.names else y, int(away)])
    else:
        about = value.about
        w.writerow(["true", "set aside", *value.names])
        for row, y, away in zip(value.values.tolist(), about.y.tolist(), about.aside.tolist()):
            w.writerow([about.names[int(y)] if about.names else y, int(away), *[f"{v:.6g}" for v in row]])
    return text.getvalue()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
