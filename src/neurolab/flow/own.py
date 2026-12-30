"""Blocks written in Python: in a script block on the canvas, or kept as a file in the ``blocks`` folder of a workspace.

    def block(x, spikes=None):
        '''What it does, in one line.'''
        return x * 2

Each argument is an input. One that has a default may stay unconnected. ``return a, b`` gives two outputs called a and b.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import traceback
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

import numpy as np

from ..core.packs import homes, name_of, trusted
from .values import Answers, Examples, FlowError, Signal, Spikes, Table, Value

ANY = ("signal", "spikes", "table", "examples", "answers")


def _function(text: str) -> ast.FunctionDef:
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        raise FlowError(f"Python cannot read this: {error.msg}.", error.lineno or 0) from None
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "block"]
    if not found:
        raise FlowError("Write a function called block: def block(x): return x", 1)
    return found[-1]


def ports_of(text: str) -> Tuple[List[Any], List[Any]]:
    from .blocks import Port

    f = _function(text)
    if f.args.vararg or f.args.kwarg:
        raise FlowError("Give every input a name of its own, instead of * or **.", f.lineno)
    names = [a.arg for a in [*f.args.posonlyargs, *f.args.args]]
    free = len(names) - len(f.args.defaults)
    ins = [Port(n, n, ANY, need=i < free) for i, n in enumerate(names)]
    return ins, [Port(n, n, ANY) for n in _gives(f)]


def _gives(f: ast.FunctionDef) -> List[str]:
    """The names of what is returned: ``return a, b`` or ``return {"a": …}``."""
    inner = {id(m) for n in ast.walk(f) if n is not f and isinstance(n, (ast.FunctionDef, ast.Lambda, ast.AsyncFunctionDef)) for m in ast.walk(n)}
    ends = [n.value for n in ast.walk(f) if isinstance(n, ast.Return) and n.value is not None and id(n) not in inner]
    if not ends:
        return []
    end = ends[-1]
    if isinstance(end, ast.Tuple):
        names = [e.id if isinstance(e, ast.Name) else f"out {i + 1}" for i, e in enumerate(end.elts)]
        return names if len(set(names)) == len(names) else [f"out {i + 1}" for i in range(len(names))]
    if isinstance(end, ast.Dict) and end.keys and all(isinstance(k, ast.Constant) for k in end.keys):
        return [str(k.value) for k in end.keys]                 # type: ignore[union-attr]
    return [end.id if isinstance(end, ast.Name) else "out"]


def _as_value(thing: Any, like: Optional[Signal], name: str) -> Value:
    """What a script gives back, as something that can travel on."""
    if isinstance(thing, (Signal, Spikes, Table, Examples, Answers)):
        return thing
    if isinstance(thing, dict):
        return Table(thing)
    if isinstance(thing, (list, tuple)) and thing and all(np.ndim(q) == 1 for q in thing) and len({len(q) for q in thing}) > 1:
        return Spikes(list(thing), like.duration if like else max((float(np.max(q)) for q in thing if len(q)), default=1.0))
    x = np.asarray(thing)
    if x.dtype.kind not in "fiub":
        raise FlowError(f"'{name}' came back as {type(thing).__name__}. Give a signal, an array, a list of spike times or a dictionary of columns.")
    if x.ndim == 0:
        return Table({name: np.array([float(x)])})
    if x.ndim > 2:
        raise FlowError(f"'{name}' has {x.ndim} dimensions. A signal has channels and time.")
    if like is None:
        raise FlowError(f"I do not know the time between two samples of '{name}'. Return Signal(values, dt) with dt in ms.")
    if x.shape[-1] != like.values.shape[1]:
        raise FlowError(f"'{name}' has {x.shape[-1]:,} samples and the input has {like.values.shape[1]:,}. Return Signal(values, dt) to say how far apart they are.")
    return Signal(x, like.dt, like.unit, like.names if x.ndim == 2 and len(x) == len(like.names) else [])


def run_script(text: str, got: Mapping[str, List[Any]], world: Any, name: str = "block") -> Any:
    from ..engine import stage
    from .blocks import Outcome, draw

    ins, outs = ports_of(text)
    if not world.scripts:
        raise NotYet("This block is Python from a file. Read it first, then press Run.")
    missing = [p.key for p in ins if p.need and not got.get(p.key)]
    if missing:
        raise FlowError(f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not connected.")
    given = {p.key: got[p.key][0].value for p in ins if got.get(p.key)}
    said, charts = io.StringIO(), []
    keep = stage.add_panel
    space: Dict[str, Any] = {"__name__": name, "np": np, "Signal": Signal, "Spikes": Spikes, "Table": Table, "Examples": Examples, "Answers": Answers}
    try:
        stage.add_panel = lambda panel: charts.append(dict(panel)) or dict(panel)          # type: ignore[assignment, func-returns-value]
        with contextlib.redirect_stdout(said), np.errstate(all="ignore"):
            exec(compile(text, f"<{name}>", "exec"), space)  # noqa: S102 - it is the person's own script, in a process of its own
            back = space["block"](**given)
    except FlowError:
        raise
    except Exception as error:  # noqa: BLE001 - whatever a script raises, its author wants to see it
        line = next((f.lineno for f in reversed(traceback.extract_tb(error.__traceback__)) if f.filename == f"<{name}>"), 0) or 0
        raise FlowError(f"{type(error).__name__}: {error}", line) from None
    finally:
        stage.add_panel = keep                                    # type: ignore[assignment]
    like = next((v for v in given.values() if isinstance(v, Signal)), None)
    names = [p.key for p in outs]
    parts = dict(back) if isinstance(back, dict) and set(map(str, back)) == set(names) else dict(zip(names, back)) if len(names) > 1 and isinstance(back, tuple) else {names[0]: back} if names and back is not None else {}
    made = {k: _as_value(v, like, k) for k, v in parts.items()}
    first = next(iter(made.values()), None)
    note = (ast.get_docstring(_function(text)) or "").split("\n")[0]
    said_text = said.getvalue()[-20_000:]
    last = said_text.strip().split("\n")[-1][:120] if said_text.strip() else ""
    return Outcome(made, last or (first.said() if first is not None else note), [*charts, *[draw(v, k) for k, v in made.items()]], text=said_text)


class NotYet(FlowError):
    """It could run, but the person has not agreed yet."""


def own_blocks(workspace: Optional[Path]) -> Dict[str, Any]:
    """Every ``blocks/*.py`` of the workspace as a kind of block."""
    from .blocks import Kind

    out: Dict[str, Any] = {}
    folder = workspace or Path(".")
    for file in [f for home in homes(folder, "blocks") for f in sorted(home.glob("*.py"))[:200]]:
        key = f"own/{name_of(file, folder, 'blocks')}"
        try:
            text = file.read_text(encoding="utf-8")
            about = (ast.get_docstring(_function(text)) or "Your own block").split("\n")[0]
            ports_of(text)
        except (OSError, UnicodeDecodeError, FlowError) as error:
            text, about = "", f"It cannot be read: {error}"
        out[key] = Kind(key, file.stem.replace("_", " ").replace("-", " "), "Yours", about, (), lambda s, t=text: ports_of(t), lambda s, got, world, t=text, n=file.stem: run_script(t, got, world, n), f"From {file.relative_to(folder).as_posix() if file.is_relative_to(folder) else file.name}",
                        lambda s, w, t=text: t)
    return out


def _insides(flow: Any) -> Iterator[Mapping[str, Any]]:
    """Every block of a canvas, also those that are folded into others."""
    for b in (flow.get("blocks") if isinstance(flow, Mapping) else None) or []:
        if isinstance(b, Mapping):
            yield b
            yield from _insides((b.get("set") or {}).get("inside") if isinstance(b.get("set"), Mapping) else None)


def python_in(flow: Any, waits: Mapping[str, List[str]] = {}) -> List[str]:  # noqa: B006 - it is only read
    """The Python inside a canvas, piece by piece, with that of its own blocks that wait."""
    found: List[str] = []
    for b in _insides(flow):
        found += [str((b.get("set") or {}).get("text") or "")] if b.get("kind") == "script" else waits.get(str(b.get("kind")), [])
    return found


def asking(workspace: Optional[Path]) -> Dict[str, List[str]]:
    """The Python of the project's own blocks that nobody allowed on this computer yet, by the key of the block."""
    folder, out, folded = workspace or Path("."), {}, {}
    for home in homes(folder, "blocks"):
        for file in [f for f in sorted(home.iterdir()) if f.suffix in (".py", ".flow")][:400]:
            key = f"own/{name_of(file, folder, 'blocks')}"
            try:
                text = file.read_text(encoding="utf-8")
                if file.suffix == ".flow":
                    folded[key] = json.loads(text)["inside"]
                found = [text] if file.suffix == ".py" else python_in(folded[key])
            except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError):
                continue
            if found and not trusted(file):
                out[key] = found
    for _ in range(8):                                   # a folded block may hold others of your blocks
        more = {k: list(dict.fromkeys([*out.get(k, []), *python_in({"blocks": [b for b in _insides(inside) if b.get("kind") != "script"]}, out)])) for k, inside in folded.items()}
        more = {k: v for k, v in more.items() if v and v != out.get(k)}
        if not more:
            break
        out.update(more)
    return out


def own_flows(workspace: Optional[Path]) -> Dict[str, Dict[str, Any]]:
    """Every ``blocks/*.flow`` of the workspace: blocks that were folded into one and kept."""
    out: Dict[str, Dict[str, Any]] = {}
    folder = workspace or Path(".")
    for file in [f for home in homes(folder, "blocks") for f in sorted(home.glob("*.flow"))[:200]]:
        try:
            got = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        if isinstance(got, dict) and isinstance(got.get("inside"), dict):
            out[f"own/{name_of(file, folder, 'blocks')}"] = {**got, "name": str(got.get("name") or file.stem)}
    return out
