"""The parts of Neuro that have nothing to do with neurons: units, values, functions, conditions and repeats.

    speed = 3                                  # a value that every line below can use
    f(x) = 1 / (1 + exp(-x))                   # a function
    y = if x > 0 then f(x) else 0              # a condition inside a formula

    if v > -40                                 # or over several lines
      g = 2
    else
      g = 0.5

    for k in 1 to 4                            # {k} stands for 1, 2, 3 and 4
      L{k} -> L{k+1}  strength 2

Neuron programs, equation blocks and networks that learn all read their text through here, so all of them
understand the same words. What comes out is plainer text, with the number of the line each piece came from.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from .formula import FUNCTIONS, TAKEN, FormulaError, compile_python, read

NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
NAME = r"[A-Za-z_]\w*"
MOST_LINES = 20_000
# What a unit is worth in the engine, which counts in ms and mV. Units of current and conductance are only labels.
UNITS: Dict[str, float] = {
    "ms": 1, "s": 1000, "us": 0.001, "mV": 1, "V": 1000, "Hz": 1, "kHz": 1000, "%": 0.01,
    **{u: 1 for u in ("pA", "nA", "uA", "nS", "uS", "mS", "pF", "nF", "uF", "MOhm", "GOhm", "kOhm", "uA/cm2", "mS/cm2", "uF/cm2", "S/cm2", "mM", "um")},
}
ALSO = {"msec": "ms", "sec": "s", "second": "s", "seconds": "s", "hz": "Hz", "mv": "mV", "µA": "uA", "µS": "uS", "µm": "um", "µs": "us", "MΩ": "MOhm", "GΩ": "GOhm"}
#: Functions that are there from the start, written like the ones people add.
BUILT_IN = {"relu": (("x",), "max(x, 0)"), "sigmoid": (("x",), "1 / (1 + exp(-x))"), "step": (("x",), "where(x > 0, 1, 0)")}


class NeuroError(ValueError):
    """A mistake in a program, with the line it is on."""

    def __init__(self, line: int, message: str, part: str = ""):
        super().__init__(f"Line {line}: {message}" if line else message)
        self.line, self.message, self.part = line, message, part


def bare(text: str) -> str:
    """A formula without its units: ``-w / 100 ms`` becomes ``-w / 100``. The engine counts in ms and mV."""
    def number(m: "re.Match[str]") -> str:
        unit = ALSO.get(m.group(2), m.group(2)).replace("µ", "u")
        if unit not in UNITS:
            return m.group(0)
        return f"{float(m.group(1)) * UNITS[unit]:.12g}"

    return re.sub(r"(?<![\w.])((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-zµΩ]+(?:/cm2)?)(?![\w(])", number, text)


def pieces(text: str, marks: str = ",;") -> List[str]:
    """Split at commas, but not inside brackets."""
    out, depth, here = [], 0, ""
    for ch in text:
        depth += (ch in "([{") - (ch in ")]}")
        if ch in marks and depth == 0:
            out.append(here)
            here = ""
        else:
            here += ch
    return [p.strip() for p in [*out, here] if p.strip()]


def _end(text: str, at: int) -> int:
    """Where the brackets or the list around position ``at`` end."""
    depth = 0
    for i in range(at, len(text)):
        if text[i] in "([{":
            depth += 1
        elif text[i] in ")]}":
            if depth == 0:
                return i
            depth -= 1
        elif text[i] == "," and depth == 0:
            return i
    return len(text)


def choose(text: str) -> str:
    """``if a then b else c`` becomes ``where(a, b, c)``, also inside brackets and one in another."""
    m = None
    for m in re.finditer(r"\bif\b", text):              # the last one first: it holds no other
        pass
    if m is None or not re.search(r"\bthen\b", text[m.end():]):
        return text
    stop = _end(text, m.end())
    inner = text[m.end():stop]
    parts = _split_choice(inner)
    if parts is None:
        return text
    return choose(f"{text[:m.start()]}where({parts[0]}, {parts[1]}, {parts[2]}){text[stop:]}")


def _split_choice(text: str) -> Any:
    depth, then, other = 0, None, None
    for m in re.finditer(r"[(\[{]|[)\]}]|\bthen\b|\belse\b", text):
        w = m.group(0)
        if w in "([{":
            depth += 1
        elif w in ")]}":
            depth -= 1
        elif depth == 0 and w == "then" and then is None:
            then = m
        elif depth == 0 and w == "else" and then is not None and other is None:
            other = m
    if then is None or other is None:
        return None
    out = text[: then.start()].strip(), text[then.end(): other.start()].strip(), text[other.end():].strip()
    return out if all(out) else None


@dataclass
class Grammar:
    """What a text has defined for itself."""

    functions: Dict[str, Tuple[Tuple[str, ...], str]] = field(default_factory=lambda: dict(BUILT_IN))
    values: Dict[str, str] = field(default_factory=dict)              # as written, with the unit
    where: Dict[str, int] = field(default_factory=dict)

    def plain(self, text: str) -> str:
        """One formula, with its conditions and functions written out."""
        text = choose(text)
        if "if" not in text and not re.search(rf"\b(?:{'|'.join(map(re.escape, self.functions))})\s*\(", text):
            return text
        try:
            tree = ast.parse(" ".join(text.replace("^", "**").split()), mode="eval").body
        except (SyntaxError, ValueError, RecursionError):
            return text                                                # the reader of formulas says what is wrong
        return ast.unparse(_Inline(self.functions).visit(tree))

    def worth(self, text: str, line: int, names: Mapping[str, float]) -> float:
        """A small sum such as ``k + 1`` or ``2*size``."""
        known = {**{k: float(_number(v)) for k, v in self.values.items() if _number(v) is not None}, **names}      # type: ignore[arg-type]
        try:
            f = read(self.plain(bare(text)))
        except FormulaError as error:
            raise NeuroError(line, f"inside {{ }}: {error}", text) from None
        lost = sorted(f.names - set(known))
        if lost:
            raise NeuroError(line, f"inside {{ }} I do not know '{lost[0]}'", text)
        try:
            return float(compile_python("worth", list(known), [], [f], one=True)(*known.values())[0])
        except (ArithmeticError, ValueError):
            raise NeuroError(line, f"{{{text}}} cannot be calculated", text) from None

    # -- a whole text -------------------------------------------------------------------------------------------

    def unfold(self, rows: Sequence[str], values: bool = True) -> List[Tuple[str, int]]:
        """Every line that is left once functions, values, conditions and repeats are taken care of."""
        kept: List[Tuple[str, int]] = []
        for number, raw in enumerate(rows, 1):
            line = raw.replace("\t", "    ").split("#", 1)[0].rstrip()
            if line.strip():
                kept.append((line, number))
        out = self._repeat(kept, {})
        rest: List[Tuple[str, int]] = []
        for line, number in out:
            m = re.fullmatch(rf"\s*({NAME})\s*\(\s*({NAME}(?:\s*,\s*{NAME})*)\s*\)\s*=\s*(.+)", line)
            if m:
                self._function(m.group(1), tuple(a.strip() for a in m.group(2).split(",")), m.group(3), number)
                continue
            m = re.fullmatch(rf"({NAME})\s*=\s*({NUMBER}\s*(?:%|[A-Za-zµΩ][\w/²]*)?)", line) if values else None
            if m:
                name = m.group(1)
                if name in TAKEN:
                    raise NeuroError(number, f"'{name}' has a meaning of its own, so it cannot be a name", name)
                if name in self.values:
                    raise NeuroError(number, f"{name} already has a value", name)
                self.values[name], self.where[name] = m.group(2).strip(), number
                continue
            rest.append((line, number))
        return self._decide(rest)

    def _function(self, name: str, args: Tuple[str, ...], body: str, line: int) -> None:
        if name in FUNCTIONS or name in self.functions and name not in BUILT_IN:
            raise NeuroError(line, f"there is already a function called {name}", name)
        if len(set(args)) != len(args):
            raise NeuroError(line, f"{name} has two values of the same name", name)
        text = self.plain(bare(body))                    # it can use the functions above it, and never itself
        try:
            read(text)
        except FormulaError as error:
            raise NeuroError(line, str(error)[:1].lower() + str(error)[1:], body) from None
        self.functions[name] = (args, text)

    def _repeat(self, rows: List[Tuple[str, int]], names: Dict[str, float]) -> List[Tuple[str, int]]:
        out: List[Tuple[str, int]] = []
        k = 0
        while k < len(rows):
            line, number = rows[k]
            m = re.fullmatch(rf"(\s*)for\s+({NAME})\s+in\s+(.+?)\s*:?", line)
            if not m:
                out.append((re.sub(r"\{([^{}]+)\}", lambda q: f"{self.worth(q.group(1), number, names):.12g}", line) if "{" in line and names else line, number))
                k += 1
                continue
            depth, body = len(m.group(1)), []
            k += 1
            while k < len(rows) and _depth(rows[k][0]) > depth:
                body.append(rows[k])
                k += 1
            if not body:
                raise NeuroError(number, "nothing is repeated here. Write the lines to repeat below, a little to the right", line.strip())
            shift = min(_depth(r[0]) for r in body) - depth
            body = [(r[shift:], n) for r, n in body]
            for value in self._range(m.group(3), number, names):
                out += self._repeat(body, {**names, m.group(2): value})
                if len(out) > MOST_LINES:
                    raise NeuroError(number, f"this repeats into more than {MOST_LINES:,} lines", line.strip())
        return out

    def _range(self, text: str, line: int, names: Mapping[str, float]) -> List[float]:
        m = re.fullmatch(r"(.+?)\s*(?:\bto\b|\.\.)\s*(.+)", text)
        if not m:
            return [self.worth(p, line, names) for p in pieces(text)]
        a, b = self.worth(m.group(1), line, names), self.worth(m.group(2), line, names)
        if abs(b - a) > MOST_LINES:
            raise NeuroError(line, f"this repeats more than {MOST_LINES:,} times", text)
        way = 1 if b >= a else -1
        return [a + way * i for i in range(int(abs(b - a) + 1e-9) + 1)]

    def _decide(self, rows: List[Tuple[str, int]]) -> List[Tuple[str, int]]:
        """``if`` over several lines becomes one line for every name that it sets."""
        out: List[Tuple[str, int]] = []
        k = 0
        while k < len(rows):
            line, number = rows[k]
            m = re.fullmatch(r"(\s*)if\s+(.+?)\s*:?", line)
            if not m:
                if re.match(r"\s*(else|elif)\b", line):
                    raise NeuroError(number, "this 'else' has no 'if' above it at the same distance from the left", line.strip())
                out.append((line, number))
                k += 1
                continue
            depth = len(m.group(1))
            once = re.fullmatch(rf"(.+?)\s+then\s+({NAME}'?)\s*=\s*(.+?)\s+else\s+(?:({NAME}'?)\s*=\s*)?(.+)", m.group(2))
            if once and once.group(4) in (None, once.group(2)):
                out.append((f"{m.group(1)}{once.group(2)} = if {once.group(1)} then {once.group(3)} else {once.group(5)}", number))
                k += 1
                continue
            branches: List[Tuple[str, List[Tuple[str, int]]]] = []
            test = m.group(2)
            while True:
                k += 1
                body = []
                while k < len(rows) and _depth(rows[k][0]) > depth:
                    body.append(rows[k])
                    k += 1
                if not body:
                    raise NeuroError(number, "after 'if' come lines that stand a little to the right, or: x = if a > b then 1 else 0", line.strip())
                branches.append((test, self._decide(body)))
                more = re.fullmatch(r"(\s*)(?:elif|else\s+if)\s+(.+?)\s*:?", rows[k][0]) if k < len(rows) else None
                if more and len(more.group(1)) == depth:
                    test = more.group(2)
                    continue
                last = re.fullmatch(r"(\s*)else\s*:?", rows[k][0]) if k < len(rows) else None
                if test and last and len(last.group(1)) == depth:
                    test = ""
                    continue
                break
            out += _merge(branches, m.group(1), number)
        return out


def _depth(line: str) -> int:
    return len(line) - len(line.lstrip())


def _merge(branches: List[Tuple[str, List[Tuple[str, int]]]], space: str, number: int) -> List[Tuple[str, int]]:
    said: List[Dict[str, Tuple[str, int]]] = []
    order: List[str] = []
    for _, body in branches:
        here: Dict[str, Tuple[str, int]] = {}
        for line, n in body:
            for part in pieces(line.strip()):
                m = re.fullmatch(rf"({NAME}\s*'?)\s*=\s*(.+)", part)
                if not m:
                    raise NeuroError(n, f"below 'if' comes what a name is worth, such as g = 2, not '{part}'", part)
                name = m.group(1).replace(" ", "")
                here[name] = (m.group(2), n)
                if name not in order:
                    order.append(name)
        said.append(here)
    out = []
    for name in order:
        lost = next((i for i, here in enumerate(said) if name not in here), None)
        if lost is not None or branches[-1][0]:
            raise NeuroError(number, f"say also what {name} is otherwise, below 'else'", name)
        text = said[-1][name][0]
        for (test, _), here in list(zip(branches, said))[-2::-1]:
            text = f"if {test} then {_safe(here[name][0])} else {_safe(text)}"
        out.append((f"{space}{name} = {text}", said[0][name][1]))
    return out


def _safe(text: str) -> str:
    return f"({text})" if re.search(r"\bif\b", text) else text


def _number(text: str) -> Any:
    m = re.fullmatch(rf"\s*({NUMBER})\s*([^\s\d].*)?", text)
    if not m:
        return None
    unit = ALSO.get((m.group(2) or "").strip(), (m.group(2) or "").strip()).replace("µ", "u").replace("²", "2")
    return float(m.group(1)) * UNITS.get(unit, 1)


class _Inline(ast.NodeTransformer):
    def __init__(self, functions: Mapping[str, Tuple[Tuple[str, ...], str]]):
        self.functions = functions

    def visit_IfExp(self, node: ast.IfExp) -> ast.AST:
        self.generic_visit(node)
        return ast.Call(ast.Name("where", ast.Load()), [node.test, node.body, node.orelse], [])

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if not isinstance(node.func, ast.Name) or node.func.id not in self.functions:
            return node
        args, body = self.functions[node.func.id]
        if len(node.args) != len(args) or node.keywords:
            raise FormulaError(f"{node.func.id} takes {len(args)} value{'s' if len(args) > 1 else ''}, not {len(node.args)}")
        return _Put(dict(zip(args, node.args))).visit(ast.parse(body, mode="eval").body)


class _Put(ast.NodeTransformer):
    def __init__(self, given: Mapping[str, ast.expr]):
        self.given = given

    def visit_Call(self, node: ast.Call) -> ast.AST:
        node.args = [self.visit(a) for a in node.args]
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return self.given.get(node.id, node)
