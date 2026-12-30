"""A whole simulation as one short program, in a small part of Python that every language has.

The program written here uses numbers, lists, loops, conditions and functions of numbers, and
nothing else. So it runs as it is, and :mod:`neurolab.engine.translate.tongues` can write the same
steps in C, Rust, C#, Julia, MATLAB, Go or JavaScript. Everything about neurons is decided here,
once; the other languages only differ in how they spell it.

It computes what :func:`neurolab.engine.networks.circuit.simulate_circuit` computes: the same
equations, the same steps, the same treatment of thresholds, pauses, delays and synapses. The
program carries results of NeuroLab with it and compares itself with them at the end.
"""

from __future__ import annotations

import ast
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..language.custom import CustomModel, from_text
from ..language.formula import CONSTANTS, FUNCTIONS, Formula, needed
from ..language.library import as_equations, find_model
from ..networks.circuit import _gaps, _wired
from ..neurons.simulate import Stimulus

#: How many connections, one by one, still make a program that an editor opens and a compiler takes.
MOST_WRITTEN = 100_000

#: Words that mean something in one of the languages, or that the program uses itself.
BUSY = set("""
abstract and any array as asm async auto await base become begin bool boolean box break byte case catch cell chan char checked class clear
const constructor continue crate debugger decimal def default defer del delegate delete do double dyn elif else elseif end enum error eval
event except explicit export extern fallthrough false final finally fixed float fn for foreach from func function global go goto if impl
implicit import in inline instanceof int interface internal is lambda let local lock long loop macro main map match method mod module move mut
namespace native new nil none None not null object of operator or otherwise out override package params parfor pass persistent priv private
protected pub public quote raise range readonly ref register restrict return sbyte sealed select Self self short signed sizeof spmd stackalloc
static str string struct super switch then this throw throws trait transient true True False try type typedef typeof uint ulong unchecked union
unsafe unsigned unsized use ushort using var virtual void volatile where while with yield baremodule do primitive mutable isa outer
abs acos asin atan ceil cos cosh exp expm1 floor fmax fmin fmod log log10 log2 max min pow round sin sinh sqrt tan tanh pick exprel zeros ones
fill length size printf fprintf println print open close write len append double char int32 pi e i j k t s p q x y g r span im Inf NaN inf nan
eps ans math Math System Console Program Array Vec String Option Some Ok Err usize f64 i32 u8 fs require module process Number float64 fmt os
chance normal arrivals dice step steps part line above below rise share hold armed fired moment spiking many slow fast push came slot spot seat
strength first target weight late made into into_first sender_of waiting pre pre_at post post_at spare ready used_at bound bound_at group count
seen wrong worst listed level away shape wanted taken left first_of total mean fade mean_fast fade_fast peak since period trace spikes w_now gone
DT STEPS DURATION SEED N INPUTS GROUPS PATHS RECEPTORS DEPTH SEATS POSTS CHECK
gamma lgamma tgamma beta j0 j1 jn y0 y1 yn index rindex signal time clock random srandom read link pipe pause remove rename div atof free malloc calloc
realloc system erf erfc hypot logb scalb ldexp frexp modf remainder rint trunc fma fdim cbrt exp2 exp10 pow10 sincos drem finite isnan isinf infinity
stdin stdout stderr EOF NULL errno environ timezone FILE Model Filled args memory full eager still gain warm far turn top when filled size rate found odds
pair flow before ahead through
""".split())


def words(text: Any, longest: int = 300) -> str:
    """Text of a person for a comment or a message: one line that no language can take for code."""
    flat = " ".join("".join(ch if ch.isprintable() and ch not in "\\`$%{}\"<>" else " " for ch in str(text)).split())
    return flat.replace("*/", "* /").replace("/*", "/ *").replace("--", "-")[:longest].strip()


def label(text: Any) -> str:
    """The name of a group for tables and messages."""
    return "".join(ch if ch.isascii() and (ch.isalnum() or ch in " _.+-") else "_" for ch in str(text))[:40].strip() or "neurons"


def slug(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40].strip("-") or "network"


def number(value: float) -> str:
    """The shortest text that gives this number back, always with a point or an exponent."""
    text = repr(float(value))
    if text in ("inf", "-inf", "nan"):
        raise ValueError("a number of this model is infinite")
    if "e" in text and "." not in text:
        head, _, tail = text.partition("e")
        text = f"{head}.0e{tail}"
    return text


# -- formulas ---------------------------------------------------------------------------------


class _Plain(ast.NodeTransformer):
    """A checked formula, with the program's names and only the functions that all languages have."""

    def __init__(self, names: Mapping[str, str]) -> None:
        self.names = names

    def visit_Constant(self, node: ast.Constant) -> ast.expr:
        return ast.Constant(float(node.value))

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return ast.Constant(CONSTANTS[node.id]) if node.id in CONSTANTS else ast.Name(self.names.get(node.id, node.id), ast.Load())

    def _number(self, node: ast.expr) -> ast.expr:
        """A condition counts as 1 or 0 where a number is wanted."""
        done = self.visit(node)
        if isinstance(node, (ast.Compare, ast.BoolOp)) or isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return ast.IfExp(done, ast.Constant(1.0), ast.Constant(0.0))
        return done

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        left, right = self._number(node.left), self._number(node.right)
        if isinstance(node.op, ast.Mod):  # with the sign of the divisor, which the languages do not agree on
            whole = ast.Call(ast.Name("floor", ast.Load()), [ast.BinOp(left, ast.Div(), right)], [])
            return ast.BinOp(left, ast.Sub(), ast.BinOp(whole, ast.Mult(), right))
        return ast.BinOp(left, node.op, right)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        if isinstance(node.op, ast.UAdd):
            return self._number(node.operand)
        if isinstance(node.op, ast.USub):
            inner = self._number(node.operand)
            return ast.Constant(-inner.value) if isinstance(inner, ast.Constant) else ast.UnaryOp(node.op, inner)
        return ast.UnaryOp(node.op, self.visit(node.operand))

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        values = [self._number(x) for x in [node.left, *node.comparators]]
        pairs: List[ast.expr] = [ast.Compare(a, [op], [b]) for a, op, b in zip(values, node.ops, values[1:])]
        return pairs[0] if len(pairs) == 1 else ast.BoolOp(ast.And(), pairs)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        assert isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
        name = node.func.id
        if name == "where":
            return ast.IfExp(self.visit(node.args[0]), self._number(node.args[1]), self._number(node.args[2]))
        args = [self._number(x) for x in node.args]

        def call(what: str, *given: ast.expr) -> ast.expr:
            return ast.Call(ast.Name(what, ast.Load()), list(given), [])

        return call("min", call("max", args[0], args[1]), args[2]) if name == "clip" else call(name, *args)


class _Digits(ast.NodeTransformer):
    def visit_Constant(self, node: ast.Constant) -> ast.expr:
        return ast.Name(number(node.value), ast.Load()) if isinstance(node.value, float) else node


def say(formula: Formula, names: Mapping[str, str]) -> str:
    return ast.unparse(_Digits().visit(_Plain(names).visit(formula.tree)))


# -- the parts of the network -----------------------------------------------------------------


@dataclass
class _Kind:
    """One model. Groups that use it share its equations, whatever their numbers are."""

    key: str
    cell: CustomModel
    groups: List[int] = field(default_factory=list)
    fixed: Dict[str, float] = field(default_factory=dict)      # parameters that are the same for all its neurons
    varied: List[str] = field(default_factory=list)            # and those that are not
    names: Dict[str, str] = field(default_factory=dict)        # what each quantity is called in the program
    tail: str = ""

    def used(self, formulas: Sequence[Formula]) -> set:
        chain = needed(formulas, self.cell.definition.equations.helpers)
        return set().union(*[f.names for f in formulas], *[f.names for _, f in chain])


@dataclass
class _Group:
    name: str
    kind: int
    count: int
    first: int
    params: Dict[str, float]
    spread: Dict[str, float]
    each: Dict[str, List[float]]
    noise: float
    scatter: float
    deaf: bool = False                                             # what arrives in the pause after a spike is lost
    names: List[str] = field(default_factory=list)


@dataclass
class _Way:
    """The synapses from one group to another.

    ``pairs`` holds measured connections: sender, listener (both from 0 on, within their groups) and
    how many synapses join them. The two ``only`` are the neurons that take part, when not all do.
    """

    name: str
    row: Mapping[str, Any]
    source: int
    senders: int
    target: int
    listeners: int
    same: bool
    receptor: int
    pairs: Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]] = None
    senders_only: Optional[List[int]] = None
    listeners_only: Optional[List[int]] = None


@dataclass
class Plan:
    """What the program has to do, with all names and numbers settled."""

    name: str
    about: str
    reference: str
    duration: float
    dt: float
    seed: int
    groups: List[_Group]
    kinds: List[_Kind]
    inputs: List[Tuple[str, Mapping[str, Any], int]]
    receptors: List[Mapping[str, Any]]
    ways: List[_Way]
    rain: List[Tuple[Mapping[str, Any], int, int]]                 # (row, group, receptor)
    pushes: List[Tuple[str, Mapping[str, Any], List[Tuple[int, int]]]]
    shaped: Optional[Stimulus] = None                              # the neurons' own current I follows this shape
    neurons: int = 0
    cells: int = 0
    watch: int = 2
    spec: Optional[Mapping[str, Any]] = None                       # the description it came from
    gaps: List[Tuple[str, np.ndarray, np.ndarray, np.ndarray]] = field(default_factory=list)     # junctions: the two neurons and the strength

    @property
    def is_random(self) -> bool:
        """Whether anything in it is drawn by chance."""
        return (any(g.noise or g.scatter or any(g.spread.values()) for g in self.groups) or bool(self.rain) or any("times" not in row for _, row, _ in self.inputs)
                or any(w.row["pattern"] == "random" and w.row.get("chance", 0) < 1 or w.row["spread"] or w.row["delay_spread"] for w in self.ways))

    def called(self, neuron: int) -> str:
        """What a neuron is called: its own name if it has one, else its group and its number."""
        g = next(g for g in self.groups if g.first <= neuron < g.first + g.count)
        return label(g.names[neuron - g.first]) if g.names else f"{label(g.name)} {neuron - g.first + 1}" if g.count > 1 else label(g.name)


def _equations(model: str, spec: Mapping[str, Any]) -> CustomModel:
    if model in spec["neurons"]:
        return from_text(spec["neurons"][model], slug(model))
    found = find_model(model)
    return found if isinstance(found, CustomModel) else as_equations(found.id)


