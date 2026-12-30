"""Networks that learn from examples, written in Neuro.

    # A small network. A ? marks what training finds.
    hidden[24] = relu(sum(w * picture) + b)
    out = sum(u * hidden) + c
    w, b, u, c ?

A name that nothing defines is what comes in. ``sum(...)`` runs over everything in the vector inside it. A learned
number inside ``sum`` is one number for every pair (a weight), outside of it one for every neuron (a bias), and one
with a starting value, such as ``tau = 20 ms ?``, is shared by the whole group.

A group can also be spiking neurons, which look at each example for a while:

    hidden[24]
      v' = (sum(w * picture) + b - v) / 20 ms
      fire when v > 1, then v = 0
    out = sum(u * count(hidden)) + c
    w, b, u, c ?
    look 100 ms

``count(hidden)`` is how many spikes each one fired, ``last(hidden)`` its voltage at the end. ``sum(r * hidden)`` in an
equation adds r to v for every spike that arrives.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np

from . import grad as G
from ..engine.language.formula import CONSTANTS, FUNCTIONS, FormulaError, closest
from ..engine.language.grammar import NAME, NUMBER, Grammar, NeuroError, bare, pieces
from ..engine.language.neuro import quantity
from .values import Examples, FlowError

OVER = ("sum", "mean")                       # run over a whole vector
WATCH = ("count", "last")                    # what a spiking group did
MOST_WEIGHTS = 3_000_000


@dataclass
class Line:
    """One line of the program: a layer, a helper, or an equation of a spiking group."""

    name: str
    text: str
    tree: ast.expr
    line: int


@dataclass
class Group:
    name: str
    size: int                                            # 0: as many as there are answers
    line: int
    value: Optional[Line] = None                         # name = ...
    rates: List[Line] = field(default_factory=list)      # x' = ...
    helpers: List[Line] = field(default_factory=list)
    level: Optional[ast.expr] = None                     # fires when the voltage is above this
    steps: List[Line] = field(default_factory=list)
    start: Dict[str, float] = field(default_factory=dict)

    @property
    def moves(self) -> bool:
        return bool(self.rates)


class _Sums(ast.NodeTransformer):
    """Refuse everything that is not maths, with ``sum``, ``mean``, ``count`` and ``last`` on top of the usual functions."""

    def __init__(self, line: int, text: str):
        self.line, self.text = line, text


def _tree(text: str, line: int, grammar: Grammar) -> ast.expr:
    from ..engine.language.formula import read

    plain = grammar.plain(bare(text.replace("^", "**")))
    # The reader of formulas knows functions of numbers only, so the others go through it in disguise.
    hidden = re.sub(r"\b(sum|mean|count|last)\s*\(", lambda m: {"sum": "abs((", "mean": "sqrt((", "count": "exp((", "last": "log(("}[m.group(1)], plain)
    hidden = _close(hidden)
    try:
        read(hidden)
        return ast.parse(" ".join(plain.split()), mode="eval").body
    except FormulaError as error:
        raise FlowError(str(error).lstrip(": ")[:1].upper() + str(error).lstrip(": ")[1:], line) from None
    except SyntaxError:
        raise FlowError(f"I cannot read '{text}'.", line) from None


def _close(text: str) -> str:
    """Close the double brackets that :func:`_tree` opened."""
    out, stack, k = "", [], 0
    while k < len(text):
        if text[k] == "(":
            twice = text[k:k + 2] == "((" and re.search(r"(abs|sqrt|exp|log)$", out) is not None
            stack.append(2 if twice else 1)
            out += "((" if twice else "("
            k += 2 if twice else 1
            continue
        if text[k] == ")" and stack:
            out += ")" * stack.pop()
        else:
            out += text[k]
        k += 1
    return out


def _calls(tree: ast.AST, *names: str) -> List[ast.Call]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names]


def _names(tree: ast.AST) -> List[str]:
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return list(dict.fromkeys(n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in called and n.id not in CONSTANTS))


class Net:
    """A program, read and checked. ``fit_to`` gives it the size of its examples."""

    def __init__(self, text: str):
        self.text = text
        self.groups: List[Group] = []
        self.free: Dict[str, Optional[float]] = {}          # learned numbers, with a start if one is given
        self.free_line: Dict[str, int] = {}
        self.fixed: Dict[str, float] = {}
        self.look, self.dt = 100.0, 2.0
        self._read()

    # -- reading ----------------------------------------------------------------------------------------------------

    def _read(self) -> None:
        grammar = Grammar()
        try:
            rows = grammar.unfold(self.text.split("\n"), values=False)
        except (NeuroError, FormulaError) as error:
            raise FlowError(getattr(error, "message", str(error)), getattr(error, "line", 0)) from None
        block: Optional[Group] = None
        for raw, line in rows:
            said = raw.strip()
            if raw[0] == " ":
                if block is None:
                    raise FlowError("This line is indented, but it belongs to no group. Start it at the left edge.", line)
                self._inside(block, said, line, grammar)
                continue
            head = re.fullmatch(rf"({NAME})\s*(?:\[\s*(\d+)\s*\])?\s*:?", said)
            if head and not said.endswith("?"):
                block = self._group(head.group(1), int(head.group(2) or 0) or 1, line)
                continue
            block = None
            m = re.fullmatch(rf"(?:look|run)\s+(?:for\s+)?({NUMBER}\s*(?:ms|s)?)(?:\s+(?:in\s+)?steps?\s+(?:of\s+)?({NUMBER}\s*(?:ms)?))?", said)
            if m:
                self.look, self.dt = quantity(m.group(1), line).value, quantity(m.group(2), line).value if m.group(2) else self.dt
                if not (self.dt > 0 and 1 <= self.look / self.dt <= 1000):
                    raise FlowError("It can look for 1 to 1000 steps.", line)
                continue
            m = re.fullmatch(rf"({NAME})\s*\[\s*(\d+)\s*\]\s*=\s*(.+)", said)
            if m:
                self._layer(m.group(1), int(m.group(2)), m.group(3), line, grammar)
                continue
            if said.rstrip().endswith("?") and "=" not in said or re.fullmatch(rf"{NAME}(?:\s*,\s*{NAME})*\s*=\s*\?", said):
                for name in re.findall(NAME, said.split("=")[0]):
                    self._free(name, None, line)
                continue
            for part in pieces(said):
                m = re.fullmatch(rf"({NAME})\s*=\s*(.+)", part)
                if not m:
                    raise FlowError(f"I cannot read '{part}'. A line makes a group (hidden[24] = ...), an answer (out = ...), or says what is learned (w ?).", line)
                name, value = m.groups()
                if re.fullmatch(rf"{NUMBER}\s*[A-Za-zµ%/]*\s*\??", value.strip()):
                    q = quantity(value.rstrip("? "), line)
                    if value.strip().endswith("?"):
                        self._free(name, q.value, line)
                    else:
                        self._new(name, line)
                        self.fixed[name] = q.value
                else:
                    self._layer(name, 0, value, line, grammar)
        if not self.groups:
            raise FlowError("Write at least one line such as: out = sum(w * x) + b", 1)
        for g in self.groups:
            if not g.value and not g.rates:
                raise FlowError(f"{g.name} has no equation yet. Below it, a little to the right, write: v' = (sum(w * x) + b - v) / 20 ms", g.line)
        known = {g.name for g in self.groups} | set(self.free) | set(self.fixed)
        self.unknown: Dict[str, int] = {}
        for g in self.groups:
            own = {r.name for r in g.rates} | {h.name for h in g.helpers}
            for part in self._parts(g):
                for name in _names(part.tree):
                    if name not in known and name not in own and name != "t":
                        self.unknown.setdefault(name, part.line)
        for name, line in self.free_line.items():
            if not any(name in _names(p.tree) for g in self.groups for p in self._parts(g)):
                raise FlowError(f"'{name}' is to be learned, but no line uses it.", line)
        if not self.free:
            raise FlowError("Nothing here can be learned. Mark a number with a question mark, such as: w ?", 1)
        used = {n for g in self.groups for p in self._parts(g) for n in _names(p.tree) if n != g.name}
        ends = [g for g in self.groups if g.name not in used]
        self.out = next((g for g in self.groups if g.name == "out"), ends[-1] if ends else self.groups[-1])
        if self.out.moves:
            raise FlowError(f"The answer has to be one number for each example, and {self.out.name} changes over time. Add: out = sum(u * count({self.out.name})) + c", self.out.line)
        self.order = self._order()

    @staticmethod
    def _parts(g: Group) -> List[Line]:
        out = ([g.value] if g.value else []) + g.rates + g.helpers + g.steps
        return out + ([Line("level", "", g.level, g.line)] if g.level is not None else [])

    def _new(self, name: str, line: int) -> None:
        if name in FUNCTIONS or name in OVER or name in WATCH or name in CONSTANTS or name == "t":
            raise FlowError(f"'{name}' has a meaning of its own, so it cannot be a name.", line)
        if name in self.free or name in self.fixed or any(g.name == name for g in self.groups):
            raise FlowError(f"There is already something called '{name}'.", line)

    def _free(self, name: str, start: Optional[float], line: int) -> None:
        self._new(name, line)
        self.free[name], self.free_line[name] = start, line

    def _group(self, name: str, size: int, line: int) -> Group:
        self._new(name, line)
        if not 0 <= size <= 5000:
            raise FlowError("A group can have up to 5,000 neurons.", line)
        self.groups.append(Group(name, size, line))
        return self.groups[-1]

    def _layer(self, name: str, size: int, text: str, line: int, grammar: Grammar) -> None:
        g = self._group(name, size, line)
        g.value = Line(name, text, _tree(text, line, grammar), line)

    def _inside(self, g: Group, said: str, line: int, grammar: Grammar) -> None:
        if g.value:
            raise FlowError(f"{g.name} already has its equation in the line above.", line)
        m = re.fullmatch(r"fires?\s+(?:when|if|at)\s+v\s*>\s*(.+?)(?:\s*,?\s*\bthen\b\s*(.+))?", said)
        if m:
            g.level = _tree(m.group(1), line, grammar)
            for step in pieces(m.group(2) or ""):
                q = re.fullmatch(rf"({NAME})\s*([+\-*/]?)=\s*(.+)", step)
                if not q:
                    raise FlowError(f"After 'then' comes a change, such as v = 0 or w += 1, not '{step}'.", line)
                text = f"{q.group(1)} {q.group(2)} ({q.group(3)})" if q.group(2) else q.group(3)
                g.steps.append(Line(q.group(1), text, _tree(text, line, grammar), line))
            return
        if said.startswith("fire"):
            raise FlowError("Say when it fires, such as: fire when v > 1, then v = 0", line)
        for part in pieces(said):
            m = re.fullmatch(rf"start\s+({NAME})\s*=\s*({NUMBER}.*)", part)
            if m:
                g.start[m.group(1)] = quantity(m.group(2), line).value
                continue
            m = re.fullmatch(rf"({NAME})\s*('?)\s*=\s*(.+)", part)
            if not m:
                raise FlowError(f"I cannot read '{part}'. Inside a group come equations such as v' = (sum(w * x) - v) / 20 ms", line)
            name, prime, text = m.groups()
            if not prime and re.fullmatch(rf"{NUMBER}\s*[A-Za-zµ%/]*\s*\??", text.strip()):
                q = quantity(text.rstrip("? "), line)
                if text.strip().endswith("?"):
                    self._free(name, q.value, line)
                else:
                    self._new(name, line)
                    self.fixed[name] = q.value
                continue
            (g.rates if prime else g.helpers).append(Line(name, text, _tree(text, line, grammar), line))

    def _order(self) -> List[List[Group]]:
        """Which groups come first. All spiking groups run side by side, in one go."""
        names = {g.name: g for g in self.groups}
        needs = {g.name: {n for p in self._parts(g) for n in _names(p.tree) if n in names and n != g.name} for g in self.groups}
        moving = [g for g in self.groups if g.moves]
        out: List[List[Group]] = []
        done: Set[str] = set()
        left = [g for g in self.groups]
        while left:
            ready = [g for g in left if not g.moves and needs[g.name] <= done]
            if ready:
                out += [[g] for g in ready]
            elif any(g.moves for g in left) and all(needs[g.name] <= done | {m.name for m in moving} for g in moving):
                ready = moving
                out.append(moving)
            else:
                raise FlowError(f"{left[0].name} waits for itself. Only spiking groups can be joined in a circle.", left[0].line)
            done |= {g.name for g in ready}
            left = [g for g in left if g not in ready]
        return out

    # -- sizes ------------------------------------------------------------------------------------------------------------

    def fit_to(self, width: int, columns: Sequence[str], answers: int) -> None:
        """Find out how many learned numbers there are, now that the examples are known."""
        self.width, self.columns, self.answers = width, list(columns), answers
        self.vector: Optional[str] = None
        self.single: Dict[str, int] = {}
        for name, line in self.unknown.items():
            if name in self.columns:
                self.single[name] = self.columns.index(name)
            elif self.vector is None:
                self.vector = name
            else:
                raise FlowError(f"I do not know '{name}'.{closest(name, [*self.columns, *self.fixed, *self.free, *[g.name for g in self.groups]])} "
                                f"If training should find it, add: {name} ?", line)
        if not self.vector and not self.single:
            raise FlowError("No line uses what comes in. Use a name of your own for it, such as: sum(w * x)", self.out.line)
        self.size = {g.name: g.size or (answers if g is self.out else 1) for g in self.groups}
        if self.size[self.out.name] != answers:
            raise FlowError(f"{self.out.name} should give {answers} number{'s' if answers > 1 else ''} for each example, not {self.size[self.out.name]}. Leave the number in brackets out.", self.out.line)
        self.shape: Dict[str, Tuple[int, ...]] = {}
        for g in self.groups:
            for p in self._parts(g):
                self._sizes(p.tree, self.size[g.name], None, p.line, g)
        count = sum(int(np.prod(s)) for s in self.shape.values())
        if count > MOST_WEIGHTS:
            raise FlowError(f"That is {count:,} numbers to learn. Take fewer neurons, or pictures with fewer points.")
        self.count = count

    def _length(self, name: str) -> int:
        return self.width if name == self.vector else 1 if name in self.single else self.size.get(name, 1)

    def _sizes(self, node: ast.AST, m: int, over: Optional[int], line: int, g: Group) -> None:
        own = {r.name for r in g.rates} | {h.name for h in g.helpers}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in OVER:
            if over is not None:
                raise FlowError("One sum inside another is not possible. Give the inner one a line of its own.", line)
            inner = [n for n in _names(node) if n not in self.free and n not in self.fixed]
            sizes = {self._length(n) if n not in own else m for n in inner} - {1}
            if len(sizes) > 1:
                raise FlowError(f"Inside this sum, {' and '.join(inner)} have different sizes.", line)
            for a in node.args:
                self._sizes(a, m, next(iter(sizes), 1), line, g)
            return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in WATCH:
            name = node.args[0].id if isinstance(node.args[0], ast.Name) else ""
            if name not in self.size or not next(q for q in self.groups if q.name == name).moves:
                raise FlowError(f"{node.func.id}(...) takes a spiking group, such as {node.func.id}(hidden).", line)
        if isinstance(node, ast.Name) and node.id not in CONSTANTS:
            name = node.id
            if name in self.free:
                shape: Tuple[int, ...] = () if self.free[name] is not None else (over, m) if over is not None else (m,)
                if self.shape.setdefault(name, shape) != shape:
                    raise FlowError(f"'{name}' is used in two places of different size. Give each its own name.", line)
            elif over is None and name not in own and self._length(name) not in (1, m):
                raise FlowError(f"{name} is {self._length(name)} numbers and {g.name} is {m}. Add them up: sum(w * {name}), and below: w ?", line)
        for child in ast.iter_child_nodes(node):
            if isinstance(node, ast.Call) and child is node.func:
                continue
            self._sizes(child, m, over, line, g)

    def begin(self, seed: int) -> Dict[str, np.ndarray]:
        """Where training starts: small random weights, everything else at zero or at the given value."""
        rng = np.random.default_rng(seed)
        out = {}
        for name, shape in self.shape.items():
            start = self.free[name]
            if start is not None:
                out[name] = np.array(start, dtype=np.float32)
            elif len(shape) == 2:
                out[name] = (rng.standard_normal(shape) * np.sqrt(1.0 / max(shape[0], 1))).astype(np.float32)
            else:
                out[name] = np.zeros(shape, dtype=np.float32)
        return out

    # -- calculating ----------------------------------------------------------------------------------------------------------

    def answer(self, x: np.ndarray, numbers: Mapping[str, Any], tape: Any = None, see: Optional[Dict[str, Any]] = None, slope_of: bool = False) -> Tuple[G.T, Optional[G.T], Dict[str, G.T]]:
        """The answers for a batch of examples. ``see`` collects what the groups did."""
        free = {k: G.leaf(v, tape) for k, v in numbers.items()}
        came = G.leaf(x, tape) if slope_of else G.T(x)
        env: Dict[str, Any] = {**self.fixed, **free, **CONSTANTS}
        if self.vector:
            env[self.vector] = came
        for name, i in self.single.items():
            env[name] = G.T(x[:, i:i + 1])
        for part in self.order:
            if part[0].moves:
                self._move(part, env, len(x), see)
            else:
                g = part[0]
                assert g.value is not None
                got = self._work(g.value.tree, env, self.size[g.name])
                if raw_shape(got) != (len(x), self.size[g.name]):
                    got = got + G.T(np.zeros((len(x), self.size[g.name]), dtype=np.float32))
                env[g.name] = got
                if see is not None:
                    see[g.name] = G.raw(got)
        return env[self.out.name], came if slope_of else None, free

    def _work(self, node: ast.AST, env: Mapping[str, Any], m: int) -> Any:
        if isinstance(node, ast.Constant):
            return float(node.value)                                     # type: ignore[arg-type]
        if isinstance(node, ast.Name):
            return env[node.id]
        if isinstance(node, ast.UnaryOp):
            x = self._work(node.operand, env, m)
            return ~np.asarray(G.raw(x), dtype=bool) if isinstance(node.op, ast.Not) else -x if isinstance(node.op, ast.USub) else x
        if isinstance(node, ast.BinOp):
            a, b = self._work(node.left, env, m), self._work(node.right, env, m)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b
            if isinstance(node.op, ast.Pow):
                return G.power(a, b) if isinstance(a, G.T) or isinstance(b, G.T) else a ** b
            return a - b * np.floor(G.raw(a) / G.raw(b))
        if isinstance(node, ast.Compare):
            values = [G.raw(self._work(x, env, m)) for x in [node.left, *node.comparators]]
            tests = [_COMPARE[type(op)](a, b) for a, op, b in zip(values, node.ops, values[1:])]
            return np.logical_and.reduce(tests)
        if isinstance(node, ast.BoolOp):
            parts = [np.asarray(G.raw(self._work(v, env, m)), dtype=bool) for v in node.values]
            return np.logical_and.reduce(parts) if isinstance(node.op, ast.And) else np.logical_or.reduce(parts)
        assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        name = node.func.id
        if name in OVER:
            got = self._sum(node.args[0], env, m)
            return got if name == "sum" else got / float(max(self._length(next(n for n in _names(node) if n not in self.free and n not in self.fixed)), 1))
        if name in WATCH:
            return env[f"{name} {node.args[0].id}"]                       # type: ignore[attr-defined]
        return G.call(name, [self._work(a, env, m) for a in node.args])

    def _sum(self, node: ast.expr, env: Mapping[str, Any], m: int, sign: float = 1.0) -> Any:
        """A sum over a vector. With one learned weight in a product it is a product of matrices, which is fast."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            right = sign if isinstance(node.op, ast.Add) else -sign
            return self._sum(node.left, env, m, sign) + self._sum(node.right, env, m, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return self._sum(node.operand, env, m, -sign)
        over, under = _factors(node)
        weights = [f for f in over if isinstance(f, ast.Name) and len(self.shape.get(f.id, ())) == 2]
        rest = [f for f in over if f not in weights]
        if len(weights) > 1 or any(len(self.shape.get(n, ())) == 2 for f in [*rest, *under] for n in _names(f)):
            raise FlowError("Inside a sum, write one learned weight times what it weighs, such as sum(w * x).", self.free_line.get(weights[0].id if weights else "", 0))
        value: Any = 1.0
        for f in rest:
            value = value * self._work(f, env, m)
        for f in under:
            value = value / self._work(f, env, m)
        if sign < 0:
            value = -value
        if not weights:
            return G.total(value if isinstance(value, G.T) else G.T(value))
        w = env[weights[0].id]
        if not isinstance(value, G.T) or value.v.ndim < 2:
            value = value * G.T(np.ones((1, w.v.shape[0]), dtype=np.float32))
        return G.matmul(value, w)

    def _move(self, groups: List[Group], env: Dict[str, Any], rows: int, see: Optional[Dict[str, Any]]) -> None:
        """Spiking groups, step by step. What stays the same is worked out only once."""
        env = env if see is None else env
        moving = {g.name for g in groups} | {r.name for g in groups for r in [*g.rates, *g.helpers]} | {"t"}
        state: Dict[str, Dict[str, Any]] = {}
        programs = []
        for g in groups:
            m, own = self.size[g.name], {}
            still = _Still(self, env, m, moving)
            order = _in_order(g)
            programs.append((g, m, [(h.name, still.visit(_copy(h.tree))) for h in order], [(r.name, still.visit(_copy(r.tree))) for r in g.rates],
                             still.visit(_copy(g.level)) if g.level is not None else None, [(s.name, still.visit(_copy(s.tree))) for s in g.steps], still.kept))
            for r in g.rates:
                own[r.name] = G.T(np.full((rows, m), g.start.get(r.name, 0.0), dtype=np.float32))
            state[g.name] = own
        steps, dt = max(1, int(round(self.look / self.dt))), self.dt
        fired: Dict[str, Any] = {g.name: G.T(np.zeros((rows, self.size[g.name]), dtype=np.float32)) for g in groups}
        count: Dict[str, Any] = {g.name: None for g in groups}
        track: Dict[str, List[np.ndarray]] = {g.name: [] for g in groups}
        volts: Dict[str, List[np.ndarray]] = {g.name: [] for g in groups}
        for k in range(steps):
            felt = {n: s / dt if any(g.name == n and g.level is not None for g in groups) else state[n]["v"] for n, s in fired.items()}      # a spike adds its weight to v
            after = {}
            for g, m, helpers, rates, level, resets, kept in programs:
                here = {**env, **kept, **felt, **state[g.name], "t": k * dt}
                for name, tree in helpers:
                    here[name] = self._work(tree, here, m)
                new = {name: state[g.name][name] + self._work(tree, here, m) * dt for name, tree in rates}
                if level is not None:
                    top = self._work(level, {**here, **new}, m)
                    s = G.spike(new["v"] - top, float(np.mean(np.abs(G.raw(top)))) or 1.0)
                    if see is not None:
                        track[g.name].append(s.v.astype(bool))
                        volts[g.name].append(np.where(s.v > 0, G.raw(top), new["v"].v))
                    then = {**here, **new}
                    for name, tree in resets:
                        then[name] = G.where(s.v > 0, self._work(tree, then, m), new[name])
                    new = {name: then[name] for name in new}
                    after[g.name] = s
                    count[g.name] = s if count[g.name] is None else count[g.name] + s
                elif see is not None:
                    volts[g.name].append(new["v"].v)
                state[g.name] = new
            fired.update(after)
        for g in groups:
            env[f"count {g.name}"] = count[g.name] if count[g.name] is not None else G.T(np.zeros((rows, self.size[g.name]), dtype=np.float32))
            env[f"last {g.name}"] = state[g.name].get("v")
            env[g.name] = env[f"count {g.name}"]
            if see is not None:
                see[g.name] = G.raw(env[f"count {g.name}"])
                see[f"spikes {g.name}"], see[f"voltage {g.name}"] = np.array(track[g.name]), np.array(volts[g.name])


_COMPARE = {ast.Gt: np.greater, ast.GtE: np.greater_equal, ast.Lt: np.less, ast.LtE: np.less_equal, ast.Eq: np.equal, ast.NotEq: np.not_equal}


def raw_shape(x: Any) -> Tuple[int, ...]:
    return x.v.shape if isinstance(x, G.T) else np.shape(x)


def _copy(tree: ast.expr) -> ast.expr:
    return ast.parse(ast.unparse(tree), mode="eval").body


def _in_order(g: Group) -> List[Line]:
    left, out = list(g.helpers), []
    while left:
        waits = {h.name for h in left}
        ready = [h for h in left if not set(_names(h.tree)) & waits]
        if not ready:
            raise FlowError(f"'{left[0].name}' needs itself to be calculated.", left[0].line)
        out += ready
        left = [h for h in left if h not in ready]
    return out


def _factors(node: ast.expr) -> Tuple[List[ast.expr], List[ast.expr]]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Div)):
        a, b = _factors(node.left), _factors(node.right)
        return (a[0] + b[0], a[1] + b[1]) if isinstance(node.op, ast.Mult) else (a[0] + b[1], a[1] + b[0])
    return [node], []


