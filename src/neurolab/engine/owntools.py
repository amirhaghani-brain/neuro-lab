"""Tools and readers of your own: Python files with one function that NeuroLab finds and uses.

    def tool(recording="practice/arm", shortest: float = 2.0):
        '''How irregular is each neuron?'''
        return "The middle neuron is as irregular as chance."

The arguments of the function become the settings of the tool. NeuroLab reads them without running the file, so a
list of tools never runs anybody's code. What the function gives back, prints or draws becomes a result with a report.
"""

from __future__ import annotations

import ast
import contextlib
import io
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

from .analysis import panels
from .recording import Recording, plain

LARGEST = 1_000_000
TAKEN = ("report", "save", "no_save", "json", "help", "workspace", "tool", "ctx")
KINDS = {"float": "number", "int": "whole", "str": "text", "bool": "yes", "Recording": "recording", "recording": "recording"}


class ToolError(ValueError):
    """What is wrong with a file, or with what it gave back."""


@dataclass(frozen=True)
class Input:
    """One argument of the function."""

    name: str
    kind: str                                   # recording, number, whole, text, yes or choice
    default: Any = None
    need: bool = False
    help: str = ""
    choices: Tuple[str, ...] = ()


@dataclass
class OwnTool:
    """A file with a function called ``tool``, read but not run."""

    name: str                                   # as in lab tool NAME
    file: Path
    question: str = ""
    about: str = ""
    source: str = ""
    inputs: List[Input] = field(default_factory=list)
    trouble: str = ""

    @property
    def title(self) -> str:
        return self.name.rsplit("/", 1)[-1].replace("-", " ").replace("_", " ").capitalize()


def _text(file: Path) -> str:
    if file.stat().st_size > LARGEST:
        raise ToolError(f"{file.name} is too long")
    return file.read_text(encoding="utf-8-sig")


def _function(text: str, name: str, file: str) -> Tuple[ast.Module, ast.FunctionDef]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ToolError(f"Python cannot read {file}: {getattr(error, 'msg', error)}, line {getattr(error, 'lineno', 1)}") from None
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    if not found:
        raise ToolError(f"{file} has no function called {name}")
    return tree, found[-1]


def is_tool(file: Path) -> bool:
    try:
        text = _text(file)
        return "def tool(" in text and bool(_function(text, "tool", file.name))
    except (OSError, ValueError):
        return False


def read_tool(file: Path, name: str = "") -> OwnTool:
    """What a tool asks for and what it says about itself. Its code is not run."""
    out = OwnTool(name or file.stem, file)
    try:
        _, f = _function(_text(file), "tool", file.name)
        about, helps, out.source = _described(ast.get_docstring(f) or "")
        lines = about.split("\n", 1)
        out.question, out.about = lines[0].strip() or out.title, " ".join(lines[1].split()) if len(lines) > 1 else ""
        if f.args.vararg or f.args.kwarg or f.args.posonlyargs:
            raise ToolError("give every input a name of its own, instead of *, ** or /")
        named = [*f.args.args, *f.args.kwonlyargs]
        given: List[Optional[ast.expr]] = [*[None] * (len(f.args.args) - len(f.args.defaults)), *f.args.defaults, *f.args.kw_defaults]
        out.inputs = [_input(a, d, helps.get(a.arg, "")) for a, d in zip(named, given)]
    except (OSError, ValueError) as error:
        out.trouble = str(error)
        out.question = out.question or out.title
    return out


def _described(text: str) -> Tuple[str, Dict[str, str], str]:
    """The words of a docstring, the lines that explain an input, and where the method comes from."""
    words, helps, source = [], {}, ""
    for line in text.splitlines():
        found = re.fullmatch(r"\s*(\w+): (.+)", line)
        if found and found.group(1).lower() == "source":
            source = found.group(2).strip()
        elif found:
            helps[found.group(1)] = found.group(2).strip()
        else:
            words.append(line)
    return "\n".join(words).strip(), helps, source


