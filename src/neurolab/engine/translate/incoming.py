"""Models from other tools, on their way into NeuroLab: every one becomes a program in Neuro.

A program can be read, changed and run at once, so nothing about the model stays hidden. What a
file holds and Neuro does not have is said in ``notes``, or refused by name: never left out in silence.
"""

from __future__ import annotations

import ast
import keyword
import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np

from ..language.formula import TAKEN
from ..language.neuro import WORDS

LARGEST = 2_000_000
ENDINGS = {".ode": "XPPAUT", ".nml": "NeuroML", ".xml": "NeuroML"}


@dataclass(frozen=True)
class Arrived:
    """A model from another tool, as a program in Neuro."""

    name: str
    text: str
    source: str
    notes: Tuple[str, ...] = ()


@dataclass
class Sketch:
    """One kind of neuron while it is collected. Expressions are Python, with ``v`` for the voltage and ``I`` for the current."""

    name: str
    rates: Dict[str, str] = field(default_factory=dict)
    helpers: Dict[str, str] = field(default_factory=dict)
    params: Dict[str, float] = field(default_factory=dict)
    start: Dict[str, float] = field(default_factory=dict)
    level: str = ""
    then: List[Tuple[str, str]] = field(default_factory=list)
    pause: str = ""


def safe_name(name: str, taken: Iterable[str]) -> str:
    """A name that Neuro accepts and nothing else has."""
    plain = re.sub(r"\W", "_", name, flags=re.ASCII).strip("_") or "x"
    if plain[0].isdigit():
        plain = "x" + plain
    taken = set(taken)
    out, n = plain, 1
    while out in TAKEN or out in WORDS or out in ("cell", "source", "v", "I", "if", "else", "elif", "step", "sigmoid", "relu", "sum", "count") or keyword.iskeyword(out) or out in taken:
        n += 1
        out = f"{plain}_{n}"
    return out


def number(x: float) -> str:
    return f"{x:.10g}"


class _Spell(ast.NodeTransformer):
    """New names, and calls that Neuro spells in another way."""

    def __init__(self, names: Mapping[str, str]):
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.Name(self.names.get(node.id, node.id), node.ctx)


class _Whole(ast.NodeTransformer):
    """3.0 is 3, and a minus in front of a number belongs to it."""

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        return ast.Constant(int(node.value)) if isinstance(node.value, float) and node.value.is_integer() and abs(node.value) < 1e9 else node


def rename(text: str, names: Mapping[str, str]) -> str:
    return ast.unparse(_Spell(names).visit(ast.parse(text, mode="eval")))


def names_in(text: str) -> set:
    return {n.id for n in ast.walk(ast.parse(text, mode="eval")) if isinstance(n, ast.Name)}


def spelled(text: str) -> str:
    """The expression as Neuro shows it."""
    text = ast.unparse(_Whole().visit(ast.parse(text, mode="eval")))
    return re.sub(r"\s*\*\*\s*", "^", text)


def neuron_text(s: Sketch) -> List[str]:
    """The neuron block, in the order a person would write it."""
    out = [f"neuron {s.name}"]
    out += [f"  {k}' = {spelled(f)}" for k, f in s.rates.items()]
    out += [f"  {k} = {spelled(f)}" for k, f in s.helpers.items()]
    values = [f"{k} = {number(v)}" for k, v in s.params.items()]
    row = ""
    for value in values:
        if row and len(row) + len(value) > 90:
            out.append("  " + row)
            row = ""
        row += (", " if row else "") + value
    if row:
        out.append("  " + row)
    if s.level:
        then = [f"{k} = {spelled(f)}" for k, f in s.then]
        out.append(f"  fire when v > {spelled(s.level)}" + (f", then {', '.join(then)}" if then else "") + (f", pause {spelled(s.pause)}" if s.pause else ""))
    if s.start:
        out.append("  start " + ", ".join(f"{k} = {number(v)}" for k, v in s.start.items()))
    return out


def remarks(lines: Iterable[str], width: int = 110) -> List[str]:
    out = []
    for line in lines:
        words = "".join(ch if ch.isprintable() else " " for ch in line).strip()
        if words:
            out.append("# " + words[:width].rstrip())
    return out


