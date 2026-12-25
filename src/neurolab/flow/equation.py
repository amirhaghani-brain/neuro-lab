"""A block of equations: letters that nobody defines become its inputs, and a number with a ``?`` is found from data.

    y' = (gain*x - y) / tau
    tau = 20 ms, gain = 2 ?
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import numpy as np

from ..engine.language.formula import CONSTANTS, Formula, FormulaError, check_name, compile_python, read
from ..engine.language.grammar import Grammar, NeuroError, bare, pieces
from ..engine.language.neuro import quantity
from .values import FlowError, Signal

NUMBER = re.compile(r"^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*(?:[A-Za-zµΩ%/²0-9]*)\s*(\?)?\s*$")
MOST_STEPS = 400_000


@dataclass
class Equations:
    rates: List[Tuple[str, Formula]] = field(default_factory=list)
    helpers: List[Tuple[str, Formula]] = field(default_factory=list)
    numbers: Dict[str, float] = field(default_factory=dict)
    units: Dict[str, str] = field(default_factory=dict)
    free: List[str] = field(default_factory=list)              # the numbers with a question mark
    start: Dict[str, float] = field(default_factory=dict)
    lines: Dict[str, int] = field(default_factory=dict)
    inputs: List[str] = field(default_factory=list)

    @property
    def outputs(self) -> List[str]:
        """What it gives: every variable with a rate, and every helper that no other line needs."""
        used = set().union(*[f.names for _, f in [*self.rates, *self.helpers]]) if self.rates or self.helpers else set()
        ends = [n for n, _ in self.helpers if n not in used]
        order = sorted([*[n for n, _ in self.rates], *ends], key=lambda n: self.lines[n])
        return order


def read_block(text: str) -> Equations:
    out, grammar = Equations(), Grammar()
    try:
        lines = grammar.unfold(text.split("\n"), values=False)
    except NeuroError as error:
        raise FlowError(error.message[:1].upper() + error.message[1:], error.line) from None
    for said, number in lines:
        for piece in pieces(said.strip()):
            begin = re.fullmatch(r"start\s+(.+)", piece)
            piece = begin.group(1) if begin else piece
            left, equals, right = piece.partition("=")
            left, right = left.strip(), right.strip()
            if not equals or not right:
                raise FlowError(f"'{piece}' should look like y = 2*x, y' = (x - y)/tau or tau = 20 ms", number)
            rate = left.endswith("'")
            name = left.rstrip("' ")
            try:
                name = check_name(name, "")
            except FormulaError as error:
                raise FlowError(str(error).lstrip(": "), number) from None
            if name == "t":
                raise FlowError("t is the time in ms, so it cannot be something else.", number)
            unknown = re.fullmatch(r"\?\s*([A-Za-zµΩ%/²0-9]*)", right)
            if unknown:                                        # nothing is known about it: begin with a usual size
                right = f"{10 if unknown[1] in ('ms', 'Hz') else 1} {unknown[1]} ?"
            if NUMBER.match(right) and not rate:
                try:
                    q = quantity(right.rstrip("? "), number)
                except NeuroError as error:
                    raise FlowError(re.sub(r"^Line \d+: ", "", str(error)), number) from None
                if begin:
                    out.start[name] = q.value
                    continue
                out.numbers[name], out.units[name] = q.value, q.unit
                if right.endswith("?"):
                    out.free.append(name)
            else:
                if name in out.lines:
                    raise FlowError(f"'{name}' is defined twice.", number)
                try:
                    formula = read(grammar.plain(bare(right.replace("^", "**"))), "")
                except FormulaError as error:
                    raise FlowError(str(error).lstrip(": "), number) from None
                (out.rates if rate else out.helpers).append((name, formula))
            out.lines[name] = number
    if not out.rates and not out.helpers:
        raise FlowError("Write at least one equation, such as y = 2*x or y' = (x - y)/20", 1)
    known = {*out.numbers, *[n for n, _ in out.rates], *[n for n, _ in out.helpers], *CONSTANTS, "t"}
    for name, formula in sorted([*out.rates, *out.helpers], key=lambda p: out.lines[p[0]]):
        for used in re.findall(r"[A-Za-z_]\w*", formula.text):
            if used in formula.names and used not in known and used not in out.inputs:
                out.inputs.append(used)
    for name in out.start:
        if name not in [n for n, _ in out.rates]:
            raise FlowError(f"'{name}' has no equation that starts with {name}' =, so it has no start.", 1)
    out.helpers = _in_order(out)
    return out


def _in_order(e: Equations) -> List[Tuple[str, Formula]]:
    """Helpers so that each comes after the ones it needs."""
    left, done, out = dict(e.helpers), set(), []
    while left:
        ready = [n for n, f in left.items() if not (f.names & set(left)) - done - {n}]
        ready = [n for n in ready if n not in left[n].names]
        if not ready:
            name = next(iter(left))
            raise FlowError(f"'{name}' needs itself to be calculated. Give it a rate instead: {name}' = ...", e.lines[name])
        for n in ready:
            out.append((n, left.pop(n)))
            done.add(n)
    return out


def _clock(inputs: Mapping[str, Signal], duration: float) -> Tuple[float, int]:
    if inputs:
        dt = min(s.dt for s in inputs.values())
        duration = max(s.duration for s in inputs.values())
    else:
        dt = max(0.1, duration / 50_000)
    return dt, max(1, int(round(duration / dt)))


def solve(e: Equations, inputs: Mapping[str, Signal], duration: float, numbers: Optional[Mapping[str, float]] = None) -> Dict[str, np.ndarray]:
    """All outputs over time. Rates are followed with fourth-order Runge-Kutta steps, made shorter until the result holds."""
    values = {**e.numbers, **(numbers or {})}
    dt, n = _clock(inputs, duration)
    t = np.arange(n) * dt
    rows = max([len(s.values) for s in inputs.values()] or [1])
    for name, s in inputs.items():
        if len(s.values) not in (1, rows):
            raise FlowError(f"{name} has {len(s.values)} channels and another input has {rows}. Give both the same number, or one of them a single channel.")
    given = {k: np.broadcast_to(s.values if s.dt == dt and s.values.shape[1] == n else s.at(t), (rows, n)) for k, s in inputs.items()}
    states = [name for name, _ in e.rates]
    names = [*values, *given, "t", *states]
    if not states:
        f = compile_python("block", names, e.helpers, [read(name) for name in e.outputs])
        with np.errstate(all="ignore"):
            got = f(*[values[k] for k in values], *[given[k] for k in given], t[None, :])
        return {k: np.array(np.broadcast_to(np.asarray(v, dtype=float), (rows, n))) for k, v in zip(e.outputs, got)}
    if n > MOST_STEPS:
        raise FlowError(f"That is {n:,} steps of an equation. Use a shorter piece, or a signal with fewer samples per second.")
    one = rows == 1
    rate = compile_python("rate", names, e.helpers, [f for _, f in e.rates], one=one)
    fixed = list(values.values())
    y0 = [e.start.get(k, 0.0) for k in states] if one else [np.full(rows, float(e.start.get(k, 0.0))) for k in states]
    for parts in (1, 4, 16, 64):
        path = _walk(rate, fixed, given, t, dt, y0, parts, one)
        if path is not None and (parts == 64 or _holds(rate, fixed, given, t, dt, y0, parts, one, path)):
            break
    else:
        raise FlowError("The equation ran off to infinity. Look at its signs: something that grows should also be pulled back.", e.lines[states[0]])
    got = dict(zip(states, path))
    if [k for k in e.outputs if k not in got]:
        f = compile_python("block", names, e.helpers, [read(name) for name in e.outputs])
        with np.errstate(all="ignore"):
            more = f(*fixed, *[given[k] for k in given], t[None, :], *[got[k] for k in states])
        got.update({k: np.array(np.broadcast_to(np.asarray(v, dtype=float), (rows, n))) for k, v in zip(e.outputs, more)})
    return {k: got[k] for k in e.outputs}


def _holds(rate: Callable[..., Any], fixed: List[float], given: Mapping[str, np.ndarray], t: np.ndarray, dt: float, y0: List[Any], parts: int, one: bool, path: np.ndarray) -> bool:
    """Whether half the step would give the same, tried on the first piece."""
    k = min(len(t), 400)
    again = _walk(rate, fixed, {n: g[:, :k] for n, g in given.items()}, t[:k], dt, y0, parts * 2, one)
    if again is None:
        return False
    size = np.abs(again).max(axis=(1, 2)) + 1e-9
    return bool((np.abs(again - path[:, :, :k]).max(axis=(1, 2)) <= 2e-3 * size + 1e-9).all())


def _walk(rate: Callable[..., Any], fixed: List[float], given: Mapping[str, np.ndarray], t: np.ndarray, dt: float, y0: List[Any], parts: int, one: bool) -> Optional[np.ndarray]:
    rows, n, m = (1 if one else len(y0[0])), len(t), len(y0)
    out = np.empty((m, rows, n))
    y = list(y0)
    h = dt / parts
    tracks = [g[0].tolist() if one else g.T for g in given.values()]
    clock = t.tolist()
    try:
        with np.errstate(all="ignore"):
            for k in range(n):
                for i in range(m):
                    out[i, :, k] = y[i]
                if k == n - 1:
                    break
                here, there = [g[k] for g in tracks], [g[k + 1] for g in tracks]
                for p in range(parts):
                    a, b = p / parts, (p + 1) / parts
                    x0 = here if p == 0 else [u + (w - u) * a for u, w in zip(here, there)]
                    x2 = there if p == parts - 1 else [u + (w - u) * b for u, w in zip(here, there)]
                    x1 = [(u + w) / 2 for u, w in zip(x0, x2)]
                    s = clock[k] + a * dt
                    k1 = rate(*fixed, *x0, s, *y)
                    k2 = rate(*fixed, *x1, s + h / 2, *[u + h / 2 * d for u, d in zip(y, k1)])
                    k3 = rate(*fixed, *x1, s + h / 2, *[u + h / 2 * d for u, d in zip(y, k2)])
                    k4 = rate(*fixed, *x2, s + h, *[u + h * d for u, d in zip(y, k3)])
                    y = [u + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4) for u, a1, a2, a3, a4 in zip(y, k1, k2, k3, k4)]
                if one and not all(-1e12 < v < 1e12 for v in y):
                    return None
    except (OverflowError, ZeroDivisionError, ValueError):
        return None
    return out if np.isfinite(out).all() and np.abs(out).max() < 1e12 else None


def fit(e: Equations, inputs: Mapping[str, Signal], target: Signal, output: str, duration: float,
        tell: Optional[Callable[[str], None]] = None) -> Tuple[Dict[str, float], Dict[str, float], float]:
    """Find the numbers with a question mark so that ``output`` runs through ``target`` (least squares, Levenberg-Marquardt).

    Gives the numbers, how unsure each is (one standard error), and the share of the target that is explained.
    """
    if not e.free:
        raise FlowError("Put a ? after every number that should be found, such as: tau = 20 ms ?")
    names = list(e.free)
    base = np.array([e.numbers[k] for k in names])
    scale = np.where(base == 0, 1.0, np.abs(base))
    dt, n = _clock(inputs, duration)
    t = np.arange(n) * dt
    inside = t <= target.duration
    wanted = target.at(t[inside])[0]

    def miss(x: np.ndarray) -> Optional[np.ndarray]:
        try:
            got = solve(e, inputs, duration, dict(zip(names, (x * scale).tolist())))[output][0][inside]
        except FlowError:
            return None
        r = got - wanted
        return r if np.isfinite(r).all() else None

    best_x, best_r = None, None
    for first in (1.0, 0.4, 2.5):                       # three places to begin, so that one bad guess is no trap
        x = base / scale * first
        r = miss(x)
        if r is None:
            continue
        damp = 1e-2
        for turn in range(30):
            slopes = []
            for i in range(len(x)):
                step = np.zeros(len(x))
                step[i] = 1e-4 * max(1.0, abs(x[i]))
                other = miss(x + step)
                slopes.append((other - r) / step[i] if other is not None else np.zeros_like(r))
            jac = np.array(slopes).T
            hess, grad = jac.T @ jac, jac.T @ r
            better = False
            for _ in range(8):
                try:
                    move = -np.linalg.solve(hess + damp * np.diag(np.diag(hess) + 1e-12), grad)
                except np.linalg.LinAlgError:
                    damp *= 10
                    continue
                tried = miss(x + move)
                if tried is not None and tried @ tried < r @ r:
                    gain = 1 - (tried @ tried) / max(r @ r, 1e-300)
                    x, r, damp, better = x + move, tried, max(damp / 5, 1e-9), True
                    break
                damp *= 6
            if tell:
                tell(f"try {turn + 1}")
            if not better or gain < 1e-7:
                break
        if best_r is None or r @ r < best_r @ best_r:
            best_x, best_r = x, r
        power = float(((wanted - wanted.mean()) ** 2).sum()) or 1.0
        if 1 - best_r @ best_r / power > 0.95:
            break
    if best_x is None or best_r is None:
        raise FlowError("With these starting numbers the equation gives nothing that can be compared. Start nearer to the right ones.")
    power = float(((wanted - wanted.mean()) ** 2).sum()) or 1.0
    slopes = []
    for i in range(len(best_x)):
        step = np.zeros(len(best_x))
        step[i] = 1e-4 * max(1.0, abs(best_x[i]))
        other = miss(best_x + step)
        slopes.append((other - best_r) / step[i] if other is not None else np.zeros_like(best_r))
    jac = np.array(slopes).T
    # Neighbouring samples miss together, so there are fewer independent ones than samples.
    lag = float((best_r[1:] * best_r[:-1]).sum() / max(best_r @ best_r, 1e-300)) if len(best_r) > 2 else 0.0
    real = max(len(best_r) * (1 - max(lag, 0)) / (1 + max(lag, 0)), len(best_x) + 1)
    try:
        spread = np.sqrt(np.maximum(np.diag(np.linalg.inv(jac.T @ jac / len(best_r) * real)) * (best_r @ best_r) / len(best_r) * real / max(real - len(best_x), 1), 0))
    except np.linalg.LinAlgError:
        spread = np.full(len(best_x), np.nan)
    return dict(zip(names, (best_x * scale).tolist())), dict(zip(names, (spread * scale).tolist())), 1 - float(best_r @ best_r) / power
