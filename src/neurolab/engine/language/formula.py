"""Read equations that people write, and turn them into code that is safe to run.

An equation arrives as text, such as ``dv/dt = (I - g_L*(v - E_L)) / C``. It is
parsed, and only arithmetic, comparisons and a fixed list of functions get
through: a model file from somebody else can compute, and do nothing more.

The same parsed equation can be written out for three readers: numpy, which
runs it here; JavaScript, which runs it in the interactive pages; and Brian 2.
"""

from __future__ import annotations

import ast
import difflib
import keyword
import math
import re
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Mapping, Sequence, Set, Tuple

import numpy as np

FUNCTIONS: Dict[str, Tuple[int, int, str]] = {
    # name: (fewest arguments, most arguments, what it does)
    "exp": (1, 1, "e to the power x"),
    "log": (1, 1, "natural logarithm"),
    "log10": (1, 1, "logarithm to base 10"),
    "sqrt": (1, 1, "square root"),
    "abs": (1, 1, "size without the sign"),
    "sin": (1, 1, "sine"),
    "cos": (1, 1, "cosine"),
    "tan": (1, 1, "tangent"),
    "sinh": (1, 1, "hyperbolic sine"),
    "cosh": (1, 1, "hyperbolic cosine"),
    "tanh": (1, 1, "hyperbolic tangent, a smooth step from -1 to 1"),
    "exprel": (1, 1, "(exp(x) - 1) / x, which stays correct at x = 0"),
    "min": (2, 2, "the smaller of two values"),
    "max": (2, 2, "the larger of two values"),
    "clip": (3, 3, "clip(x, low, high) keeps x between two limits"),
    "where": (3, 3, "where(condition, a, b) is a if the condition holds, else b"),
}
CONSTANTS = {"pi": float(np.pi)}
_BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "**", ast.Mod: "%"}
_COMPARE = {ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=", ast.Eq: "==", ast.NotEq: "!="}
MOST_NODES = 2000


class FormulaError(ValueError):
    """Something in an equation that a person can fix. The text says what and where."""


def closest(name: str, known: Iterable[str]) -> str:
    """`` Did you mean g_L?`` or nothing."""
    names = list(known)
    near = difflib.get_close_matches(name, names, n=1, cutoff=0.6) or [k for k in names if k.lower() == name.lower()][:1]
    return f" Did you mean {near[0]}?" if near else ""


@dataclass(frozen=True)
class Formula:
    """One checked expression."""

    text: str
    tree: ast.expr

    @property
    def names(self) -> Set[str]:
        """The quantities it uses, without functions and constants."""
        called = {id(n.func) for n in ast.walk(self.tree) if isinstance(n, ast.Call)}
        return {n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name) and id(n) not in called} - set(CONSTANTS)

    @property
    def is_condition(self) -> bool:
        return _is_condition(self.tree)

    def write(self, language: "Language") -> str:
        return language.write(self.tree)


def _is_condition(node: ast.AST) -> bool:
    return isinstance(node, (ast.Compare, ast.BoolOp)) or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not))


def read(text: str, where: str = "") -> Formula:
    """Parse one expression and refuse anything that is not arithmetic."""
    place = f"{where}: " if where else ""
    clean = " ".join(str(text).replace("^", "**").split())
    if not clean:
        raise FormulaError(f"{place}there is nothing to compute")
    if len(clean) > 4000:
        raise FormulaError(f"{place}this expression is too long")
    try:
        tree = ast.parse(clean, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        near = clean[max(0, (getattr(error, "offset", None) or 1) - 1):][:20]
        raise FormulaError(f"{place}I cannot read '{clean}'" + (f", near '{near}'" if near else "")) from None
    _check(tree, clean, place)
    return Formula(clean, tree)


def _check(tree: ast.expr, text: str, place: str) -> None:
    if sum(1 for _ in ast.walk(tree)) > MOST_NODES:
        raise FormulaError(f"{place}this expression is too long")
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.expr_context)):
            continue
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            continue
        if isinstance(node, ast.Compare) and all(type(op) in _COMPARE for op in node.ops):
            continue
        if isinstance(node, ast.BoolOp):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if not np.isfinite(float(node.value)):
                raise FormulaError(f"{place}'{text}' holds a number that is too large")
            continue
        if isinstance(node, ast.Name):
            if id(node) not in called and node.id in FUNCTIONS:
                raise FormulaError(f"{place}'{node.id}' is a function: write {node.id}(...)")
            continue
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.keywords:
                raise FormulaError(f"{place}'{ast.unparse(node)}' is not something I can compute")
            name = node.func.id
            if name not in FUNCTIONS:
                raise FormulaError(f"{place}there is no function '{name}'.{closest(name, FUNCTIONS)} "
                                   f"The functions are: {', '.join(FUNCTIONS)}")
            low, high, _ = FUNCTIONS[name]
            if any(isinstance(a, ast.Starred) for a in node.args) or not low <= len(node.args) <= high:
                raise FormulaError(f"{place}{name} takes {low} value{'s' if low > 1 else ''}, not {len(node.args)}")
            if name == "where" and not _is_condition(node.args[0]):
                raise FormulaError(f"{place}the first part of where(...) must be a condition, such as v > -50")
            continue
        raise FormulaError(f"{place}'{ast.unparse(node)}' is not something I can compute. Use numbers, names, "
                           f"+ - * / **, comparisons and functions such as exp and tanh")