def plan_network(spec: Mapping[str, Any], *, duration: Optional[float] = None, dt: Optional[float] = None, seed: int = 1) -> Plan:
    """Sort out a network that the engine's ``complete`` described."""
    kinds: Dict[str, _Kind] = {}
    groups: List[_Group] = []
    at, where = 0, {}
    for name, g in spec["groups"].items():
        if g["neuron"] not in kinds:
            kinds[g["neuron"]] = _Kind(g["neuron"], _equations(g["neuron"], spec))
        kind = kinds[g["neuron"]]
        kind.groups.append(len(groups))
        where[name] = (at, g["count"], len(groups))
        groups.append(_Group(name, list(kinds).index(g["neuron"]), g["count"], at, {k: float(v) for k, v in g["params"].items()}, dict(g["spread"]),
                             dict(g.get("each") or {}), float(g["noise"]), float(g["scatter"]), bool(g.get("deaf")), list(g.get("names") or [])))
        at += g["count"]
    neurons = at
    inputs = []
    for name, row in spec["inputs"].items():
        where[name] = (at, row["count"], -1)
        inputs.append((name, row, at))
        at += row["count"]
    receptors: List[Mapping[str, Any]] = []
    tags: Dict[Tuple[Any, ...], int] = {}

    def receptor(row: Mapping[str, Any]) -> int:
        tag = ("kick",) if row["kind"] == "kick" else (row["kind"], row["decay"], row["rise"], row["reversal"] if row["kind"] == "conductance" else 0.0, row["magnesium"])
        if tag not in tags:
            tags[tag] = len(receptors)
            receptors.append(row)
        return tags[tag]

    ways = [_way(f"{name} {s} to {to}" if len(row["from"]) * len(row["to"]) > 1 else name, row, s, to, where, receptor(row))
            for name, row in spec["synapses"].items() if row["kind"] != "gap" for s in row["from"] for to in row["to"]]
    gaps = [(g.name, where[g.source][0] + g.a, where[g.target][0] + g.b, g.strength) for g in _gaps(spec, np.random.default_rng([int(seed), 4])) if g.count]
    listed = sum(w.pairs[0].size for w in ways if w.pairs is not None) + sum(a.size for _, a, _, _ in gaps)
    if listed > MOST_WRITTEN:
        raise ValueError(f"This wiring names {listed:,} connections one by one, and a program would have to hold them all as text. Up to {MOST_WRITTEN:,} fit. Cut out a smaller part of the diagram first.")
    rain = [(row, where[to][2], receptor(row)) for row in spec["background"].values() for to in row["to"]]
    pushes = []
    for name, row in spec["stimuli"].items():
        spans = []
        for to in row["to"]:
            first, count, _ = where[to]
            if to in (row.get("only") or {}):
                spans += [(first + n - 1, first + n) for n in row["only"][to]]
                continue
            low = int(round(row["part"][0] * count))
            spans.append((first + low, first + min(count, max(low + 1, int(round(row["part"][1] * count))))))
        pushes.append((name, row, _joined(spans)))
    step = float(dt or spec.get("dt") or min([0.1, *[find_dt(g["neuron"], spec) for g in spec["groups"].values()]]))
    return Plan(spec["name"], spec["about"], spec["reference"], float(duration or spec["time"]), step, int(seed), groups, list(kinds.values()), inputs,
                receptors, ways, rain, pushes, None, neurons, at, int(spec["record"]["voltage"]), spec, gaps)


def _way(name: str, row: Mapping[str, Any], source: str, target: str, where: Mapping[str, Tuple[int, int, int]], receptor: int) -> _Way:
    """One path, with the connections written out where they are measured or where only some neurons take part."""
    senders, listeners = where[source][1], where[target][1]
    way = _Way(name, row, *where[source][:2], *where[target][:2], source == target, receptor)
    some = (row.get("only_from") or {}).get(source), (row.get("only_to") or {}).get(target)
    if row["pattern"] == "list" or (any(some) and row["pattern"] != "random"):
        i, j, many = _wired(np.random.default_rng(0), row, source, target, senders, listeners, name)      # nothing here is drawn by chance
        way.pairs = (i, j, np.ones(i.size) if many is None else many)
    elif any(some):
        if "each" in row or row.get("near"):
            raise ValueError(f"{label(name)} joins only some neurons, with {'a fixed number of inputs' if 'each' in row else 'a reach'}. I can translate that only when it goes by chance alone.")
        way.senders_only, way.listeners_only = ([n - 1 for n in x] if x else None for x in some)
    return way


def find_dt(model: str, spec: Mapping[str, Any]) -> float:
    return _equations(model, spec).dt if model in spec["neurons"] else find_model(model).dt