def _input(a: ast.arg, given: Optional[ast.expr], said: str) -> Input:
    if a.arg in TAKEN or a.arg.startswith("_"):
        raise ToolError(f"an input cannot be called '{a.arg}'")
    try:
        default = ast.literal_eval(given) if given is not None else None
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise ToolError(f"the value of '{a.arg}' has to be a plain number, word, True or False") from None
    if default is not None and not isinstance(default, (str, int, float, bool)):
        raise ToolError(f"the value of '{a.arg}' has to be a plain number, word, True or False")
    note, choices = a.annotation, ()
    if isinstance(note, ast.Subscript) and (getattr(note.value, "id", "") or getattr(note.value, "attr", "")) == "Literal":
        try:
            listed = ast.literal_eval(note.slice)
        except (ValueError, TypeError):
            listed = ()
        choices = tuple(str(c) for c in (listed if isinstance(listed, tuple) else (listed,)))
        kind = "choice"
    else:
        word = str(getattr(note, "id", "") or getattr(note, "attr", "") or getattr(note, "value", "") if note is not None else "")
        kind = KINDS.get(word) or ("recording" if a.arg.startswith("recording") else "yes" if isinstance(default, bool) else "whole" if isinstance(default, int) and note is None else "number" if isinstance(default, (int, float)) else "text")
    if kind == "whole" and isinstance(default, float):
        kind = "number"
    return Input(a.arg, kind, default, given is None or (default is None and kind == "recording"), said, choices)


def own_tools(workspace: Optional[Path]) -> List[OwnTool]:
    """Every tool of a project and of its packs."""
    from ..core.packs import homes, name_of

    files = [f for home in homes(workspace, "tools") for f in sorted(home.rglob("*.py"))[:400]]
    return [read_tool(f, name_of(f, workspace, "tools")) for f in files if is_tool(f)]


def find_tool(name: str, workspace: Optional[Path]) -> OwnTool:
    from .language.formula import closest

    path = Path(name).expanduser()
    if path.suffix == ".py" and path.is_file():
        return read_tool(path)
    all_ = own_tools(workspace)
    wanted = name[:-3] if name.endswith(".py") else name
    found = [t for t in all_ if t.name == wanted] or [t for t in all_ if t.name.rsplit("/", 1)[-1] == wanted]
    if len(found) != 1:
        raise LookupError(f"There is no tool of yours called '{name}'.{closest(name, [t.name for t in all_])} `lab tool` lists them, and `lab new tool NAME` starts one.")
    return found[0]


# -- running ------------------------------------------------------------------------------------------------------


def _loaded(file: Path) -> Dict[str, Any]:
    space: Dict[str, Any] = {"__name__": file.stem, "__file__": str(file)}
    if str(file.parent) not in sys.path:
        sys.path.append(str(file.parent))                # so that a tool can use a helper that lies beside it
    exec(compile(_text(file), str(file), "exec"), space)  # noqa: S102 - it is the person's own file, in a process of its own
    return space


def _where(error: BaseException, file: Path) -> str:
    line = next((f.lineno for f in reversed(traceback.extract_tb(error.__traceback__)) if f.filename == str(file)), None)
    return f" (line {line} of {file.name})" if line else ""


def run_tool(tool: OwnTool, values: Mapping[str, Any], *, command: str = "") -> Recording:
    """Call the function, and make a result out of whatever it gives back, prints and draws."""
    from . import stage

    if tool.trouble:
        raise ToolError(f"{tool.name}: {tool.trouble}")
    said, charts, keep = io.StringIO(), [], stage.add_panel
    try:
        stage.add_panel = lambda panel: charts.append(dict(panel)) or dict(panel)          # type: ignore[assignment, func-returns-value]
        with contextlib.redirect_stdout(said):
            back = _loaded(tool.file)["tool"](**values)
    except Exception as error:  # noqa: BLE001 - whatever a tool raises, its author wants to see it
        raise ToolError(f"{type(error).__name__}: {error}{_where(error, tool.file)}") from error
    finally:
        stage.add_panel = keep                                    # type: ignore[assignment]
    sentences, key, tables, whole = _sorted_out(back)
    if whole is not None:
        whole.name = whole.name or tool.title
        whole.meta["command"] = command
        return whole
    printed = said.getvalue()[-20_000:].strip()
    if not sentences and printed:
        sentences, printed = [printed.splitlines()[0][:300]], "\n".join(printed.splitlines()[1:]).strip()
    if printed:
        tables.append(panels.table("What it printed", ["Line"], [[line] for line in printed.splitlines()[:400]]))
    if not (sentences or key or charts or tables):
        raise ToolError(f"{tool.name} gave nothing back. Return a sentence, a dictionary of numbers or a recording, or draw with nl.plot")
    data = {k: (v.name if isinstance(v, Recording) else v) for k, v in values.items()}
    return panels.analysis(tool.title, sentences, [*charts, *tables], key=key, tool=f"own/{tool.name}", command=command, reference=tool.source, data={"inputs": plain(data)},
                           notes=[tool.about] if tool.about else [])