# -- writing the same formula in other languages ------------------------------------


@dataclass(frozen=True)
class Language:
    """How to write arithmetic somewhere else."""

    call: Callable[[str, List[str]], str]
    power: Callable[[str, str, ast.expr], str]
    both: str = "&"
    either: str = "|"
    negate: str = "~"
    rename: Callable[[str], str] = lambda name: name
    modulo: Callable[[str, str], str] = lambda a, b: f"({a} % {b})"

    def write(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant):
            return repr(float(node.value))  # floats, so that 9**9**9 overflows instead of hanging
        if isinstance(node, ast.Name):
            return repr(CONSTANTS[node.id]) if node.id in CONSTANTS else self.rename(node.id)
        if isinstance(node, ast.UnaryOp):
            inner = self.write(node.operand)
            if isinstance(node.op, ast.Not):
                return f"({self.negate}{inner})"
            return f"(-{inner})" if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp):
            left, right = self.write(node.left), self.write(node.right)
            if isinstance(node.op, ast.Pow):
                return self.power(left, right, node.right)
            if isinstance(node.op, ast.Mod):
                return self.modulo(left, right)
            return f"({left} {_BINARY[type(node.op)]} {right})"
        if isinstance(node, ast.Compare):
            values = [self.write(x) for x in [node.left, *node.comparators]]
            parts = [f"({a} {_COMPARE[type(op)]} {b})" for a, op, b in zip(values, node.ops, values[1:])]
            return parts[0] if len(parts) == 1 else "(" + f" {self.both} ".join(parts) + ")"
        if isinstance(node, ast.BoolOp):
            sign = self.both if isinstance(node.op, ast.And) else self.either
            return "(" + f" {sign} ".join(self.write(v) for v in node.values) + ")"
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)
            return self.call(node.func.id, [self.write(a) for a in node.args])
        raise FormulaError(f"cannot write {ast.dump(node)}")


def _whole(node: ast.expr) -> int:
    """The exponent when it is a small whole number, else 0."""
    if isinstance(node, ast.Constant) and float(node.value).is_integer() and 2 <= float(node.value) <= 4:
        return int(node.value)
    return 0


def _exprel(x: np.ndarray) -> np.ndarray:
    small = np.abs(x) < 1e-6
    safe = np.where(small, 1.0, x)
    return np.where(small, 1.0 + 0.5 * x, np.expm1(np.minimum(safe, 700.0)) / safe)


def _square(x):
    return x * x


def _cube(x):
    return x * x * x


def _fourth(x):
    y = x * x
    return y * y


NUMPY_NAMES = {
    "_exp": np.exp, "_log": np.log, "_log10": np.log10, "_sqrt": np.sqrt, "_abs": np.abs, "_sin": np.sin, "_cos": np.cos,
    "_tan": np.tan, "_sinh": np.sinh, "_cosh": np.cosh, "_tanh": np.tanh, "_exprel": _exprel, "_min": np.minimum,
    "_max": np.maximum, "_clip": lambda x, low, high: np.minimum(np.maximum(x, low), high), "_where": np.where,
    "_power2": _square, "_power3": _cube, "_power4": _fourth, "_power": np.power,
}
# People's names get a "q_" in front, so that they never meet a Python word or one of the names above.
NUMPY = Language(
    call=lambda name, args: f"_{name}({', '.join(args)})",
    power=lambda a, b, node: f"_power{_whole(node)}({a})" if _whole(node) else f"_power({a}, {b})",
    rename=lambda name: f"q_{name}",
)
def _scalar_exp(x: float) -> float:
    return math.exp(x) if x < 709.0 else math.inf


