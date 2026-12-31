"""How a result was made: what it came from, with fingerprints, and every step from a recording to an answer.

A kept result names its ``inputs`` in ``run.json``: each file or other result it was made from, with the SHA-256
of its bytes at that moment. So years later you can still see whether the recording is the one that was analysed.
Results from before 0.5.1 have no such list. For them the command says what they came from, and nothing is guessed.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .files.practice import is_practice
from .runs import Run, list_runs

CHUNK = 1 << 20
SLOW = 250_000_000          # bytes. The fingerprint of a larger file can take longer than a second
REMEMBERED = 2000


# -- fingerprints ---------------------------------------------------------------------------------------------------


def _memory() -> Path:
    from ..core.workspace import _settings_file

    return _settings_file().with_name("fingerprints.json")


def _remembered() -> Dict[str, Any]:
    try:
        found = json.loads(_memory().read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def fingerprint(path: Path, progress: Optional[Callable[[float], None]] = None) -> str:
    """The SHA-256 of a file, read in pieces. A file whose size and time did not change is not read again."""
    path = Path(path).resolve()
    stat, key = path.stat(), str(path)
    row = _remembered().get(key)
    if isinstance(row, list) and row[:2] == [stat.st_size, stat.st_mtime_ns]:
        return str(row[2])
    digest, done = hashlib.sha256(), 0
    with path.open("rb") as source:
        while piece := source.read(CHUNK):
            digest.update(piece)
            done += len(piece)
            if progress and stat.st_size > SLOW:
                progress(min(0.999, done / stat.st_size))
    said, after = digest.hexdigest(), path.stat()
    if (after.st_size, after.st_mtime_ns) == (stat.st_size, stat.st_mtime_ns):
        known = _remembered()
        known.pop(key, None)
        known[key] = [stat.st_size, stat.st_mtime_ns, said]
        try:
            _memory().parent.mkdir(parents=True, exist_ok=True)
            fresh = _memory().with_name(f".fingerprints.{os.getpid()}.part")
            fresh.write_text(json.dumps(dict(list(known.items())[-REMEMBERED:])), encoding="utf-8")
            fresh.replace(_memory())
        except OSError:
            pass                                                       # it is only slower the next time
    return said


def name_in(file: Path, workspace: Path) -> str:
    """How a file is called from the folder of the project, or nothing if it is somewhere else. A link in the
    folder that leads to another disk, as many labs have it, counts as inside."""
    for path, home in ((os.path.abspath(file), os.path.abspath(workspace)), (os.path.realpath(file), os.path.realpath(workspace))):
        if Path(path).is_relative_to(home):
            return Path(path).relative_to(home).as_posix()
    return ""


# -- what a result is made from -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    """A file or a result that a command reads. What it was is written down when its answer is kept."""

    kind: str                            # file, data (an open data set), practice, run, or program (a model, a tool, a canvas)
    path: str                            # as in run.json
    file: Optional[Path] = None
    stamp: Tuple[int, int] = (0, 0)      # size and time when it was read

    @classmethod
    def of_file(cls, file: Path, workspace: Path, kind: str = "file", said: str = "") -> "Source":
        file, stat = Path(file).expanduser(), Path(file).expanduser().stat()
        # Outside of the project only its name is kept: a path can hold the name of a person.
        return cls(kind, said or name_in(file, workspace) or file.name, file.resolve(), (stat.st_size, stat.st_mtime_ns))

    @classmethod
    def of_run(cls, run: Run) -> "Source":
        file = run.folder / "recording.npz"
        stat = file.stat()
        return cls("run", f"results/{run.folder.name}", file, (stat.st_size, stat.st_mtime_ns))

    def row(self, progress: Optional[Callable[[float], None]] = None) -> Dict[str, Any]:
        out: Dict[str, Any] = {"path": self.path, "kind": self.kind, "sha256": "", "bytes": 0}
        if self.file is None:
            return out
        try:
            stat = self.file.stat()
            out["bytes"] = self.stamp[0]
            if (stat.st_size, stat.st_mtime_ns) == self.stamp:
                out["sha256"] = fingerprint(self.file, progress)
            else:
                out["why"] = "It changed while it was read."
        except OSError as error:
            out["why"] = f"It could not be read again: {error.strerror or error}."
        return out


def rows_of(sources: Iterable[Source], progress: Optional[Callable[[float], None]] = None) -> List[Dict[str, Any]]:
    """The ``inputs`` of run.json, each thing once."""
    return [s.row(progress) for s in {(s.kind, s.path): s for s in sources}.values()]


# Commands of older results: which of their words name what they read. The recording comes right after the name of the command.
READS = {"open": 1, "fit": 1, "sort": 1, "decode": 1, "repeat": 1, "analyze": 2, "tool": 2}
ALSO = ("--against", "--follow", "--inject", "--wiring", "--file")


def words_of(command: str) -> List[str]:
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    return words[1:] if words[:1] in (["lab"], ["neurolab"]) else words


def said_inputs(command: str, workspace: Path) -> List[Dict[str, Any]]:
    """What a command names as its recording, for results that kept no list of inputs."""
    from .files import opendata

    words = words_of(command)
    at = READS.get(words[0], 0) if words else 0
    named = [words[at]] if at and len(words) > at and not words[at].startswith("-") else []
    named += [words[i + 1] for i, w in enumerate(words[:-1]) if w in ALSO]
    out = []
    for text in named:
        if is_practice(text):
            kind, path = "practice", text.lower()
        elif (Path(workspace) / "results" / text / "run.json").is_file():
            kind, path = "run", f"results/{text}"
        elif (Path(workspace) / "results" / ".removed" / text / "run.json").is_file():
            kind, path = "run", f"results/{text}"
        elif text.strip("/").partition("/")[0].lower() in opendata.DATASETS:
            kind, path = "data", text.strip("/").lower()
        elif Path(text).suffix and not text.isdigit():
            kind, path = "file", text
        else:
            continue                                               # such as "last": nobody can say any more which one it was
        out.append({"path": path, "kind": kind, "sha256": "", "bytes": 0, "said": True})
    return out


def inputs_of(run: Run, workspace: Path) -> List[Dict[str, Any]]:
    """What a result was made from: as it was kept, or else as its command says."""
    kept = run.info.get("inputs")
    if isinstance(kept, list):
        return [dict(row) for row in kept if isinstance(row, dict) and row.get("path")]
    return said_inputs(str(run.info.get("command") or ""), workspace)


def place_of(row: Dict[str, Any], workspace: Path) -> Optional[Path]:
    """Where an input is on this computer. None when nothing can be said about it, and also when its path leads out of
    the project: a result can come from somebody else, and may not make NeuroLab look at other files."""
    from .files import opendata

    kind, path = row.get("kind", "file"), str(row["path"])
    if kind == "practice" or Path(path).is_absolute() or ".." in Path(path).parts or path.startswith("~"):
        return None
    if kind == "run":
        kept, aside = (Path(workspace) / "results" / folder / Path(path).name / "recording.npz" for folder in ("", ".removed"))
        return aside if aside.is_file() and not kept.is_file() else kept
    if kind == "data":
        name, _, part = path.partition("/")
        return opendata.folder() / name / part if name in opendata.DATASETS and Path(part).suffix else None
    return Path(workspace) / path


def state_of(row: Dict[str, Any], workspace: Path) -> Dict[str, Any]:
    """Whether an input is still what it was: same, changed, gone, or unknown when no fingerprint was kept.
    A practice recording is made: NeuroLab makes it from its seed each time it is asked for."""
    if row.get("kind") == "practice":
        return {"state": "made"}
    file = place_of(row, workspace)
    if file is None:
        return {"state": "unknown"}
    if not file.is_file():
        # Only its name is known of a file outside the project, so nobody can say whether it is still there.
        return {"state": "gone" if row.get("kind") != "file" or "/" in str(row["path"]) or row.get("said") else "unknown"}
    size = file.stat().st_size
    if not row.get("sha256"):
        return {"state": "unknown", "bytes": size}
    if size != row.get("bytes"):
        return {"state": "changed", "bytes": size}
    now = fingerprint(file)
    return {"state": "same" if now == row["sha256"] else "changed", "bytes": size, "sha256": now}


# -- the whole family of a recording ------------------------------------------------------------------------------------


def key_of(row: Dict[str, Any]) -> str:
    """One name for the same thing in every result. The parts of an open data set stand together."""
    path = str(row["path"])
    return path.partition("/")[0] if row.get("kind") == "data" and Path(path).suffix else path


class Family:
    """Every result of a project with what it came from. ``above`` leads back to the recording, ``below`` to what came of it.

    A removed result that others were made from is still told, because without it their way back would have a hole."""

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace)
        kept, aside = (list_runs(self.workspace / "results" / folder) for folder in ("", ".removed"))
        found = {f"results/{r.folder.name}": r for r in kept}
        waiting = [f"results/{r.folder.name}" for r in kept]
        removed = {f"results/{r.folder.name}": r for r in aside}
        while waiting:
            for path in [str(row["path"]) for row in inputs_of(found[waiting.pop()], self.workspace)]:
                if path not in found and path in removed:
                    found[path] = removed[path]
                    waiting.append(path)
        self.removed = {k for k, r in found.items() if r.folder.parent.name == ".removed"}
        self.runs: Dict[str, Run] = dict(sorted(found.items(), key=lambda kv: (str(kv[1].info.get("when", "")), kv[0])))
        self.inputs = {key: inputs_of(run, self.workspace) for key, run in self.runs.items()}
        # A step hangs on the first recording or result it was made from. The others are told with it.
        self.above = {key: next((key_of(q) for q in rows if q.get("kind") != "program"), "") for key, rows in self.inputs.items()}

    def root(self, key: str) -> str:
        seen = set()
        while key in self.above and self.above[key] and key not in seen:
            seen.add(key)
            key = self.above[key]
        return key

    def way(self, key: str) -> List[str]:
        """From the first step to this one."""
        out: List[str] = []
        while key in self.runs and key not in out:
            out.append(key)
            key = self.above[key]
        return out[::-1]

    def below(self, key: str) -> List[str]:
        """Everything that was made from it, in the order in which it was made."""
        wanted, more = {key}, True
        while more:
            fresh = {k for k, up in self.above.items() if up in wanted and k not in wanted}
            more = bool(fresh)
            wanted |= fresh
        return [k for k in self.runs if k in wanted and k != key]


# -- the steps as a text to keep --------------------------------------------------------------------------------------------


def _comment(text: str) -> List[str]:
    return [f"# {line}".rstrip() for line in str(text).splitlines() if line.strip()]


def _one(text: Any) -> str:
    """One line, whatever it was: a name with a line break in it may not become a line of the script."""
    return " ".join(str(text).split())


def _said(command: str, names: Dict[str, str]) -> str:
    """A kept command as a line of a script. A result can come from somebody else, so only NeuroLab itself is ever called, and
    every word is quoted: nothing in it can become another command. NAMES are earlier results, and what stands for them."""
    try:
        words = shlex.split(command)
    except ValueError:
        return ""
    if words[:1] not in (["lab"], ["neurolab"]):
        return ""
    return " ".join(names.get(w.removeprefix("results/"), shlex.quote(w)) for w in words)


def again(command: str) -> str:
    """The command that makes a result again and keeps it. Opening and repeating keep nothing by themselves."""
    return command + (" --save" if words_of(command)[:1] in (["open"], ["repeat"]) and "--save" not in command else "")


def as_script(family: Family, keys: Sequence[str], title: str = "") -> str:
    """The steps as a shell script that makes them again, with every version, fingerprint and answer beside them."""
    from .. import __version__

    keys = [k for k in family.runs if k in set(keys)]
    if not keys:
        raise ValueError("Nothing was made from it yet, so there are no steps to write down.")
    out = ["#!/bin/sh", *_comment(f"How this was made: {title or family.runs[keys[-1]].title}"),
           *_comment(f"Written by NeuroLab {__version__}. Run it in the folder of the project, with: sh and the name of this file"), "set -e", ""]
    first: Dict[str, Dict[str, Any]] = {}
    for key in keys:
        for row in family.inputs[key]:
            if row.get("kind") != "run":
                first.setdefault(str(row["path"]), row)
                if row.get("sha256") and not first[str(row["path"])].get("sha256"):
                    first[str(row["path"])] = row
    if first:
        out.append("# What it starts from")
        for path, row in first.items():
            if row.get("kind") == "practice":
                out.append(f"#   {_one(path)}: a practice recording. NeuroLab makes it from its seed")
            elif row.get("sha256"):
                out.append(_one(f"#   {path}: {int(row['bytes']):,} bytes, SHA-256 {row['sha256']}" + (f". Get it with: lab data get {path.partition('/')[0]}" if row.get("kind") == "data" else "")).replace("# ", "#   ", 1))
            else:
                out.append(f"#   {_one(path)}: {_one(row.get('why') or 'its fingerprint was not kept (made before 0.5.1)')}")
        out.append("")
        sure = [(p, r) for p, r in first.items() if r.get("sha256") and r.get("kind") in ("file", "program")]
        if sure:
            out += ["# Stop here if a file is not the one that was used.", "check() { if command -v sha256sum >/dev/null; then sha256sum -c -; else shasum -a 256 -c -; fi; }",
                    *[f"echo {shlex.quote(r['sha256'] + '  ' + p)} | check" for p, r in sure], ""]
    linked = {family.above[k] for k in keys} & set(keys)
    if linked:
        out += ["# The folder of the newest result, for a step that goes on from it", "newest() { ls -1t results | grep '^[0-9]' | head -n 1; }", ""]
    for number, key in enumerate(keys, 1):
        run, info = family.runs[key], family.runs[key].info
        made = info.get("made_with") or {}
        out += [f"# Step {number}: {_one(run.title)}", *_comment(f"  {str(info.get('when', ''))[:19].replace('T', ' ')}, " + ", ".join(f"{k} {v}" for k, v in made.items()))]
        summary = info.get("summary")
        for line in (summary if isinstance(summary, list) else [summary] if summary else [])[:3]:
            out += _comment(f"  It said: {line}")
        for check in [c for c in info.get("checks") or [] if isinstance(c, dict)][:8]:
            out += _comment(f"  Check, {check.get('result', '')}: {check.get('name', '')}. {check.get('detail', '')}")
        command = _said(str(info.get("command") or ""), {other.partition("/")[2]: f'"$step_{k}"' for k, other in enumerate(keys[:number - 1], 1)})
        if not command:
            out += ["#   It was made by a script or in the window, and no command was kept for it.", ""]
            continue
        out.append(again(command))
        if key in linked:
            out.append(f"step_{number}=$(newest)")
        for row in info.get("exports") or []:
            if isinstance(row, dict) and row.get("command"):
                out += [_one(f"# {str(row.get('when', ''))[:19].replace('T', ' ')}: {row.get('path')}" + (f", SHA-256 {row['sha256']}" if row.get("sha256") else "")),
                        _said(str(row["command"]), {key.partition("/")[2]: "last"}) or "#   No command was kept for it."]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


__all__ = ["Family", "Source", "again", "as_script", "fingerprint", "inputs_of", "key_of", "place_of", "rows_of", "said_inputs", "state_of"]
