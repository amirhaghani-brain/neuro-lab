"""How a result was made, for the page that draws it: the recording, every step that came from it, and what came out."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List

from ..core.toolbox import BY_ID, TOOLS
from ..engine.history import Family, again, as_script, key_of, place_of, state_of, words_of
from .forms import own_tools, settings

SIMULATED = {"cell": "neuron", "circuit": "network", "network": "network", "brain": "brain-sim"}


def _within(name: str) -> str:
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or name.startswith("~"):
        raise PermissionError("That is outside the workspace.")
    return path.as_posix()


def _key(family: Family, run: str = "", file: str = "") -> str:
    """The name of a result or a recording in the picture."""
    if run:
        key = f"results/{_within(run)}"
        if key not in family.runs:
            raise LookupError("This result is not here any more.")
        return key
    key = _within(file)
    if key in family.runs:
        return key
    rows = [q for some in family.inputs.values() for q in some]
    return next((key_of(q) for q in rows if key in (str(q["path"]), key_of(q)) or key.partition("/")[0] == key_of(q) and q.get("kind") == "data"), key)


def told(workspace: Path, run: str = "", file: str = "") -> Dict[str, Any]:
    """Everything that hangs together with one result or one recording. Without either: a list of the beginnings."""
    family = Family(workspace)
    if not run and not file:
        return {"starts": _starts(family)}
    key = _key(family, run, file)
    root = family.root(key)
    keys = [k for k in ([root] if root in family.runs else []) + family.below(root)]
    seen: Dict[str, Dict[str, Any]] = {}                                    # a file that many results came from is looked at once
    mine = {t["name"]: t for t in own_tools(workspace)} if any(words_of(str(family.runs[k].info.get("command") or ""))[:1] == ["tool"] for k in keys) else {}
    return {"start": _start(family, root), "chosen": key if key in family.runs else "", "steps": [_step(family, k, seen, mine) for k in keys]}


def _starts(family: Family) -> List[Dict[str, Any]]:
    """Every recording, and every simulation, that something was made from. The latest work first."""
    out: Dict[str, Dict[str, Any]] = {}
    for key, run in family.runs.items():
        root = family.root(key)
        row = out.setdefault(root, {**_start(family, root), "steps": 0, "when": ""})
        row["steps"] += key != root
        row["when"] = max(row["when"], str(run.info.get("when", "")))
        row["latest"] = run.title
    return sorted(out.values(), key=lambda r: r["when"], reverse=True)


def _start(family: Family, root: str) -> Dict[str, Any]:
    """Where a picture begins: at a recording, or at a result that was made from nothing else."""
    if root in family.runs:
        return {"path": root, "kind": "run", "name": family.runs[root].title}
    row = next((q for rows in family.inputs.values() for q in rows if key_of(q) == root), None)
    kind = str(row.get("kind", "file")) if row else "practice" if root.startswith("practice/") else "file"
    out: Dict[str, Any] = {"path": root, "kind": kind, "name": root if kind in ("practice", "data") else PurePosixPath(root).name}
    if kind in ("file", "run"):
        file = place_of({"path": root, "kind": kind}, family.workspace)
        there = file is not None and file.is_file()
        out["here"] = there or "/" not in root and None
        if there and file is not None:
            out.update(bytes=file.stat().st_size, time=file.stat().st_mtime)
    return out


def _step(family: Family, key: str, seen: Dict[str, Dict[str, Any]], mine: Dict[str, Any]) -> Dict[str, Any]:
    run, info = family.runs[key], family.runs[key].info
    command, summary = str(info.get("command") or ""), info.get("summary")
    inputs = []
    for row in family.inputs[key]:
        mark = f"{row.get('kind')} {row['path']} {row.get('sha256')} {row.get('bytes')}"
        if mark not in seen:
            seen[mark] = state_of(row, family.workspace)
        now = seen[mark]
        inputs.append({**{k: row.get(k) for k in ("path", "kind", "sha256", "bytes", "why") if row.get(k)}, "key": key_of(row), "state": now["state"], "now": now.get("sha256", "")})
    tool = _tool(command, info, mine)
    said = settings(command)
    # The recording itself stands in the picture, and is no setting.
    named = {str(q["path"]) for q in family.inputs[key]} | {str(q["path"]).partition("/")[2] for q in family.inputs[key]}
    said = [q for q in said if not (q["argument"] and set(q["value"]) <= named) and not (q["argument"] and q["key"] in ("recording", "file", "result", "run"))]
    seed = info.get("seed")
    usual = next((f.get("value") for f in (tool.get("form") or {}).get("fields", []) if f.get("name") == "seed"), None)
    return {"id": run.folder.name, "key": key, "up": family.above[key], "title": run.title, "when": info.get("when", ""), "kind": info.get("kind", ""), "model": info.get("model", ""),
            "question": tool["question"], "tool": tool["name"], "tool_id": tool["id"], "command": command, "again": again(command) if command else "", "settings": said, "seed": seed if seed is not None else usual,
            "summary": [str(s) for s in (summary if isinstance(summary, list) else [summary] if summary else [])], "key_numbers": ((info.get("numbers") or {}).get("key") or [])[:6],
            "checks": [c for c in info.get("checks") or [] if isinstance(c, dict)], "notes": [str(n) for n in info.get("notes") or []][:4], "made_with": info.get("made_with") or {},
            "inputs": inputs, "kept_inputs": isinstance(info.get("inputs"), list), "exports": [e for e in info.get("exports") or [] if isinstance(e, dict) and e.get("path")],
            "removed": key in family.removed, "holds_data": run.holds_data}


def _tool(command: str, info: Dict[str, Any], mine: Dict[str, Any]) -> Dict[str, Any]:
    """The tool behind a command, with the question it answers. One command can stand for several tools."""
    from .forms import all_tools

    words = words_of(command)
    if words[:1] == ["tool"] and len(words) > 1:
        own = next((t for t in mine.values() if t["id"] == f"own/{words[1]}"), None)
        return own or {"id": "", "name": words[1], "question": words[1], "form": {}}
    if words[:1] == ["flow"] and len(words) > 1:
        name = Path(words[1]).name
        return {"id": "", "name": f"Canvas {name}", "question": f"What comes out of the canvas {name}?", "form": {}}
    known = {t["id"]: t for t in all_tools()}
    if words[:1] == ["sim"]:
        return known["sweep" if "--sweep" in words else SIMULATED.get(str(info.get("kind")), "neuron")]
    best = max((t for t in known.values() if t["form"]["path"] and words[:len(t["form"]["path"])] == t["form"]["path"]), key=lambda t: len(t["form"]["path"]), default=None)
    if best is not None:
        return best
    return {"id": "", "name": " ".join(words[:2]) if command else "", "question": "", "form": {}}


def script(workspace: Path, run: str = "", file: str = "") -> Dict[str, str]:
    """The steps to one result, or everything that was made from a recording, as a text that a lab can keep."""
    family = Family(workspace)
    key = _key(family, run, file)
    if run:
        keys, title = family.way(key), family.runs[key].title
    else:
        keys, title = family.below(key), key
    short = re.sub(r"[^a-z0-9]+", "-", title.lower())[:48].strip("-") or "result"
    return {"file": f"how-{short}.sh", "text": as_script(family, keys, title)}


def keep(workspace: Path, run: str = "", file: str = "") -> Dict[str, str]:
    """The same as a file in exports/. A file that is there and says something else stays."""
    made = script(workspace, run, file)
    folder = Path(workspace) / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    target, k = folder / made["file"], 2
    while target.exists() and target.read_text(encoding="utf-8", errors="replace") != made["text"]:
        target, k = folder / made["file"].replace(".sh", f"-{k}.sh"), k + 1
    target.write_text(made["text"], encoding="utf-8")
    return {"path": target.relative_to(workspace).as_posix()}


__all__ = ["keep", "script", "told"]