def _scalar_exprel(x: float) -> float:
    return 1.0 + 0.5 * x if -1e-6 < x < 1e-6 else math.expm1(min(x, 700.0)) / x


# The same functions for one neuron: plain numbers are ten times faster than arrays of length one.
SCALAR_NAMES = {
    "_exp": _scalar_exp, "_log": math.log, "_log10": math.log10, "_sqrt": math.sqrt, "_abs": abs, "_sin": math.sin,
    "_cos": math.cos, "_tan": math.tan, "_sinh": math.sinh, "_cosh": math.cosh, "_tanh": math.tanh, "_exprel": _scalar_exprel,
    "_min": min, "_max": max, "_clip": lambda x, low, high: min(max(x, low), high), "_power2": _square, "_power3": _cube,
    "_power4": _fourth,
}
SCALAR = Language(
    call=lambda name, args: f"(({args[1]}) if {args[0]} else ({args[2]}))" if name == "where" else f"_{name}({', '.join(args)})",
    power=lambda a, b, node: f"_power{_whole(node)}({a})" if _whole(node) else f"({a} ** {b})",
    both="and", either="or", negate="not ", rename=lambda name: f"q_{name}",
)
JAVASCRIPT = Language(
    call=lambda name, args: f"F.{name}({', '.join(args)})",
    power=lambda a, b, node: f"Math.pow({a}, {b})",
    both="&&", either="||", negate="!", rename=lambda name: f"q_{name}",
)


def _brian_call(name: str, args: List[str]) -> str:
    if name == "min":
        return f"clip({args[0]}, -inf, {args[1]})"
    if name == "max":
        return f"clip({args[0]}, {args[1]}, inf)"
    if name == "where":
        return f"(int({args[0]})*({args[1]}) + int(not {args[0]})*({args[2]}))"
    return f"{name}({', '.join(args)})"


BRIAN = Language(
    call=_brian_call, power=lambda a, b, node: f"({a}**{b})", both="and", either="or", negate="not ",
)


# -- several formulas in a row --------------------------------------------------------


_RATE = re.compile(r"^d\s*([A-Za-z]\w*)\s*/\s*dt$")
_NAME = re.compile(r"^[A-Za-z]\w*$")
#: Words that cannot be the name of a parameter or a variable.
TAKEN = {"dt", "t", "inf", "nan", *CONSTANTS, *FUNCTIONS, *keyword.kwlist}


def check_name(name: str, where: str) -> str:
    if not _NAME.match(name):
        raise FormulaError(f"{where}: '{name}' cannot be a name. Use letters, digits and _, starting with a letter")
    if name in TAKEN:
        raise FormulaError(f"{where}: '{name}' is taken already. Choose another name")
    return name


def lines_of(block: str) -> List[Tuple[int, str]]:
    """Lines with their number, without comments. A line that ends in an open bracket or operator goes on below."""
    out: List[Tuple[int, str]] = []
    waiting, first = "", 0
    for number, raw in enumerate(str(block).splitlines(), 1):
        line = raw.split("#")[0].strip()
        if not line:
            continue
        if not waiting:
            first = number
        waiting = f"{waiting} {line}".strip()
        if waiting.count("(") > waiting.count(")") or waiting[-1] in "+-*/=,(<>":
            continue
        out += [(first, part.strip()) for part in waiting.split(";") if part.strip()]
        waiting = ""
    if waiting:
        out.append((first, waiting))
    return out


@dataclass(frozen=True)
class Equations:
    """Helpers (``x = ...``), in the order given, and rates (``dx/dt = ...``)."""

    helpers: Tuple[Tuple[str, Formula], ...]
    rates: Tuple[Tuple[str, Formula], ...]

    @property
    def states(self) -> Tuple[str, ...]:
        return tuple(name for name, _ in self.rates)