class _Still(ast.NodeTransformer):
    """Works out, once, every part of an equation that does not change while time goes on."""

    def __init__(self, net: Net, env: Mapping[str, Any], m: int, moving: Set[str]):
        self.net, self.env, self.m, self.moving = net, env, m, moving
        self.kept: Dict[str, Any] = {}

    def visit(self, node: ast.AST) -> Any:
        if isinstance(node, (ast.BinOp, ast.Call)) and not set(_names(node)) & self.moving and not _calls(node, *WATCH):
            name = f"_{len(self.kept)}"
            self.kept[name] = self.net._work(node, self.env, self.m)
            return ast.Name(name, ast.Load())
        return self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> Any:
        return node


# -- training -----------------------------------------------------------------------------------------------------------------

@dataclass
class Trained:
    net: Net
    numbers: Dict[str, np.ndarray]
    goal: str
    names: List[str]                                    # what the answers mean
    path: List[Tuple[float, float]]                     # after every turn: how wrong on what it learns from, and on what it never sees
    middle: np.ndarray
    spread: np.ndarray
    scale: Tuple[float, float] = (0.0, 1.0)             # of a number it predicts

    def ready(self, x: np.ndarray) -> np.ndarray:
        return ((x - self.middle) / self.spread).astype(np.float32)

    def says(self, x: np.ndarray, see: Optional[Dict[str, Any]] = None) -> np.ndarray:
        """Its answers. For kinds: above zero means yes, and the further above, the surer."""
        out = []
        for k in range(0, len(x), 512):
            seen: Optional[Dict[str, Any]] = {} if see is not None else None
            out.append(self.net.answer(self.ready(x[k:k + 512]), self.numbers, see=seen)[0].v)
            if see is not None and k == 0:
                see.update(seen or {})
        got = np.concatenate(out) if out else np.empty((0, len(self.names)), dtype=np.float32)
        return got * self.scale[1] + self.scale[0] if self.goal == "number" else got

    def looks_for(self, x: np.ndarray, which: int = 0) -> np.ndarray:
        """How its answer changes with every number that comes in, on average over these examples."""
        total = np.zeros(x.shape[1])
        for k in range(0, len(x), 256):
            tape: List[Any] = []
            z, came, _ = self.net.answer(self.ready(x[k:k + 256]), self.numbers, tape=tape, slope_of=True)
            one = G.one(z, np.asarray(z.v[:, which].sum()), lambda g, z=z: g * np.eye(z.v.shape[1], dtype=np.float32)[which][None, :] * np.ones_like(z.v))
            G.backwards(one)
            if came is not None and came.g is not None:
                total += (came.g / self.spread).sum(axis=0)
        return total / max(len(x), 1)