def _joined(spans: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for low, high in sorted(spans):
        if out and low <= out[-1][1]:
            out[-1] = (out[-1][0], max(high, out[-1][1]))
        else:
            out.append((low, high))
    return out


def plan_cell(meta: Mapping[str, Any], name: str, duration: float, count: int, cell: CustomModel) -> Plan:
    """One neuron, or one for each value of a sweep, from the notes of a run."""
    if meta.get("waveform"):
        raise ValueError("This run used a recorded current, which a short program cannot hold. Export a run with a simple stimulus instead.")
    stim = Stimulus(**(meta.get("stimulus") or {}))
    params, each = {}, {}
    for key, value in meta["params"].items():
        if np.ndim(value):
            each[key] = [float(v) for v in np.ravel(value)]
            params[key] = each[key][0]
        else:
            params[key] = float(value)
    kind = _Kind(cell.id, cell, [0])
    group = _Group("neurons" if count > 1 else "neuron", 0, count, 0, params, {}, each, float(stim.noise), 0.0)
    return Plan(cell.name, name, cell.reference, float(duration), float(meta["dt"]), int(meta.get("seed", 1)), [group], [kind], [], [], [], [], [], stim,
                count, count, count)


# -- writing it down --------------------------------------------------------------------------


class _Page:
    """Lines of the program, and how far they stand in."""

    def __init__(self) -> None:
        self.lines: List[str] = []
        self.deep = 0

    def __call__(self, *lines: str) -> None:
        self.lines += [("    " * self.deep + line) if line else "" for line in lines]

    @contextmanager
    def under(self, head: str) -> Iterator[None]:
        self(head)
        self.deep += 1
        yield
        self.deep -= 1

    @contextmanager
    def when(self, wanted: Any, head: str) -> Iterator[None]:
        """The block, with its first line only when it is needed."""
        if wanted:
            with self.under(head):
                yield
        else:
            yield


def _list(values: Sequence[Any], width: int = 120) -> str:
    out, row = [], ""
    for v in values:
        text = f'"{v}"' if isinstance(v, str) else str(int(v)) if isinstance(v, (int, np.integer)) else number(v)
        if row and len(row) + len(text) > width:
            out.append(row)
            row = ""
        row += text + ", "
    out.append(row.rstrip(", "))
    return "[" + "\n    ".join(x.rstrip() for x in out) + "]"


class _Writer:
    def __init__(self, plan: Plan, answer: Optional[Mapping[str, Any]]) -> None:
        self.plan, self.answer = plan, answer
        self.head, self.tools, self.body = _Page(), _Page(), _Page()
        self.random = plan.is_random
        self.taken: Dict[str, str] = {}
        self.functions: set = set()
        self.many_groups = len(plan.groups) > 1
        self.many_kinds = len(plan.kinds) > 1
        self.single = plan.cells == 1

    # -- names and tables ------------------------------------------------------------------

    def _fresh(self, name: str) -> str:
        plain = "".join(ch if ch.isascii() else f"u{ord(ch):x}" for ch in name).strip("_") or "x"
        if re.match(r"^(all|each|rates|threshold|rearmed|after|START|SPREAD|LOW|HIGH|I)_", plain):
            plain = plain.replace("_", "", 1)  # I_Na becomes INa: the program has its own names that begin like this
        while plain in BUSY or plain in self.taken or re.match(r"^d?[A-Za-z]\w*_new$", plain):
            plain += "_"
        return plain

    def _names(self) -> None:
        """Every quantity of every model gets a name that nothing else has."""
        shared: Dict[str, str] = {}
        for kind in self.plan.kinds:
            kind.tail = f"_{slug(kind.cell.id).replace('-', '_')}" if self.many_kinds else ""
            cell = kind.cell
            for p in cell.params:
                values = {self.plan.groups[g].params[p.name] for g in kind.groups}
                loose = any(self.plan.groups[g].spread.get(p.name) or p.name in self.plan.groups[g].each for g in kind.groups)
                if len(values) > 1 or loose:
                    kind.varied.append(p.name)
                else:
                    kind.fixed[p.name] = values.pop()
            formulas = [f for _, f in cell.definition.equations.rates]
            formulas += [f for f in (cell.definition.level, cell.definition.rearm, cell.definition.refractory) if f] + [f for _, f in cell.definition.reset]
            formulas += [f for _, f in cell.definition.start]
            used = kind.used(formulas) | {"I"}
            kind.varied = [n for n in kind.varied if n in used]
            kind.fixed = {n: v for n, v in kind.fixed.items() if n in used}
            for name in [*cell.states, *kind.varied, *[h for h, _ in cell.definition.equations.helpers]]:
                if name == "I":
                    kind.names["I"] = "I"
                    continue
                if name not in shared:
                    shared[name] = self._fresh(name)
                    self.taken[shared[name]] = name
                kind.names[name] = shared[name]
        for kind in self.plan.kinds:
            for name in kind.fixed:
                if name == "I":
                    kind.names["I"] = "I"
                    continue
                own = self._fresh(name + kind.tail)
                self.taken[own] = name
                kind.names[name] = own

    def table(self, name: str, values: Sequence[Any], index: str, note: str = "") -> str:
        """A constant, or one for every column when they differ. Gives the text that reads it."""
        same = all(v == values[0] for v in values)
        text = _list(values) if not same else f'"{values[0]}"' if isinstance(values[0], str) else str(int(values[0])) if isinstance(values[0], (int, np.integer)) else number(values[0])
        self.head(*f"{name} = {text}{'  # ' + note if note else ''}".split("\n"))
        return name if same else f"{name}[{index}]"

    # -- small tools ------------------------------------------------------------------------

    def _dice(self) -> None:
        t = self.tools
        t("# Random numbers: MRG32k3a (L'Ecuyer 1999). The same SEED gives the same numbers in every language.", "dice = [12345.0] * 6", "", "")
        with t.under("def chance():"):
            t('"""A random number between 0 and 1."""', "p = 1403580.0 * dice[1] - 810728.0 * dice[0]", "p = p - floor(p / 4294967087.0) * 4294967087.0")
            with t.under("if p < 0.0:"):
                t("p = p + 4294967087.0")
            t("dice[0] = dice[1]", "dice[1] = dice[2]", "dice[2] = p", "q = 527612.0 * dice[5] - 1370589.0 * dice[3]", "q = q - floor(q / 4294944443.0) * 4294944443.0")
            with t.under("if q < 0.0:"):
                t("q = q + 4294944443.0")
            t("dice[3] = dice[4]", "dice[4] = dice[5]", "dice[5] = q")
            with t.under("if p > q:"):
                t("return (p - q) * 2.328306549295728e-10")
            t("return (p - q + 4294967087.0) * 2.328306549295728e-10")
        t("", "")
        plan = self.plan
        if any(g.noise or any(g.spread.values()) for g in plan.groups) or any(w.row["spread"] or w.row["delay_spread"] for w in plan.ways):
            with t.under("def normal():"):
                t('"""A random number from the bell curve with mean 0 and standard deviation 1."""', "far = sqrt(-2.0 * log(chance()))",
                  "turn = cos(6.283185307179586 * chance())", "return far * turn")
            t("", "")
        if plan.rain:
            with t.under("def arrivals(mean):"):
                t('"""How many events come in when MEAN are expected (Poisson)."""', "count = 0.0", "left = mean")
                with t.under("while left > 0.0:"):
                    t("part = min(left, 20.0)", "line = exp(-part)", "product = chance()")
                    with t.under("while product > line:"):
                        t("count = count + 1.0", "product = product * chance()")
                    t("left = left - part")
                t("return count")
            t("", "")

    def _formulas(self, kind: _Kind, formulas: Sequence[Formula]) -> List[str]:
        """The lines that compute the helpers these formulas need."""
        self.functions |= {"exprel"} if any("exprel(" in f.text for f in [*formulas, *[g for _, g in needed(formulas, kind.cell.definition.equations.helpers)]]) else set()
        return [f"{kind.names[n]} = {say(f, kind.names)}" for n, f in needed(formulas, kind.cell.definition.equations.helpers)]

    def _given(self, kind: _Kind, formulas: Sequence[Formula], states: bool = True, current: bool = False) -> List[str]:
        """What a function has to be told: variables, the current, and the parameters that differ between neurons."""
        used = kind.used(formulas)
        out = [kind.names[s] for s in kind.cell.states if states and (s in used or current)]
        return out + (["I"] if "I" in used or current else []) + [kind.names[p] for p in kind.varied if p != "I" and (p in used or current)]

    def _numbers(self, kind: _Kind) -> List[str]:
        """The parameters that differ between neurons and that the equations need, not only the threshold or the reset."""
        used = kind.used([f for _, f in kind.cell.definition.equations.rates])
        return [kind.names[p] for p in kind.varied if p != "I" and p in used]

    def _neuron(self, kind: _Kind) -> None:
        """The equations of one model, and one step in time."""
        t, d, cell = self.tools, kind.cell.definition, kind.cell
        rates = [f for _, f in d.equations.rates]
        states = [kind.names[s] for s in cell.states]
        given = [*states, "I", *self._numbers(kind)]
        kind_given = ", ".join(given)
        with t.under(f"def rates{kind.tail}({kind_given}):"):
            t(f'"""{words(cell.name)}: how fast each variable changes, per ms."""')
            t(*self._formulas(kind, rates))
            t(*[f"d{s} = {say(f, kind.names)}" for s, f in zip(states, rates)])
            t("return " + ", ".join(f"d{s}" for s in states))
        t("", "")
        at = cell.states.index("v")
        capped, paused = cell.resets, d.refractory is not None
        stages = {"rk4": 4, "rk2": 2, "euler": 1}[d.method]
        more = ["span", *(["share"] if paused else []), *(["line"] if capped else [])]
        about = {4: "Runge-Kutta, order 4", 2: "Runge-Kutta, order 2", 1: "Euler"}[stages]
        extra = given[len(states):]
        with t.under(f"def step{kind.tail}({', '.join([*given, *more])}):"):
            t(f'"""One step of span ms ({about})."""')
            if capped:
                t("# Past the threshold nothing is real any more, so the voltage counts as if it stood on the line.")
            if paused:
                t("# share is the part of the step in which the voltage is free to move.")

            def slope(number_: int, before: int, far: str) -> None:
                values = []
                for k, s in enumerate(states):
                    value = s if not before else f"{s} + {far} * d{s}{before}"
                    values.append(f"min({value}, line)" if k == at and capped else value)
                t(f"{', '.join(f'd{s}{number_}' for s in states)} = rates{kind.tail}({', '.join([*values, *extra])})")
                if paused:
                    t(f"d{states[at]}{number_} = d{states[at]}{number_} * share")

            slope(1, 0, "")
            if stages >= 2:
                slope(2, 1, "0.5 * span")
            if stages == 4:
                slope(3, 2, "0.5 * span")
                slope(4, 3, "span")
            for s in states:
                t(f"{s}_new = {s} + " + {1: f"span * d{s}1", 2: f"span * d{s}2", 4: f"span / 6.0 * (d{s}1 + 2.0 * (d{s}2 + d{s}3) + d{s}4)"}[stages])
            t("return " + ", ".join(f"{s}_new" for s in states))
        t("", "")
        if d.level is not None and self._moves(kind, d.level):
            with t.under(f"def threshold{kind.tail}({', '.join(self._given(kind, [d.level]))}):"):
                t('"""The voltage above which it fires."""', *self._formulas(kind, [d.level]), f"return {say(d.level, kind.names)}")
            t("", "")

    @staticmethod
    def _moves(kind: _Kind, formula: Formula) -> bool:
        """Whether a formula needs more than parameters."""
        return bool(formula.names & {*kind.cell.states, *[h for h, _ in kind.cell.definition.equations.helpers]})

    def _line(self, kind: _Kind, new: bool = False) -> str:
        """The threshold, before or after the step."""
        level = kind.cell.definition.level
        assert level is not None
        if not self._moves(kind, level):
            return say(level, kind.names)
        states = {kind.names[s] for s in kind.cell.states}
        return f"threshold{kind.tail}({', '.join(x + '_new' if new and x in states else x for x in self._given(kind, [level]))})"

    # -- the whole program --------------------------------------------------------------------

    def write(self) -> str:
        plan, h = self.plan, self.head
        self._names()
        h("# How long, and in which steps (ms)", f"DURATION = {number(plan.duration)}", f"DT = {number(plan.dt)}", f"STEPS = {int(round(plan.duration / plan.dt))}")
        if self.random:
            h("# Another number here gives other random numbers", f"SEED = {abs(plan.seed) % 1_000_000}")
        h(f"N = {plan.neurons}  # neuron{'s' if plan.neurons > 1 else ''}")
        if plan.inputs:
            h(f"INPUTS = {plan.cells - plan.neurons}  # cells that only send")
        if self.many_groups:
            h("", "# The groups: " + ", ".join(f"{label(g.name)} ({g.count})" for g in plan.groups)[:400], f"GROUPS = {len(plan.groups)}",
              *f"FIRST = {_list([*[g.first for g in plan.groups], plan.neurons])}  # number of each group's first neuron".split("\n"))
            if self.many_kinds:
                h(*f"KIND = {_list([g.kind for g in plan.groups])}  # {', '.join(f'{k}: {words(x.cell.name, 40)}' for k, x in enumerate(plan.kinds))}".split("\n"))
        for kind in plan.kinds:
            h("", f"# {words(kind.cell.name)}" + (f". {words(kind.cell.reference)}" if kind.cell.reference else ""))
            for p in kind.cell.params:
                if p.name in kind.fixed and p.name != "I":
                    note = words(p.help, 80) + (f", in {words(p.unit, 20)}" if p.unit and p.help else words(p.unit, 20))
                    h(f"{kind.names[p.name]} = {number(kind.fixed[p.name])}" + (f"  # {note}" if note else ""))
        if self.random:
            self._dice()
        for kind in plan.kinds:
            self._neuron(kind)
        self._shapes()
        with self.body.under("def main():"):
            self._main()
        if "exprel" in self.functions:
            t = _Page()
            with t.under("def exprel(x):"):
                t('"""(exp(x) - 1) / x, which is 1 at x = 0."""')
                with t.under("if abs(x) > 1.0:"):
                    t("return (exp(min(x, 700.0)) - 1.0) / x")
                t("u = exp(x)")
                with t.under("if u == 1.0:"):
                    t("return 1.0")
                t("return (u - 1.0) / log(u)")
            self.tools.lines = [*t.lines, "", "", *self.tools.lines]
        intro = [f"# {words(plan.name)}", *([f"# {words(plan.about)}"] if words(plan.about) else []), *([f"# {words(plan.reference)}"] if words(plan.reference) else []),
                 "#", "# Written by NeuroLab. Times are in ms and voltages in mV.", ""]
        return _without_leftovers("\n".join([*intro, *self.head.lines, "", "", *self.tools.lines, *self.body.lines]) + "\n")

    def _shapes(self) -> None:
        """Rates that follow a list of values over time."""
        self.profiles: Dict[int, str] = {}
        rows = [(id(row), row) for _, row, _ in self.plan.inputs] + [(id(row), row) for row, _, _ in self.plan.rain]
        for key, row in rows:
            if not row.get("profile") or key in self.profiles:
                continue
            k = len(self.profiles) + 1
            self.profiles[key] = f"profile_{k}"
            self.head("", *f"COURSE_{k} = {_list([float(v) for v in row['profile']])}  # factor for the rate, every {number(row['every'])} ms".split("\n"))
            t = self.tools
            with t.under(f"def profile_{k}(t):"):
                t('"""The factor for the rate at time t."""', f"spot = int(t / {number(row['every'])})")
                with t.under(f"if spot >= {len(row['profile']) - 1}:"):
                    t(f"return COURSE_{k}[{len(row['profile']) - 1}]")
                t(f"share = t / {number(row['every'])} - float(spot)", f"return COURSE_{k}[spot] + share * (COURSE_{k}[spot + 1] - COURSE_{k}[spot])")
            t("", "")

    def _shape(self, row: Mapping[str, Any]) -> str:
        """How strong a stimulus is, between 0 and 1, while it is on."""
        start = float(row["start"])
        since = f"(t - {number(start)})" if start else "t"
        stop = self.plan.duration if row["stop"] is None else float(row["stop"])
        if row["shape"] == "ramp":
            return f"{since} / {number(max(stop - start, 1e-9))}"
        if row["shape"] == "pulses":
            period = number(1000.0 / max(row["frequency"], 1e-9))
            return f"(1.0 if {since} - floor({since} / {period}) * {period} < {number(row['width'])} else 0.0)"
        if row["shape"] == "sine":
            return f"(0.5 - 0.5 * cos({number(2 * math.pi * row['frequency'] / 1000.0)} * {since}))"
        return ""

    def _while(self, row: Mapping[str, Any]) -> str:
        """The condition that a stimulus is on, or nothing when it always is."""
        parts = ([f"t >= {number(row['start'])}"] if row["start"] else []) + ([f"t < {number(row['stop'])}"] if row["stop"] is not None and row["stop"] < self.plan.duration else [])
        return " and ".join(parts)

    def _main(self) -> None:
        plan, b = self.plan, self.body
        if self.random:
            with b.under("for j in range(6):"):
                b("dice[j] = 12345.0 + float(SEED) * float(j + 1)")
            b("warm = 0.0")
            with b.under("for j in range(100):"):
                b("warm = warm + chance()  # the first numbers of neighbouring seeds are alike, so they are not used")
            b("")
        self._start()
        self._junctions()
        self._wiring()
        self._outputs()
        b("")
        with b.under("for k in range(STEPS):"):
            b("t = float(k) * DT")
            if self.depth:
                b("slot = k % DEPTH")
            self._traces()
            self._rain()
            self._learn_arrivals()
            for n, (_name, row, _spans) in enumerate(plan.pushes, 1):
                level, on = self._shape(row), self._while(row)
                b(f"push_{n} = {number(row['current']) + (' * ' + level if level else '') if not on else '0.0'}")
                if on:
                    with b.under(f"if {on}:"):
                        b(f"push_{n} = {number(row['current'])}" + (f" * {level}" if level else ""))
            if plan.shaped is not None:
                row = {k: getattr(plan.shaped, k) for k in ("shape", "start", "stop", "frequency", "width")}
                level, on = self._shape(row) or "1.0", self._while(row)
                if on:
                    b("level = 0.0")
                    with b.under(f"if {on}:"):
                        b(f"level = {level}")
                else:
                    b(f"level = {level}")
            if plan.gaps:
                b("", "# What flows through the gap junctions in the middle of this step")
                with b.under("for i in range(N):"):
                    b("ahead[i] = all_v[i] + 0.5 * (all_v[i] - before[i])", "before[i] = all_v[i]", "through[i] = 0.0")
                with b.under("for s in range(GAPS):"):
                    b(f"flow = {self.gap[2]} * (ahead[{self.gap[1]}] - ahead[{self.gap[0]}])", f"through[{self.gap[0]}] = through[{self.gap[0]}] + flow",
                      f"through[{self.gap[1]}] = through[{self.gap[1]}] - flow")
            b("", "many = 0  # how many fire in this step")
            with b.under("for i in range(N):"):
                start = len(b.lines)
                if self.many_groups:
                    b("g = group[i]")
                self._cell()
                if self.many_groups and not any(re.search(r"\bg\b", line) for line in b.lines[start + 1:]):
                    del b.lines[start]
            self._senders()
            self._spikes()
        self._closing()

    # -- before time starts -----------------------------------------------------------------------

    def _start(self) -> None:
        """Where every neuron starts, and the numbers that differ between neurons."""
        plan, b = self.plan, self.body
        many = self.many_groups
        b("# Where every neuron starts")
        states: Dict[str, List[Any]] = {}
        clever: List[Tuple[int, str, str]] = []                                  # starts that follow from a neuron's own parameters
        per_neuron: Dict[str, List[float]] = {}
        for g in plan.groups:
            kind = plan.kinds[g.kind]
            each = {k: np.asarray(v, dtype=float) for k, v in g.each.items()}
            own = {p.name: each.get(p.name, np.full(g.count, g.params[p.name])) for p in kind.cell.params}
            loose = {k for k, v in g.spread.items() if v}
            start = kind.cell.init(own if each else {k: v[:1] for k, v in own.items()}, g.count if each else 1)
            rules = dict(kind.cell.definition.start)
            for s in kind.cell.states:
                name = kind.names[s]
                states.setdefault(name, [0.0] * len(plan.groups))
                values = np.asarray(start[s], dtype=float)
                states[name][plan.groups.index(g)] = float(values[0])
                if s in rules and rules[s].names & (loose | set(each)) and rules[s].names <= {p.name for p in kind.cell.params}:
                    clever.append((plan.groups.index(g), name, say(rules[s], {**kind.names, **{p: f"each_{kind.names[p]}[i]" for p in kind.varied}})))
                elif np.ptp(values) > 0:
                    per_neuron.setdefault(name, [0.0] * plan.neurons)[g.first:g.first + g.count] = values.tolist()
        varied: Dict[str, str] = {}
        for kind in plan.kinds:
            for p in kind.varied:
                varied[p] = kind.names[p]
        rows = {}
        for p, name in varied.items():
            base, spread, low, high = [], [], [], []
            for g in plan.groups:
                cell = plan.kinds[g.kind].cell
                has = p in [q.name for q in cell.params]
                value = g.params.get(p, 0.0)
                base.append(value)
                spread.append(float(g.spread.get(p, 0.0)))
                spec = cell.param(p) if has else None
                low.append(min(spec.low, value) if spec and p != "I" else -1e300)
                high.append(max(spec.high, value) if spec and p != "I" else 1e300)
            index = "g"
            text = self.table(f"START_{name}", base, index, "" if p == "I" else f"{name} in each group")
            if any(spread):
                text += f" + {self.table(f'SPREAD_{name}', spread, index, 'and how much it differs between neurons (standard deviation)')} * normal()"
                if p != "I":
                    text = f"min(max({text}, {self.table(f'LOW_{name}', low, index)}), {self.table(f'HIGH_{name}', high, index)})"
            rows[name] = text
            lists = {g.first: g.each[p] for g in plan.groups if p in g.each}
            if lists:
                values = [0.0] * plan.neurons
                for first, given in lists.items():
                    values[first:first + len(given)] = [float(v) for v in given]
                self.head("", f"# {name} of every neuron", *f"EACH_{name} = {_list(values)}".split("\n"))
                rows[name] = f"EACH_{name}[i]" if len(lists) == len(plan.groups) else f"EACH_{name}[i] if {' or '.join(f'g == {k}' for k, g in enumerate(plan.groups) if p in g.each)} else {text}"
        same = {name: len(set(values)) == 1 and name not in per_neuron for name, values in states.items()}
        for name, values in states.items():
            b(f"all_{name} = [{number(values[0]) if same[name] else '0.0'}] * N")
        for name in varied.values():
            b(f"each_{name} = [0.0] * N")
        if many:
            b("group = [0] * N")
        scatter = [g.scatter for g in plan.groups]
        needs_loop = bool(varied) or many or any(scatter) or not all(same.values()) or clever
        if needs_loop:
            with b.when(many, "for g in range(GROUPS):"), b.under("for i in range(FIRST[g], FIRST[g + 1]):" if many else "for i in range(N):"):
                if many:
                    b("group[i] = g")
                for name, text in rows.items():
                    b(f"each_{name}[i] = {text}")
                for name, values in states.items():
                    if name in per_neuron:
                        self.head("", *f"BEGIN_{name} = {_list(per_neuron[name])}".split("\n"))
                        b(f"all_{name}[i] = BEGIN_{name}[i]")
                    elif not same[name]:
                        b(f"all_{name}[i] = {self.table(f'BEGIN_{name}', values, 'g', f'where {name} starts')}")
                for g_index, name, text in clever:
                    with b.when(many, f"if g == {g_index}:"):
                        b(f"all_{name}[i] = {text}")
                if any(scatter):
                    b(f"all_v[i] = all_v[i] + {self.table('SCATTER', scatter, 'g', 'mV, so that not all neurons start alike')} * chance()")
        if any(k.cell.definition.refractory for k in plan.kinds):
            b("hold = [0.0] * N  # how much of its pause after a spike is left")
        if any(k.cell.definition.level is not None and not k.cell.resets for k in plan.kinds):
            b("armed = [True] * N  # whether it can fire again")
        room = "N + INPUTS" if plan.inputs else "N"
        b(f"spiking = [0] * ({room})" if plan.inputs else "spiking = [0] * N", f"moment = [0.0] * ({room})" if plan.inputs else "moment = [0.0] * N")

    def _junctions(self) -> None:
        """Gap junctions: which two neurons, and how strong."""
        plan, b = self.plan, self.body
        if not plan.gaps:
            return
        a, z, strength = (np.concatenate([g[k] for g in plan.gaps]) for k in (1, 2, 3))
        self.head("", f"# Gap junctions, where current flows between two neurons all the time: {'; '.join(label(g[0]) for g in plan.gaps)[:600]}", f"GAPS = {a.size}")
        self.gap = [self.table("GAP_A", [int(x) for x in a], "s", "one neuron of each junction"), self.table("GAP_B", [int(x) for x in z], "s", "and the other"),
                    self.table("GAP", [float(x) for x in strength], "s", "how strong")]
        b("", "# The voltages one step before, carried half a step ahead, and the current through the junctions", "before = [0.0] * N", "ahead = [0.0] * N", "through = [0.0] * N")
        with b.under("for i in range(N):"):
            b("before[i] = all_v[i]")

    def _wiring(self) -> None:
        plan, h, b = self.plan, self.head, self.body
        self.depth = 0
        if not plan.receptors:
            return
        dt = plan.dt
        ways = plan.ways
        longest = 1
        for w in ways:
            late = max(1, int(round(w.row["delay"] / dt)))
            if w.row["delay_spread"]:
                late = max(late, int(round((w.row["delay"] + 5.0 * w.row["delay_spread"]) / dt)))
            longest = max(longest, late)
        self.depth = longest + 1
        self.kick = [r["kind"] == "kick" for r in plan.receptors]
        self.r = "r" if len(plan.receptors) > 1 else "0"
        many = len(plan.receptors) > 1
        h("", f"# What synapses do to the neuron they reach{', one column each' if many else ''}")
        if many:
            h(f"RECEPTORS = {len(plan.receptors)}")
        h(f"DEPTH = {self.depth}  # steps to look ahead: the longest delay")
        rs = plan.receptors
        self.R: Dict[str, str] = {}
        if any(self.kick) and not all(self.kick):
            self.R["KICK"] = self.table("KICK", [int(x) for x in self.kick], "r", "1: moves the voltage at once")
        if not all(self.kick):
            self.R["DECAY"] = self.table("DECAY", [r["decay"] if not x else 1.0 for r, x in zip(rs, self.kick)], "r", "ms until a third is left")
            self.rises = any(r["rise"] and not x for r, x in zip(rs, self.kick))
            if self.rises:
                self.R["RISE"] = self.table("RISE", [r["rise"] if not x else 0.0 for r, x in zip(rs, self.kick)], "r", "ms to open; 0 is at once")
            self.flows = [r["kind"] == "current" for r in rs]
            if any(self.flows) and not all(f or x for f, x in zip(self.flows, self.kick)):
                self.R["CURRENT"] = self.table("CURRENT", [int(x) for x in self.flows], "r", "1: a current, whatever the voltage is")
            if not all(f or x for f, x in zip(self.flows, self.kick)):
                self.R["REVERSAL"] = self.table("REVERSAL", [r["reversal"] if not (x or f) else 0.0 for r, x, f in zip(rs, self.kick, self.flows)], "r", "mV, where the current turns round")
            if any(r["magnesium"] and not x for r, x in zip(rs, self.kick)):
                self.R["MAGNESIUM"] = self.table("MAGNESIUM", [r["magnesium"] if not x else 0.0 for r, x in zip(rs, self.kick)], "r", "mM, blocks the channel at rest")
        places = "RECEPTORS * DEPTH * N" if many else "DEPTH * N"
        spots = "RECEPTORS * N" if many else "N"
        b("", "# What is on its way to every neuron, for the next DEPTH steps", f"arriving = [0.0] * ({places})")
        if not all(self.kick):
            b(f"slow = [0.0] * ({spots})  # how open the synapses are now")
            if self.rises:
                b(f"fast = [0.0] * ({spots})")
            room = "RECEPTORS" if many else "1"
            b(f"fade = [0.0] * {room}", f"mean = [0.0] * {room}  # average over one step, not the value at its start")
            if self.rises:
                b(f"fade_fast = [0.0] * {room}", f"mean_fast = [0.0] * {room}", f"peak = [1.0] * {room}")
            with b.when(many, "for r in range(RECEPTORS):"):
                r, decay = self.r, self.R["DECAY"]
                b(f"fade[{r}] = exp(-DT / {decay})", f"mean[{r}] = (1.0 - fade[{r}]) * {decay} / DT")
                if self.rises:
                    rise = self.R["RISE"]
                    with b.when(any(not x["rise"] for x in rs), f"if {rise} > 0.0:"):
                        b(f"fade_fast[{r}] = exp(-DT / {rise})", f"mean_fast[{r}] = (1.0 - fade_fast[{r}]) * {rise} / DT",
                          f"top = log({decay} / {rise}) * {decay} * {rise} / ({decay} - {rise})", f"peak[{r}] = 1.0 / (exp(-top / {decay}) - exp(-top / {rise}))")
        if ways:
            self._synapses()

    def _synapses(self) -> None:
        plan, h, b = self.plan, self.head, self.body
        ways, dt = plan.ways, plan.dt
        rows = [w.row for w in ways]
        many = len(ways) > 1
        self.many_ways = many
        h("", f"# The connections{', one column each: ' + '; '.join(label(w.name) for w in ways)[:600] if many else ': ' + label(ways[0].name)}")
        if many:
            h(f"PATHS = {len(ways)}")
        seats = np.concatenate([[0], np.cumsum([w.senders for w in ways])])
        h(f"SEATS = {int(seats[-1])}  # senders, counted once for every connection they take part in")
        P = self.P = {}
        P["FROM"] = self.table("FROM", [w.source for w in ways], "p", "the first sender")
        P["SENDERS"] = self.table("SENDERS", [w.senders for w in ways], "p")
        P["TO"] = self.table("TO", [w.target for w in ways], "p", "the first listener")
        P["LISTENERS"] = self.table("LISTENERS", [w.listeners for w in ways], "p")
        P["SEAT"] = self.table("SEAT", [int(x) for x in seats[:-1]], "p") if many else "0"
        if len(plan.receptors) > 1:
            P["RECEPTOR"] = self.table("RECEPTOR", [w.receptor for w in ways], "p", "which column of the synapses above")
        P["WEIGHT"] = self.table("WEIGHT", [float(r["weight"]) for r in rows], "p")
        P["DELAY"] = self.table("DELAY", [max(1, int(round(r["delay"] / dt))) for r in rows], "p", "in steps")
        code = {"all": 0, "random": 1, "one-to-one": 2}
        patterns = [4 if w.pairs is not None else 3 if "each" in w.row else code[w.row["pattern"]] for w in ways]
        meaning = {0: "0 all", 1: "1 by chance", 2: "2 one to one", 3: "3 a fixed number of inputs", 4: "4 one by one, from the list"}
        P["PATTERN"] = self.table("PATTERN", patterns, "p", "who meets whom: " + ", ".join(meaning[x] for x in sorted(set(patterns)))) if len(set(patterns)) > 1 else ""
        if 1 in patterns:
            P["CHANCE"] = self.table("CHANCE", [float(r.get("chance", 1.0)) for r in rows], "p")
        if 3 in patterns:
            P["EACH"] = self.table("EACH", [int(r.get("each", 0)) for r in rows], "p", "inputs of every neuron")
        nears = [float(w.row.get("near") or 0.0) if w.pairs is None else 0.0 for w in ways]
        if any(nears):
            P["NEAR"] = self.table("NEAR", nears, "p", "how far connections reach, as a share of the ring; 0 is everywhere")
        self._some(seats)
        if 4 in patterns:
            self._list_of_pairs(seats)
        if any(r["spread"] for r in rows):
            P["WEIGHT_SPREAD"] = self.table("WEIGHT_SPREAD", [float(r["spread"]) for r in rows], "p")
        self.late = any(r["delay_spread"] for r in rows)
        if self.late:
            P["DELAY_MS"] = self.table("DELAY_MS", [float(r["delay"]) for r in rows], "p")
            P["DELAY_SPREAD"] = self.table("DELAY_SPREAD", [float(r["delay_spread"]) for r in rows], "p", "ms")
        self.learns = [r.get("learn") for r in rows]
        tops = [float(x["max"]) if x else 0.0 for x in self.learns]
        self.tires = any(r.get("fatigue") for r in rows)
        self.fills = any(r["saturates"] for r in rows)
        if self.tires:
            f = [r.get("fatigue") or {} for r in rows]
            P["USE"] = self.table("USE", [float(x.get("use", 0.0)) for x in f], "p", "share of its transmitter that a spike uses" + ("; 0 never tires" if not all(f) else ""))
            P["RECOVER"] = self.table("RECOVER", [float(x.get("recover", 0.0)) for x in f], "p", "ms to recover")
            P["HELPED"] = self.table("HELPED", [float(x.get("facilitate", 0.0)) for x in f], "p", "ms that a spike helps the next ones")
        if self.fills:
            P["FILLS"] = self.table("FILLS", [float(r["saturates"]) for r in rows], "p", "share of the closed receptors that a spike opens")
            P["CLOSES"] = self.table("CLOSES", [float(r["decay"]) for r in rows], "p")
        if any(tops):
            P["MOST"] = self.table("MOST", tops, "p", "the strongest a synapse can become" + ("; 0 does not learn" if not all(tops) else ""))
        same = [w.same for w in ways]
        # The wiring itself
        b("", "# The wiring: the synapses of a sender are numbers first[seat] to first[seat + 1]", "first = [0] * (SEATS + 1)", "target = []  # int", "weight = []  # float")
        if self.late:
            b("late = []  # int")
        b("made = 0")
        near_all = any(n and p == 0 for n, p in zip(nears, patterns))
        pattern = P["PATTERN"]

        def only(code_: int, more: str = "") -> str:
            return " and ".join(x for x in ([f"{pattern} == {code_}"] if pattern else []) + ([more] if more else []))

        def keep() -> None:
            """Write this connection down."""
            if any(r["spread"] for r in rows):
                b(f"w_now = w_now + {P['WEIGHT_SPREAD']} * normal()", f"w_now = max(w_now, 0.0) if {P['WEIGHT']} >= 0.0 else min(w_now, 0.0)")
            if any(tops):
                with b.when(not all(tops), f"if {P['MOST']} > 0.0:"):
                    b(f"w_now = min(max(w_now, 0.0), {P['MOST']})")
            b("target.append(j)", "weight.append(w_now)")
            if self.late:
                b(f"steps = ({P['DELAY_MS']} + {P['DELAY_SPREAD']} * normal()) / DT + 0.5", "late.append(int(min(max(steps, 1.0), float(DEPTH - 1))))")
            b("made = made + 1")

        if 3 in patterns:
            b("taken = [0] * N  # inputs that a neuron has so far")
        if 4 in patterns:
            b("pair = 0  # the next one of the list")
        with b.when(many, "for p in range(PATHS):"):
            if 3 in patterns:
                with b.under("for j in range(N):"):
                    b("taken[j] = 0")
            with b.under(f"for x in range({P['SENDERS']}):"):
                if 4 in patterns:
                    with b.when(any(p != 4 for p in patterns), f"if {pattern} == 4:"), b.under(f"while PAIR_SEAT[pair] == {self._seat('x')}:"):
                        b(f"j = {P['TO']} + {P['PAIR_TO']}", f"w_now = {P['WEIGHT']} * {P['PAIR_TIMES']}")
                        keep()
                        b("pair = pair + 1")
                if any(p != 4 for p in patterns):
                    if any(same):
                        b(f"i = {P['FROM']} + x")
                    with b.when(4 in patterns or "SENDS" in P, "if " + " and ".join([*([f"{pattern} != 4"] if 4 in patterns else []), *([f"{P['SENDS']} == 1"] if "SENDS" in P else [])]) + ":"), \
                            b.under(f"for y in range({P['LISTENERS']}):"):
                        b(f"j = {P['TO']} + y", f"w_now = {P['WEIGHT']}")
                        if "HEARS" in P:
                            with b.under(f"if {P['HEARS']} == 0:"):
                                b("continue  # this listener takes no part")

                        if any(same) and not all(p == 2 for p in patterns):
                            with b.under("if i == j" + (f" and {pattern} != 2" if 2 in patterns else "") + ":"):
                                b("continue  # never to itself")
                        if any(nears):
                            reach = P["NEAR"]
                            if not all(nears):
                                b("shape = 1.0")
                            with b.when(not all(nears), f"if {reach} > 0.0:"):
                                b(f"away = abs((float(x) + 0.5) / float({P['SENDERS']}) - (float(y) + 0.5) / float({P['LISTENERS']}))", "away = min(away, 1.0 - away)  # the group is a ring",
                                  f"shape = exp(-0.5 * (away / {reach}) * (away / {reach}))")
                        if near_all:
                            with b.when(only(0), f"if {only(0)}:"):
                                with b.under("if shape <= 0.001:"):
                                    b("continue")
                                b("w_now = w_now * shape")
                        if 1 in patterns:
                            with b.when(only(1), f"if {only(1)}:"), b.under(f"if chance() >= {P['CHANCE']}" + (" * shape" if any(nears) else "") + ":"):
                                b("continue")
                        if 2 in patterns:
                            with b.under(f"if {only(2, 'x != y')}:"):
                                b("continue")
                        if 3 in patterns:
                            with b.when(only(3), f"if {only(3)}:"):
                                b(f"left = float({P['SENDERS']} - x)")
                                if any(same):
                                    with b.under("if j > i" + (f" and {P['FROM']} == {P['TO']}" if not all(same) else "") + ":"):
                                        b("left = left - 1.0")
                                with b.under(f"if chance() * left >= float({P['EACH']} - taken[y]):"):
                                    b("continue")
                                b("taken[y] = taken[y] + 1")
                        keep()
                b(f"first[{self._seat('x')} + 1] = made")
        if self.tires:
            b("", "# How much transmitter each sender has left, how ready it is to let go of it, and when it last did", "spare = [1.0] * SEATS", "ready = [0.0] * SEATS", "used_at = [-1.0e9] * SEATS")
        if self.fills:
            b("bound = [0.0] * SEATS  # receptors that are open already", "bound_at = [-1.0e9] * SEATS")
        if any(self.learns):
            self._learning_tables()

    def _some(self, seats: np.ndarray) -> None:
        """Marks for the neurons that take part, where a path that goes by chance is meant for some of them only."""
        ways, P = self.plan.ways, self.P
        for key, chosen, sizes, about in (("SENDS", [w.senders_only for w in ways], [w.senders for w in ways], "1: this sender takes part"),
                                          ("HEARS", [w.listeners_only for w in ways], [w.listeners for w in ways], "1: this listener takes part")):
            if not any(x is not None for x in chosen):
                continue
            marks = np.concatenate([np.ones(n, dtype=int) if x is None else np.isin(np.arange(n), x).astype(int) for x, n in zip(chosen, sizes)])
            if key == "SENDS":
                P[key] = self.table(key, [int(x) for x in marks], self._seat("x"), about)
            else:
                at = np.concatenate([[0], np.cumsum(sizes)])[:-1]
                before = self.table("HEARS_FROM", [int(x) for x in at], "p") + " + " if len(ways) > 1 else ""
                P[key] = self.table(key, [int(x) for x in marks], f"{before}y", about)

    def _list_of_pairs(self, seats: np.ndarray) -> None:
        """Measured connections, sorted by sender."""
        given = [(int(seats[k]), w.pairs) for k, w in enumerate(self.plan.ways) if w.pairs is not None]
        self.head("", "# The connections of the list, sorted by sender. The last sender is only a mark: nobody has that number")
        self.head(*f"PAIR_SEAT = {_list([*np.concatenate([at + i for at, (i, _, _) in given]).tolist(), int(seats[-1])])}".split("\n"))
        self.P["PAIR_TO"] = self.table("PAIR_TO", np.concatenate([j for _, (_, j, _) in given]).tolist() or [0], "pair")
        self.P["PAIR_TIMES"] = self.table("PAIR_TIMES", [float(x) for x in np.concatenate([n for _, (_, _, n) in given])] or [1.0], "pair", "how many synapses join them")

    def _seat(self, sender: str) -> str:
        return f"{self.P['SEAT']} + {sender}" if self.many_ways else sender

    def _learning_tables(self) -> None:
        plan, b, P = self.plan, self.body, self.P
        rules = [0 if not x else 1 if x["rule"] == "stdp" else 2 for x in self.learns]
        self.rules = rules
        self.head("", "# How synapses learn from the timing of spikes")
        P["RULE"] = self.table("RULE", rules, "p", "0 not at all, 1 spike timing, 2 keeps the listener at a set rate") if len(set(rules)) > 1 else ""
        some = [x or {} for x in self.learns]
        dt = plan.dt
        P["TAU_PRE"] = self.table("TAU_PRE", [float(x.get("tau_up", x.get("tau", 1.0))) for x in some], "p", "ms that a sender's spike is remembered")
        P["TAU_POST"] = self.table("TAU_POST", [float(x.get("tau_down", x.get("tau", 1.0))) for x in some], "p", "ms that a listener's spike is remembered")
        if 1 in rules:
            P["UP"] = self.table("UP", [float(x.get("up", 0.0)) for x in some], "p")
            P["DOWN"] = self.table("DOWN", [float(x.get("down", 0.0)) for x in some], "p")
            soft = [int(bool(x.get("soft"))) for x in some]
            P["SOFT"] = self.table("SOFT", soft, "p", "1: small steps near the limits") if len({s for s, r in zip(soft, rules) if r == 1}) > 1 else ""
            self.soft = any(soft)
        if 2 in rules:
            P["SPEED"] = self.table("SPEED", [float(x.get("speed", 0.0)) for x in some], "p")
            P["GOAL"] = self.table("GOAL", [2.0 * float(x.get("target", 0.0)) * float(x.get("tau", 0.0)) / 1000.0 for x in some], "p", "what the memory of the listener should be")
        posts = np.concatenate([[0], np.cumsum([w.listeners if r else 0 for w, r in zip(plan.ways, rules)])])
        self.head(f"POSTS = {int(posts[-1])}  # listeners of the synapses that learn")
        P["POST"] = self.table("POST", [int(x) for x in posts[:-1]], "p") if self.many_ways else "0"
        b("", "# Learning: what is on its way, the memory of recent spikes, and the synapses that reach each listener", "waiting = [False] * (DEPTH * SEATS)",
          "pre = [0.0] * SEATS", "pre_at = [0] * SEATS", "post = [0.0] * POSTS", "post_at = [0] * POSTS", "sender_of = [0] * made", "into_first = [0] * (POSTS + 1)", "into = [0] * made")
        del dt
        with b.when(self.many_ways, "for p in range(PATHS):"), b.when(P["RULE"], f"if {P['RULE']} > 0:"):
            with b.under(f"for x in range({P['SENDERS']}):"), b.under(f"for s in range(first[{self._seat('x')}], first[{self._seat('x')} + 1]):"):
                b(f"sender_of[s] = {self._seat('x')}", f"spot = {self._post('target[s]')} + 1", "into_first[spot] = into_first[spot] + 1")
        with b.under("for j in range(POSTS):"):
            b("into_first[j + 1] = into_first[j + 1] + into_first[j]")
        b("filled = [0] * POSTS")
        with b.when(self.many_ways, "for p in range(PATHS):"), b.when(P["RULE"], f"if {P['RULE']} > 0:"):
            with b.under(f"for s in range(first[{P['SEAT']}], first[{P['SEAT']} + {P['SENDERS']}]):"):
                b(f"spot = {self._post('target[s]')}", "into[into_first[spot] + filled[spot]] = s", "filled[spot] = filled[spot] + 1")

    def _post(self, listener: str) -> str:
        return f"{self.P['POST']} + {listener} - {self.P['TO']}" if self.many_ways else f"{listener} - {self.P['TO']}"

    # -- one step in time ---------------------------------------------------------------------------

    def _ring(self, slot: str, neuron: str, receptor: str) -> str:
        return f"arriving[({receptor} * DEPTH + {slot}) * N + {neuron}]" if len(self.plan.receptors) > 1 else f"arriving[{slot} * N + {neuron}]"

    def _rain(self) -> None:
        plan, b = self.plan, self.body
        for k, (row, g, r) in enumerate(plan.rain, 1):
            group = plan.groups[g]
            if k == 1:
                b("", "# Random input from outside")
            factor = f" * {self.profiles[id(row)]}(t)" if id(row) in self.profiles else ""
            on = self._while(row)
            some = [group.first + n - 1 for n in (row.get("only") or {}).get(group.name, [])]
            who = f"for i in range({f'{group.first}, {group.first + group.count}' if self.many_groups else 'N'}):"
            if some:
                who = f"for x in range({len(some)}):"
                spot = self.table(f"RAIN_{k}", some, "x", "the neurons that get it")
            with b.when(on, f"if {on}:"), b.under(who):
                if some:
                    b(f"i = {spot}")
                place = self._ring("slot", "i", str(r))
                b(f"{place} = {place} + {number(row['weight'])} * arrivals({number(row['rate'])} * DT / 1000.0{factor})")

    def _strength(self) -> None:
        """How strongly the synapses of this sender act now."""
        P, b = self.P, self.body
        b("strength = 1.0")
        if self.tires:
            all_ = all(w.row.get("fatigue") for w in self.plan.ways)
            with b.when(not all_, f"if {P['USE']} > 0.0:"):
                b("since = t - used_at[seat]", "full = 1.0", "eager = 0.0")
                recover = [float((w.row.get("fatigue") or {}).get("recover", 0.0)) for w in self.plan.ways if w.row.get("fatigue")]
                helped = [float((w.row.get("fatigue") or {}).get("facilitate", 0.0)) for w in self.plan.ways if w.row.get("fatigue")]
                if any(recover):
                    with b.when(not all(recover), f"if {P['RECOVER']} > 0.0:"):
                        b(f"full = 1.0 - (1.0 - spare[seat]) * exp(-since / {P['RECOVER']})")
                if any(helped):
                    with b.when(not all(helped), f"if {P['HELPED']} > 0.0:"):
                        b(f"eager = ready[seat] * exp(-since / {P['HELPED']})")
                b(f"eager = eager + {P['USE']} * (1.0 - eager)", "strength = eager * full", "spare[seat] = full - strength", "ready[seat] = eager", "used_at[seat] = t")
        if self.fills:
            all_ = all(w.row["saturates"] for w in self.plan.ways)
            with b.when(not all_, f"if {P['FILLS']} > 0.0:"):
                b(f"still = bound[seat] * exp(-(t - bound_at[seat]) / {P['CLOSES']})", f"gain = {P['FILLS']} * (1.0 - still)", "bound[seat] = still + gain", "bound_at[seat] = t",
                  "strength = strength * gain")

    def _deliver(self, slot: str) -> None:
        P, b = self.P, self.body
        amount = "strength * weight[s]" if self.tires or self.fills else "weight[s]"
        place = self._ring(slot, "target[s]", P.get("RECEPTOR", "0"))
        b(f"spot = {place[len('arriving['):-1]}", f"arriving[spot] = arriving[spot] + {amount}")

    def _learn_arrivals(self) -> None:
        plan, b = self.plan, self.body
        if not plan.ways or not any(self.learns):
            return
        P = self.P
        b("", "# Spikes that reach learning synapses now: they act, and the synapses change")
        with b.when(self.many_ways, "for p in range(PATHS):"), b.when(P["RULE"], f"if {P['RULE']} > 0:"), b.under(f"for x in range({P['SENDERS']}):"):
            b(f"seat = {self._seat('x')}")
            with b.under("if waiting[slot * SEATS + seat]:"):
                b("waiting[slot * SEATS + seat] = False")
                if self.tires or self.fills:
                    self._strength()
                with b.under("for s in range(first[seat], first[seat + 1]):"):
                    self._deliver("slot")
                    b(f"j = {self._post('target[s]')}", f"memory = post[j] * exp(-float(k - post_at[j]) * DT / {P['TAU_POST']})")
                    if 1 in self.rules:
                        with b.when(2 in self.rules, f"if {P['RULE']} == 1:"):
                            room = f"(weight[s] if {P['SOFT']} == 1 else {P['MOST']})" if P["SOFT"] else "weight[s]" if self.soft else P["MOST"]
                            b(f"weight[s] = weight[s] - {P['DOWN']} * memory * {room}")
                    if 2 in self.rules:
                        with b.when(1 in self.rules, f"if {P['RULE']} == 2:"):
                            b(f"weight[s] = weight[s] + {P['SPEED']} * (memory - {P['GOAL']})")
                    b(f"weight[s] = min(max(weight[s], 0.0), {P['MOST']})")
                b(f"pre[seat] = pre[seat] * exp(-float(k - pre_at[seat]) * DT / {P['TAU_PRE']}) + 1.0", "pre_at[seat] = k")

    def _cell(self) -> None:
        """What one neuron does in one step."""
        plan, b = self.plan, self.body
        states = list(dict.fromkeys(k.names[s] for k in plan.kinds for s in k.cell.states))
        shared = [s for s in states if all(s in [k.names[x] for x in k.cell.states] for k in plan.kinds)]
        b(*[f"{s} = all_{s}[i]" for s in shared])
        # The current
        values = {k.fixed.get("I") for k in plan.kinds}
        if "I" in [p for k in plan.kinds for p in k.varied] or len(values) > 1:
            current = "each_I[i]"
        else:
            steady = values.pop() or 0.0
            current = "0.0"
            if steady:
                self.head("", f"I_STEADY = {number(steady)}  # the current that is always there")
                current = "I_STEADY"
        if plan.shaped is not None:
            current = f"{current} * level" if current != "0.0" else current
        b(f"I = {current}")
        if plan.gaps:
            b("I = I + through[i]")
        if plan.receptors:
            self._receive()
        for n, (_, _, reach) in enumerate(plan.pushes, 1):
            whole = reach == [(0, plan.neurons)]
            if len(reach) > 12:
                marks = np.zeros(plan.neurons, dtype=int)
                for a, z in reach:
                    marks[a:z] = 1
                with b.under(f"if {self.table(f'PUSHED_{n}', [int(x) for x in marks], 'i', '1: this neuron gets the current')} == 1:"):
                    b(f"I = I + push_{n}")
                continue
            test = " or ".join(f"i == {a}" if b_ == a + 1 else f"(i >= {a} and i < {b_})" if len(reach) > 1 and a else f"i < {b_}" if not a else f"i >= {a} and i < {b_}" for a, b_ in reach)
            with b.when(not whole, f"if {test}:"):
                b(f"I = I + push_{n}")
        noise = [g.noise for g in plan.groups]
        if any(noise):
            text = self.table("NOISE", noise, "g", "standard deviation of the current over 1 ms")
            with b.when(not all(noise), f"if {text} > 0.0:"):
                b(f"I = I + {text} / sqrt(DT) * normal()")
        b("part = 0.0  # when in this step it fires; 0 is not at all")
        for n, kind in enumerate(plan.kinds):
            with b.when(self.many_kinds, f"if KIND[g] == {n}:"):
                self._advance(kind, [s for s in kind.cell.states if kind.names[s] not in shared])
        with b.under("if part > 0.0:"):
            b("spiking[many] = i", "moment[many] = part", "many = many + 1")

    def _receive(self) -> None:
        plan, b, R, r = self.plan, self.body, self.R, self.r
        many = len(plan.receptors) > 1
        with b.when(many, "for r in range(RECEPTORS):"):
            place = self._ring("slot", "i", "r")
            seat = "r * N + i" if many else "i"
            b(f"spot = {place[len('arriving['):-1]}", "came = arriving[spot]", "arriving[spot] = 0.0")

            def kick() -> None:
                paused = [k.cell.definition.refractory is not None for k in plan.kinds]
                with b.when(any(paused), "if hold[i] <= 0.0:"):
                    b("v = v + came")

            def flow() -> None:
                if many:
                    b(f"seat = {seat}")
                s = "seat" if many else "i"
                b(f"slow[{s}] = slow[{s}] + came")
                if self.rises:
                    b(f"fast[{s}] = fast[{s}] + came")
                deaf = [g.deaf and plan.kinds[g.kind].cell.definition.refractory is not None for g in plan.groups]
                if any(deaf):
                    text = self.table("DEAF", [int(x) for x in deaf], "g", "1: what arrives in the pause after a spike is lost")
                    with b.under(f"if hold[i] > 0.0{'' if all(deaf) else f' and {text} == 1'}:"):
                        b(f"slow[{s}] = 0.0", *([f"fast[{s}] = 0.0"] if self.rises else []))
                if self.rises:
                    b(f"push = (slow[{s}] * mean[{r}] - fast[{s}] * mean_fast[{r}]) * peak[{r}]", f"fast[{s}] = fast[{s}] * fade_fast[{r}]")
                else:
                    b(f"push = slow[{s}] * mean[{r}]")
                b(f"slow[{s}] = slow[{s}] * fade[{r}]")
                if "REVERSAL" in R:
                    with b.when("CURRENT" in R, f"if {R.get('CURRENT')} == 0:"):
                        if "MAGNESIUM" in R:
                            b(f"push = push / (1.0 + {R['MAGNESIUM']} / 3.57 * exp(min(max(-0.062 * v, -50.0), 50.0)))  # Jahr and Stevens 1990")
                        b(f"push = push * ({R['REVERSAL']} - v)")
                b("I = I + push")

            if "KICK" in R:
                with b.under(f"if {R['KICK']} == 1:"):
                    kick()
                with b.under("else:"):
                    flow()
            elif all(self.kick):
                kick()
            else:
                flow()

    def _advance(self, kind: _Kind, own: Sequence[str]) -> None:
        b, d, cell = self.body, kind.cell.definition, kind.cell
        states = [kind.names[s] for s in cell.states]
        b(*[f"{kind.names[s]} = all_{kind.names[s]}[i]" for s in own])
        extra = [kind.names[p] for p in kind.varied if p != "I"]
        b(*[f"{p} = each_{p}[i]" for p in extra])
        v = kind.names["v"]
        moving = d.level is not None and self._moves(kind, d.level)
        given = [*states, "I", *self._numbers(kind)]
        news = ", ".join(f"{s}_new" for s in states)
        if d.level is not None:
            b(f"line = {self._line(kind)}")
        more = []
        if d.refractory is not None:
            b("share = 1.0")
            with b.under("if hold[i] > 0.0:"):
                b("share = max(1.0 - hold[i] / DT, 0.0)", "hold[i] = max(hold[i] - DT, 0.0)")
            more.append("share")
        if cell.resets:
            more.append("line")
        b(f"{news} = step{kind.tail}({', '.join([*given, 'DT', *more])})")
        if d.level is not None:
            above = "line"
            if moving:
                b(f"line_new = {self._line(kind, new=True)}")
                above = "line_new"
            if cell.resets:
                with b.under(f"if not {v}_new < {above}:"):
                    b("# It fired within this step. Where the line was crossed, it is reset and lives the rest of the step.")
                    b(f"rise = ({v}_new - {above}) - ({v} - line)", "part = 1.0")
                    with b.under("if rise > 0.0 and rise < 1.0e300:"):
                        b(f"part = min(max((line - {v}) / rise, 1.0e-9), 1.0)")
                    changed = [n for n, _ in d.reset]
                    for s in cell.states:
                        x = kind.names[s]
                        if s != "v":
                            b(f"{x} = {x} + part * ({x}_new - {x})")
                    first = next((f for n, f in d.reset if n == "v"), None)
                    needs = set().union(*[kind.used([f]) for _, f in d.reset])
                    if "v" in needs or first is None:
                        b(f"{v} = line")
                    b(*self._formulas(kind, [f for _, f in d.reset]))
                    b(*[f"{kind.names[n]} = {say(f, kind.names)}" for n, f in d.reset])
                    b("left = (1.0 - part) * DT")
                    tail = []
                    if d.refractory is not None:
                        b(f"pause = {say(d.refractory, kind.names)}", "hold[i] = max(pause - left, 0.0)", "share = min(max(1.0 - pause / max(left, 1.0e-12), 0.0), 1.0)")
                        tail.append("share")
                    b(f"{news} = step{kind.tail}({', '.join([*given, 'left', *tail, 'line'])})", f"{v}_new = min({v}_new, line - 1.0e-9)  # one spike in a step at most")
                    if self.plan.gaps:
                        b(f"before[i] = {v}_new  # no trend across the jump of a reset")
                    del changed
            else:
                with b.under("if armed[i]:"):
                    with b.under(f"if {v} < line and {v}_new >= {above}:"):
                        b("armed[i] = False", f"rise = ({v}_new - {above}) - ({v} - line)", f"part = min(max((line - {v}) / rise, 1.0e-9), 1.0)")
                fresh = {**kind.names, **{s: kind.names[s] + "_new" for s in cell.states}}
                if d.rearm is None:
                    with b.under(f"elif {v}_new < {above}:"):
                        b("armed[i] = True")
                elif self._simple(kind, d.rearm):
                    with b.under(f"elif {say(d.rearm, fresh)}:"):
                        b("armed[i] = True")
                else:
                    with b.under("else:"):
                        lines = [f"{kind.names[n]} = {say(f, fresh)}" for n, f in needed([d.rearm], d.equations.helpers)]
                        b(*lines)
                        with b.under(f"if {say(d.rearm, fresh)}:"):
                            b("armed[i] = True")
        b(*[f"all_{s}[i] = {s}_new" for s in states])

    @staticmethod
    def _simple(kind: _Kind, formula: Formula) -> bool:
        return not formula.names & {h for h, _ in kind.cell.definition.equations.helpers}

    def _senders(self) -> None:
        """Cells that only send."""
        plan, b = self.plan, self.body
        listed: List[Tuple[float, int]] = []
        for n, (name, row, first) in enumerate(plan.inputs, 1):
            if "times" in row:
                stop = plan.duration if row["stop"] is None else min(row["stop"], plan.duration)
                listed += [(t + row["start"], first + i) for i, times in enumerate(row["times"]) for t in times if t + row["start"] < stop]
                continue
            b("", f"# {label(name)}: {row['count']} cell{'s' if row['count'] > 1 else ''} that fire at random")
            rate = f"{number(row['rate'])} * DT / 1000.0"
            if row.get("profile"):
                rate += f" * {self.profiles[id(row)]}(t)"
            if row.get("wave"):
                rate += f" * (1.0 + {number(row['wave']['depth'])} * sin({number(2 * math.pi * row['wave']['frequency'] / 1000.0)} * t))"
            on = self._while(row)
            with b.when(on, f"if {on}:"):
                b(f"odds_{n} = 1.0 - exp(-{rate})")
                with b.under(f"for i in range({first}, {first + row['count']}):"), b.under(f"if chance() < odds_{n}:"):
                    b("spiking[many] = i", "moment[many] = chance()", "many = many + 1")
        if listed:
            listed.sort(key=lambda x: (math.floor(x[0] / plan.dt), x[1], x[0]))
            self.head("", "# Spikes that come from a list: when, and which cell", *f"LIST_TIME = {_list([t for t, _ in listed])}".split("\n"), *f"LIST_CELL = {_list([i for _, i in listed])}".split("\n"))
            b("", "# Spikes from the list")
            with b.under(f"while listed < {len(listed)}:"):
                with b.under("if LIST_TIME[listed] / DT >= float(k + 1):"):
                    b("break")
                b("spiking[many] = LIST_CELL[listed]", "moment[many] = LIST_TIME[listed] / DT - float(k)", "many = many + 1", "listed = listed + 1")
        self.has_list = bool(listed)

    def _spikes(self) -> None:
        plan, b = self.plan, self.body
        b("", "# Every spike of this step: write it down" + (", and send it on" if plan.ways else ""))
        with b.under("for q in range(many):"):
            b("i = spiking[q]", "when = (float(k) + moment[q]) * DT", 'spikes.write(f"{when:.4f},{i}\\n")')
            self._compare()
            if plan.ways:
                if any(self.learns):
                    self._learn_firing()
                self._send()

    def _learn_firing(self) -> None:
        b, P, plan = self.body, self.P, self.plan
        with b.when(plan.inputs, "if i < N:"), b.when(self.many_ways, "for p in range(PATHS):"):
            inside = f"i >= {P['TO']} and i < {P['TO']} + {P['LISTENERS']}"
            with b.when(self.many_ways or len(plan.groups) > 1, f"if {P['RULE'] + ' > 0 and ' if P['RULE'] else ''}{inside}:"):
                b(f"j = {self._post('i')}")
                with b.under("for x in range(into_first[j], into_first[j + 1]):"):
                    b("s = into[x]", "seat = sender_of[s]", f"memory = pre[seat] * exp(-float(k - pre_at[seat]) * DT / {P['TAU_PRE']})")
                    if 1 in self.rules:
                        with b.when(2 in self.rules, f"if {P['RULE']} == 1:"):
                            far = f"({P['MOST']} - weight[s])"
                            room = f"({far} if {P['SOFT']} == 1 else {P['MOST']})" if P["SOFT"] else far if self.soft else P["MOST"]
                            b(f"weight[s] = weight[s] + {P['UP']} * memory * {room}")
                    if 2 in self.rules:
                        with b.when(1 in self.rules, f"if {P['RULE']} == 2:"):
                            b(f"weight[s] = weight[s] + {P['SPEED']} * memory")
                    b(f"weight[s] = min(max(weight[s], 0.0), {P['MOST']})")
                b(f"post[j] = post[j] * exp(-float(k - post_at[j]) * DT / {P['TAU_POST']}) + 1.0", "post_at[j] = k")

    def _send(self) -> None:
        b, P, plan = self.body, self.P, self.plan
        everyone = all(w.source == 0 and w.senders == plan.cells for w in plan.ways)
        with b.when(self.many_ways, "for p in range(PATHS):"), b.when(not everyone, f"if i >= {P['FROM']} and i < {P['FROM']} + {P['SENDERS']}:"):
            b(f"seat = {P['SEAT']} + i - {P['FROM']}" if self.many_ways else f"seat = i - {P['FROM']}")

            def act() -> None:
                if self.tires or self.fills:
                    self._strength()
                with b.under("for s in range(first[seat], first[seat + 1]):"):
                    self._deliver("((k + late[s]) % DEPTH)" if self.late else f"((k + {P['DELAY']}) % DEPTH)")

            if all(self.learns):
                b(f"waiting[(k + {P['DELAY']}) % DEPTH * SEATS + seat] = True")
            elif any(self.learns):
                with b.under(f"if {P['RULE']} > 0:"):
                    b(f"waiting[(k + {P['DELAY']}) % DEPTH * SEATS + seat] = True  # it acts when it arrives")
                with b.under("else:"):
                    act()
            else:
                act()

    # -- results ------------------------------------------------------------------------------------

    def _outputs(self) -> None:
        plan, b = self.plan, self.body
        self.file = slug(plan.name)
        shown = [g.first + i for g in plan.groups for i in range(min(plan.watch, g.count))][:40]
        self.shown = shown
        self.every = max(1, int(round(max(0.1, plan.duration / 20_000) / plan.dt)))
        b("", "# Results go to two tables", f'spikes = open("{self.file}-spikes.csv", "w")', 'spikes.write("time_ms,neuron\\n")')
        if shown:
            heads = [plan.called(n).replace(",", ";") for n in shown]
            self.head("", "# What to keep: the voltage of a few neurons, every so many steps", f"EVERY = {self.every}")
            if len(shown) > 1:
                self.head(f"WATCHED = {len(shown)}")
                self.W = self.table("WATCH", shown, "j")
            b(f'trace = open("{self.file}-voltage.csv", "w")', f'trace.write("time_ms,{",".join(heads)}\\n")')
        b(f"count = [0] * {'GROUPS' if self.many_groups else '1'}  # spikes")
        answer = self.answer or {}
        if answer.get("spikes") is not None:
            b("seen = 0", "wrong = 0", "worst = 0.0")
        if any("times" in row for _, row, _ in plan.inputs):
            b("listed = 0")

    def _traces(self) -> None:
        if not self.shown:
            return
        b = self.body
        b("")
        with b.under("if k % EVERY == 0:"):
            b('trace.write(f"{t:.3f}")')
            if len(self.shown) > 1:
                with b.under("for j in range(WATCHED):"):
                    b(f'trace.write(f",{{all_v[{self.W}]:.4f}}")')
            else:
                b(f'trace.write(f",{{all_v[{self.shown[0]}]:.4f}}")')
            b('trace.write("\\n")')

    def _compare(self) -> None:
        plan, b, answer = self.plan, self.body, self.answer or {}
        with b.when(plan.inputs, "if i < N:"):
            b(f"count[{'group[i]' if self.many_groups else '0'}] = count[{'group[i]' if self.many_groups else '0'}] + 1")
            if answer.get("spikes") is not None:
                with b.under(f"if seen < {len(answer['spikes'][0])}:"):
                    b("worst = max(worst, abs(when - ANSWER_TIME[seen]))")
                    if plan.neurons > 1:
                        with b.under("if ANSWER_CELL[seen] != i:"):
                            b("wrong = wrong + 1")
                b("seen = seen + 1")

    def _closing(self) -> None:
        plan, b, h, answer = self.plan, self.body, self.head, self.answer or {}
        b("", "spikes.close()")
        if self.shown:
            b("trace.close()")
        names = [label(g.name) for g in plan.groups]
        sizes = [g.count for g in plan.groups]
        if self.many_groups:
            h("", *f"NAMES = {_list(names)}".split("\n"))
            with b.under("for g in range(GROUPS):"):
                b("size = FIRST[g + 1] - FIRST[g]", "rate = float(count[g]) / float(size) / (DURATION / 1000.0)", 'print(f"{NAMES[g]}: {count[g]} spikes, {rate:.2f} per second and neuron")')
        else:
            b("rate = float(count[0]) / float(N) / (DURATION / 1000.0)", f'print(f"{names[0]}: {{count[0]}} spikes, {{rate:.2f}} per second' + (' and neuron")' if sizes[0] > 1 else '")'))
        files = f"{self.file}-spikes.csv" + (f" and {self.file}-voltage.csv" if self.shown else "")
        b(f'print("Saved {files}")')
        if answer.get("spikes") is not None:
            times, cells = answer["spikes"]
            total = int(answer["total"])
            h("", f"# What NeuroLab {answer.get('version', '')} computed, to check this program against. Set CHECK to 0 once you change something.".replace("  ", " "), "CHECK = 1",
              *f"ANSWER_TIME = {_list([round(float(t), 6) for t in times]) if len(times) else '[0.0]'}".split("\n"))
            if plan.neurons > 1:
                h(*f"ANSWER_CELL = {_list([int(i) for i in cells]) if len(cells) else '[0]'}".split("\n"))
            with b.under("if CHECK == 1:"):
                with b.under(f"if seen == {total} and wrong == 0 and worst < {number(answer['tolerance'])}:"):
                    b('print(f"The same as in NeuroLab: {seen} spikes, at most {worst:.6f} ms apart")')
                with b.under("else:"):
                    b(f'print(f"Not the same as in NeuroLab: {{seen}} spikes instead of {total}, {{wrong}} by other neurons, up to {{worst:.4f}} ms apart")', "exit(1)")
        elif answer.get("rates") is not None:
            h("", f"# Spikes per second in runs of NeuroLab {answer.get('version', '')} with other random numbers. Set CHECK to 0 once you change something.".replace("  ", " "), "CHECK = 1")
            low = self.table("LOWEST", [float(a) for a, _ in answer["rates"]], "g")
            high = self.table("HIGHEST", [float(z) for _, z in answer["rates"]], "g")
            with b.under("if CHECK == 1:"):
                b("wrong = 0")
                with b.when(self.many_groups, "for g in range(GROUPS):"):
                    if self.many_groups:
                        b("found = float(count[g]) / float(FIRST[g + 1] - FIRST[g]) / (DURATION / 1000.0)")
                    else:
                        b("found = float(count[0]) / float(N) / (DURATION / 1000.0)")
                    with b.under(f"if found < {low} or found > {high}:"):
                        b("wrong = wrong + 1")
                with b.under("if wrong == 0:"):
                    b('print("The rates agree with NeuroLab")')
                with b.under("else:"):
                    b('print("The rates do not agree with NeuroLab")', "exit(1)")


def _without_leftovers(source: str) -> str:
    """Take out variables that this program sets but never reads: some languages refuse them."""
    while True:
        gone = set()
        for f in ast.parse(source).body:
            if not isinstance(f, ast.FunctionDef):
                continue
            read = {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            gone |= {n.lineno for n in ast.walk(f) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id not in read}
            gone |= {n.lineno for n in ast.walk(f) if isinstance(n, ast.If) and not n.orelse and all(line.lineno in gone for line in n.body)}
        if not gone:
            return source
        source = "".join(line for k, line in enumerate(source.splitlines(keepends=True), 1) if k not in gone)


def write_program(plan: Plan, answer: Optional[Mapping[str, Any]] = None) -> str:
    """The program in the small common part of Python. ``answer`` holds results of NeuroLab to compare with."""
    return _Writer(plan, answer).write()