def tried(build: Callable[[str, float], str], start: float, level: str, step: float) -> Tuple[str, float, str]:
    """A short trial run: a step that does not blow up, and for equations that draw their own spikes the level that counts as one."""
    from ..language.neuro import compile_text

    trace, given = None, step
    for _ in range(6):
        program = compile_text(build(level or "1e6", step), "trial")
        try:
            rec = program.run(duration=min(float(program.spec["time"]), 4000 * step if level else 2000.0))
        except FloatingPointError:
            step = round(step / 2, 6)
            continue
        trace = next((t for t in rec.traces if t.name.lower().startswith("volt")), rec.traces[0] if rec.traces else None)
        break
    guess = 0.0 if start < -20 or abs(start) < 5 else start + 40.0
    if trace is None:
        return level or number(guess), given, "In a trial run the numbers ran off to infinity, also with smaller steps. Look at the values and at where it starts."
    said = f"A step of {number(given)} ms was too long for these equations: it is {number(step)} ms now." if step < given else ""
    if level:
        return level, step, said
    v = trace.data[0]
    low, high = float(v.min()), float(v.max())
    size = max(abs(low), abs(high), 1e-9)
    late, middle = v[v.size // 5:], (low + high) / 2
    if high - low < 0.05 * size or low < -35 and -60 < high <= -20 or not np.any((late[1:] > middle) & (late[:-1] <= middle)):
        return number(guess), step, f"{said} With these numbers it did not fire in a trial run, so {number(guess)} as the level of a spike is a guess.".strip()
    if low < -35 and high > -20:                                                # a membrane in mV
        return ("0" if high > 5 else "-20"), step, f"{said} The file does not say what counts as a spike. NeuroLab counts one when v rises through {'0' if high > 5 else '-20'} mV.".strip()
    digits = max(0, 1 - int(np.floor(np.log10(high - low))))
    return number(round(middle, digits)), step, f"{said} The file does not say what counts as a spike. NeuroLab counts one when v rises through the middle of its range.".strip()


def written(kinds: List[Sketch], about: List[str], header: str, rest: Callable[[float], List[str]], step: float, notes: List[str]) -> str:
    """The whole program: what was said in the file, what changed on the way, the neurons, and what happens to them."""
    open_ = kinds[0] if len(kinds) == 1 and not kinds[0].level else None

    def build(level: str, step: float, extra: Iterable[str] = ()) -> str:
        if open_:
            open_.level = level
        lines = [*remarks(about), *(["#"] if about else []), f"# {header}", *[r for n in extra for r in remarks(textwrap.wrap(n, 62))]]
        for s in kinds:
            lines += ["", *neuron_text(s)]
        if open_:
            open_.level = ""
        return "\n".join([*lines, "", *rest(step)]) + "\n"

    level, step, said = tried(build, kinds[0].start.get("v", 0.0) if kinds else 0.0, "" if open_ else "given", step)
    if said:
        notes.append(said)
    notes[:] = list(dict.fromkeys(notes))
    return build(level, step, notes)


def finished(name: str, source: str, text: str, notes: Iterable[str]) -> Arrived:
    """Make sure that it is a program that runs, before anybody gets it."""
    from ..language.neuro import NeuroError, compile_text

    try:
        compile_text(text, name)
    except NeuroError as error:
        raise ValueError(f"I could read this {source} file, but not turn it into a program that runs: {error}") from None
    return Arrived(name, text, source, tuple(dict.fromkeys(n for n in notes if n)))


def arrive(path: Path, text: Optional[str] = None, others: Optional[Mapping[str, str]] = None) -> Arrived:
    """Read a model file of another tool. With TEXT, no file is opened: OTHERS holds the files that it asks for, by name."""
    path = Path(path)
    kind = ENDINGS.get(path.suffix.lower())
    if kind is None:
        raise ValueError(f"I do not know the ending of {path.name}. I can read .ode (XPPAUT) and .nml (NeuroML 2).")
    inside = text is None
    if text is None:
        if path.stat().st_size > LARGEST:
            raise ValueError(f"{path.name} is too long to be a model file.")
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    if len(text) > LARGEST:
        raise ValueError(f"{path.name} is too long to be a model file.")
    if kind == "XPPAUT":
        from .from_xpp import read_ode

        return read_ode(text, path.stem)
    from .from_neuroml import read_neuroml

    return read_neuroml(text, path.stem, path.parent if inside else None, others)