def train(net: Net, examples: Examples, goal: str, one: str = "", turns: int = 20, speed: float = 0.01, batch: int = 64, calm: float = 1e-4, seed: int = 1,
          tell: Callable[[float, str], None] = lambda part, step="": None) -> Trained:
    """Teach a network by its mistakes (Adam, small batches). What is set aside is only looked at, never learned from."""
    learn = ~examples.aside
    names, y = target_of(examples, goal, one)
    net.fit_to(examples.x.shape[1], examples.columns, len(names))
    x = examples.x
    picture = examples.shape is not None
    middle = np.zeros(x.shape[1], np.float32) if picture else x[learn].mean(axis=0)
    spread = np.ones(x.shape[1], np.float32) if picture else np.maximum(x[learn].std(axis=0), 1e-6)
    ready = ((x - middle) / spread).astype(np.float32)
    scale = (0.0, 1.0)
    if goal == "number":
        scale = (float(y[learn].mean()), float(y[learn].std()) or 1.0)
        y = ((y - scale[0]) / scale[1]).astype(np.float32)
    loss = {"one": G.soft_yes, "all": G.soft_one, "number": G.squares}[goal]
    rng = np.random.default_rng(seed)
    numbers = net.begin(seed)
    m = {k: np.zeros_like(v) for k, v in numbers.items()}
    s = {k: np.zeros_like(v) for k, v in numbers.items()}
    rows, away = np.flatnonzero(learn), np.flatnonzero(~learn)
    check = {"seen": rng.choice(rows, min(600, len(rows)), replace=False), "new": rng.choice(away, min(600, len(away)), replace=False) if len(away) else away}

    def wrong(which: np.ndarray) -> float:
        if not len(which):
            return float("nan")
        return float(loss(net.answer(ready[which], numbers)[0], y[which]).v)

    path = [(wrong(check["seen"]), wrong(check["new"]))]
    count, whole = 0, turns * max(1, -(-len(rows) // batch))
    for turn in range(turns):
        order = rng.permutation(rows)
        for k in range(0, len(order), batch):
            pick = order[k:k + batch]
            tape: List[Any] = []
            z, _, free = net.answer(ready[pick], numbers, tape=tape)
            G.backwards(loss(z, y[pick]))
            count += 1
            rate = speed * 0.5 * (1 + np.cos(np.pi * count / whole)) + speed * 0.01
            for name, leaf in free.items():
                if leaf.g is None:
                    continue
                g = np.nan_to_num(leaf.g) + (calm * numbers[name] if numbers[name].ndim == 2 else 0)
                m[name] = 0.9 * m[name] + 0.1 * g
                s[name] = 0.999 * s[name] + 0.001 * g * g
                own = rate * (abs(net.free[name] or 1.0) if net.free[name] is not None else 1.0)          # a shared number moves in steps of its own size
                numbers[name] = (numbers[name] - own * (m[name] / (1 - 0.9 ** count)) / (np.sqrt(s[name] / (1 - 0.999 ** count)) + 1e-8)).astype(np.float32)
            if count % 8 == 0:
                tell(count / whole, f"turn {turn + 1} of {turns}")
        path.append((wrong(check["seen"]), wrong(check["new"])))
        if not np.isfinite(path[-1][0]):
            raise FlowError("The numbers ran off to infinity while it learned. Take a smaller step, or check the equations.")
    return Trained(net, numbers, goal, names, path, middle, spread, scale)


def target_of(examples: Examples, goal: str, one: str) -> Tuple[List[str], np.ndarray]:
    """What the network should say for each example."""
    if goal == "number":
        if examples.names:
            raise FlowError("The answers of these examples are names, not numbers. Choose “Tell all apart”.")
        return [examples.title or "number"], np.asarray(examples.y, dtype=np.float32)[:, None]
    if not examples.names:
        raise FlowError("The answers of these examples are numbers, so there are no kinds to tell apart. Choose “Predict a number”.")
    if goal == "all":
        return list(examples.names), np.asarray(examples.y, dtype=int)
    wanted = next((i for i, n in enumerate(examples.names) if n.strip().lower() == one.strip().lower()), None)
    if wanted is None:
        raise FlowError(f"There is nothing called '{one}' in these examples. There is: {', '.join(examples.names[:12])}" + (" …" if len(examples.names) > 12 else ""))
    return [examples.names[wanted]], (np.asarray(examples.y, dtype=int) == wanted).astype(np.float32)[:, None]