def read_equations(block: str, where: str = "equations") -> Equations:
    helpers: List[Tuple[str, Formula]] = []
    rates: List[Tuple[str, Formula]] = []
    for number, line in lines_of(block):
        place = f"{where}, line {number}"
        left, equals, right = line.partition("=")
        if not equals or right.startswith("="):
            raise FormulaError(f"{place}: '{line}' should look like dv/dt = ... or name = ...")
        left = left.strip()
        rate = _RATE.match(left)
        name = check_name(rate.group(1) if rate else left, place)
        if name in [n for n, _ in helpers + rates]:
            raise FormulaError(f"{place}: '{name}' is defined twice")
        formula = read(right, place)
        if formula.is_condition:
            raise FormulaError(f"{place}: '{formula.text}' is a condition. Use where(condition, a, b) to turn it into a number")
        (rates if rate else helpers).append((name, formula))
    if not rates:
        raise FormulaError(f"{where}: there is no line that starts with d.../dt =")
    return Equations(tuple(helpers), tuple(rates))


def read_steps(block: str, allowed: Sequence[str], where: str) -> Tuple[Tuple[str, Formula], ...]:
    """What happens at a spike: ``v = c`` and ``u += d``, one after the other."""
    out = []
    for number, line in lines_of(block):
        place = f"{where}, line {number}"
        match = re.match(r"^([A-Za-z]\w*)\s*([-+*/]?)=\s*(.+)$", line)
        if not match:
            raise FormulaError(f"{place}: '{line}' should look like v = c or u += d")
        name, sign, right = match.groups()
        if name not in allowed:
            raise FormulaError(f"{place}: only a variable with an equation can change, and '{name}' has none.{closest(name, allowed)}")
        out.append((name, read(f"{name} {sign} ({right})" if sign else right, place)))
    return tuple(out)


def check_known(formulas: Iterable[Tuple[str, Formula]], known: Iterable[str], where: str, grow: bool = False) -> None:
    """Every name a formula uses must exist. With ``grow``, each line may use the ones before it."""
    names = set(known)
    later = {name for name, _ in formulas} if grow else set()
    for name, formula in formulas:
        for used in sorted(formula.names - names):
            if used in later:
                raise FormulaError(f"{where}: '{name}' uses '{used}', which is defined further down. Move '{used}' above it")
            raise FormulaError(f"{where}: '{formula.text}' uses '{used}', which is not a parameter, a variable or an "
                               f"earlier line.{closest(used, names)}")
        if grow:
            names.add(name)


def compile_python(name: str, arguments: Sequence[str], helpers: Sequence[Tuple[str, Formula]],
                   results: Sequence[Formula], one: bool = False) -> Callable[..., tuple]:
    """A Python function made from checked formulas only: of numpy arrays, or with ``one`` of plain numbers."""
    language, names = (SCALAR, SCALAR_NAMES) if one else (NUMPY, NUMPY_NAMES)
    body = [f"    q_{n} = {f.write(language)}" for n, f in helpers]
    body.append("    return (" + ", ".join(f.write(language) for f in results) + ",)")
    source = f"def {name}({', '.join('q_' + a for a in arguments)}):\n" + "\n".join(body)
    space: Dict[str, object] = {"__builtins__": {}, **names}
    exec(compile(source, f"<{name}>", "exec"), space)  # noqa: S102 - every part passed _check above
    return space[name]  # type: ignore[return-value]


def needed(results: Iterable[Formula], helpers: Sequence[Tuple[str, Formula]]) -> List[Tuple[str, Formula]]:
    """Only the helpers that ``results`` depend on, in their order."""
    wanted: Set[str] = set().union(*[f.names for f in results])
    keep = []
    for name, formula in reversed(list(helpers)):
        if name in wanted:
            keep.append((name, formula))
            wanted |= formula.names
    return keep[::-1]


def as_javascript(arguments: Mapping[str, str], helpers: Sequence[Tuple[str, Formula]], results: Sequence[Formula]) -> str:
    """The body of a JavaScript function that returns the results as a list."""
    out = [f"const q_{name}={source};" for name, source in arguments.items()]
    out += [f"const q_{n}={f.write(JAVASCRIPT)};" for n, f in helpers]
    return "".join(out) + "return [" + ",".join(f.write(JAVASCRIPT) for f in results) + "];"