def _sorted_out(back: Any) -> Tuple[List[str], List[List[Any]], List[Any], Optional[Recording]]:
    """Sentences, key numbers, tables and a recording, from what a function returned."""
    sentences: List[str] = []
    key: List[List[Any]] = []
    tables: List[Any] = []
    whole = None
    for thing in back if isinstance(back, tuple) else (back,):
        if thing is None:
            continue
        if isinstance(thing, Recording):
            whole = thing
        elif isinstance(thing, str):
            sentences += [s for s in thing.strip().splitlines() if s.strip()]
        elif isinstance(thing, Mapping) and thing and all(isinstance(v, (list, tuple, np.ndarray)) and np.ndim(v) == 1 and not _with_unit(v) for v in thing.values()):
            columns = [np.asarray(v) for v in thing.values()]
            if len({c.size for c in columns}) != 1:
                raise ToolError("the columns of a table need the same length")
            tables.append(panels.table("Every number", [str(k) for k in thing], [[plain(c[i]) for c in columns] for i in range(columns[0].size)]))
        elif isinstance(thing, Mapping):
            for name, value in thing.items():
                number, unit = value if _with_unit(value) else (value, "")
                if np.ndim(number) or not isinstance(plain(number), (int, float, str, bool, type(None))):
                    raise ToolError(f"'{name}' should be a number, a word, or (number, unit)")
                key.append([str(name), plain(number), unit])
        elif np.ndim(thing) == 0 and isinstance(plain(thing), (int, float, bool)):
            key.append(["Answer", plain(thing), ""])
        else:
            raise ToolError(f"it gave back a {type(thing).__name__}. Return a sentence, a dictionary of numbers or columns, a recording, or several of these")
    return sentences, key, tables, whole


def _with_unit(value: Any) -> bool:
    return isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str) and np.ndim(value[0]) == 0 and not isinstance(value[0], str)


# -- readers ------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Reader:
    """A file with ``endings`` and a function called ``read``."""

    file: Path
    endings: Tuple[str, ...]
    about: str = ""


def own_readers(workspace: Optional[Path]) -> List[Reader]:
    """Every reader of a project and of its packs, without running them."""
    from ..core.packs import homes

    out = []
    for file in [f for home in homes(workspace, "readers") for f in sorted(home.glob("*.py"))[:200]]:
        try:
            reader = reader_of(file)
        except (OSError, ValueError):
            continue
        if reader.endings:
            out.append(reader)
    return out


def reader_of(file: Path) -> Reader:
    """What a reader says about itself. Its code is not run."""
    tree, f = _function(_text(file), "read", file.name)
    named = next((n.value for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "endings" for t in n.targets)), None)
    try:
        listed = ast.literal_eval(named) if named is not None else ()
        endings = tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in ((listed,) if isinstance(listed, str) else listed) if isinstance(e, str) and e.strip("."))
    except (ValueError, TypeError, SyntaxError):
        raise ToolError(f'{file.name}: write the endings as a list of words, such as endings = [".amp"]') from None
    return Reader(file, endings, (ast.get_docstring(f) or ast.get_docstring(tree) or "").split("\n")[0])


def read_with(reader: Reader, path: Path) -> Any:
    """What a reader of your own finds in a file: a recording, or arrays by name."""
    try:
        got = _loaded(reader.file)["read"](Path(path))
    except Exception as error:  # noqa: BLE001
        raise ToolError(f"{reader.file.name} could not read {Path(path).name}. {type(error).__name__}: {error}{_where(error, reader.file)}") from error
    if isinstance(got, Recording):
        return got
    if isinstance(got, Mapping):
        arrays = {str(k): np.asarray(v) for k, v in got.items()}
        rate = arrays.pop("rate", None)                    # samples in a second: the times follow from it
        if rate is not None and arrays:
            if rate.ndim or not float(rate) > 0:
                raise ToolError(f"{reader.file.name}: rate is one number, the samples in a second")
            arrays["time_ms"] = np.arange(max(max(a.shape, default=1) for a in arrays.values())) * 1000.0 / float(rate)
        return arrays
    raise ToolError(f"{reader.file.name} gave back a {type(got).__name__}. Return a dictionary of arrays, such as time and voltage, or a Recording")
