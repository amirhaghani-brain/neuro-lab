"""Why a neuron fires: the geometry behind the spikes.

A neuron model is a set of rules for how fast its variables change. Where all of
them stand still there is an equilibrium: the neuron rests there if small pushes
die out, and leaves it if they grow. This module finds every equilibrium, tells
how it behaves, follows it while a parameter changes, and marks the points where
the behaviour of the neuron changes for good: its bifurcations.

It works on any neuron made of equations. That a point is an equilibrium of the
whole model is found in one dimension: hold the voltage still, let everything
else come to rest, and see whether the voltage wants to move.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from . import panels
from ..neurons.cells import MODELS
from ..language.custom import CustomModel
from ..language.library import as_equations, find_model, key_of
from .measure import measure_train
from ..recording import Recording

Tell = Optional[Callable[[float], None]]
WORDS = {
    "stable node": "resting point: pushes die out", "stable focus": "resting point: pushes die out while ringing",
    "saddle": "saddle: a watershed between two fates", "unstable node": "unstable point", "unstable focus": "unstable point: pushes grow while ringing",
}


@dataclass
class Setting:
    """A model with all its numbers filled in."""

    model: CustomModel
    params: Dict[str, float]
    title: str

    @property
    def others(self) -> List[str]:
        return [n for n in self.model.states if n != "v"]

    def with_(self, **values: Any) -> Dict[str, Any]:
        return {k: np.asarray(v, dtype=float) for k, v in {**self.params, **values}.items()}

    @property
    def ceiling(self) -> float:
        """Above this voltage the model is already spiking, so nothing rests there."""
        level = self.model.definition.level
        if not (self.model.resets and level):
            return np.inf
        values = [self.params[q.name] for q in self.model.params]
        try:
            return float(np.ravel(self.model._level(*[0.0] * len(self.model.states), *values)[0])[0])
        except Exception:  # noqa: BLE001 - a threshold that moves has no single ceiling
            return np.inf


def setting(name: str, preset: str = "", params: Optional[Mapping[str, float]] = None, workspace: Optional[Path] = None) -> Setting:
    """The model called ``name`` as equations, also when it is a built-in one."""
    found = find_model(name, workspace)
    model = as_equations(key_of(name)) if key_of(name) in MODELS else found
    if not isinstance(model, CustomModel):
        raise ValueError(f"{found.name} has no equations to look at")
    values = {k: float(v) for k, v in found.resolve(preset, params).items()}
    changed = ", ".join(f"{k}={v:g}" for k, v in (params or {}).items())
    return Setting(model, values, " ".join(x for x in (found.name if key_of(name) in MODELS else model.name, preset, changed) if x))


# -- equilibria -------------------------------------------------------------------------------------


def pull(s: Setting, v: np.ndarray, p: Mapping[str, Any]) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """Where the voltage wants to go once everything else has come to rest at ``v``."""
    v = np.asarray(v, dtype=float)
    flat = {k: np.broadcast_to(x, v.shape).ravel() for k, x in p.items()}
    known = {"v": v.ravel()}
    with np.errstate(all="ignore"):
        rest = s.model.settle(known, s.others, flat, flat["I"]) if s.others else {}
        x = [known.get(n, rest.get(n)) for n in s.model.states]
        speed = np.broadcast_to(np.asarray(s.model.rates(x, flat, flat["I"])[s.model.states.index("v")], dtype=float), v.size)
    return speed.reshape(v.shape), {k: np.asarray(a).reshape(v.shape) for k, a in rest.items()}


def _speeds(s: Setting, x: np.ndarray, p: Mapping[str, Any]) -> np.ndarray:
    """All rates of change at the points ``x`` (variables by points)."""
    flat = {k: np.broadcast_to(a, x.shape[1:]) for k, a in p.items()}
    with np.errstate(all="ignore"):
        return np.stack([np.broadcast_to(np.asarray(r, dtype=float), x.shape[1:]) for r in s.model.rates(list(x), flat, flat["I"])])


def eigenvalues(s: Setting, x: np.ndarray, p: Mapping[str, Any]) -> np.ndarray:
    """How pushes grow (positive) or die out (negative) at each point, per ms: points by variables."""
    d, n = x.shape
    jac = np.empty((n, d, d))
    for k in range(d):
        step = 1e-5 * (1.0 + np.abs(x[k]))
        up, down = x.copy(), x.copy()
        up[k] += step
        down[k] -= step
        jac[:, :, k] = ((_speeds(s, up, p) - _speeds(s, down, p)) / (2 * step)).T
    ok = np.isfinite(jac).all(axis=(1, 2))
    out = np.full((n, d), np.nan, dtype=complex)
    if ok.any():
        out[ok] = np.linalg.eigvals(jac[ok])
    return out


def kind_of(eig: np.ndarray) -> str:
    growing = int((eig.real > 0).sum())
    rings = bool((np.abs(eig.imag) > 1e-9 * (1 + np.abs(eig.real))).any())
    if growing == 0:
        return "stable focus" if rings and eig[np.argmax(eig.real)].imag != 0 else "stable node"
    if growing % 2 == 1 and eig.size > 1:
        return "saddle"
    return "unstable focus" if eig[np.argmax(eig.real)].imag != 0 else "unstable node"


def _window(s: Setting) -> Tuple[float, float]:
    low, high = s.model.v_range
    span = high - low
    return low - 0.3 * span, min(high + 0.1 * span, s.ceiling)


def equilibria(s: Setting, params: Optional[Mapping[str, float]] = None) -> List[Dict[str, Any]]:
    """Every point where the neuron stands still, from low to high voltage."""
    p = s.with_(**(params or {}))
    low, high = _window(s)
    grid = np.linspace(low, high, 4001)
    g, _ = pull(s, grid, p)
    turns = np.flatnonzero(np.isfinite(g[:-1]) & np.isfinite(g[1:]) & (np.sign(g[:-1]) != np.sign(g[1:])))
    if not turns.size:
        return []
    a, b, fa = grid[turns], grid[turns + 1], g[turns]
    for _ in range(50):
        middle = 0.5 * (a + b)
        f, _ = pull(s, middle, p)
        same = np.sign(f) == np.sign(fa)
        a, b = np.where(same, middle, a), np.where(same, b, middle)
    v = 0.5 * (a + b)
    speed, rest = pull(s, v, p)
    # A jump of the equations from plus to minus also changes the sign, but nothing stands still there.
    size = np.abs(g[turns]) + np.abs(g[turns + 1])
    real = np.abs(speed) <= 1e-3 * np.maximum(size, 1e-9) + 1e-7
    x = np.stack([v if n == "v" else rest[n] for n in s.model.states])
    eig = eigenvalues(s, x, p)
    out = []
    for k in np.flatnonzero(real & np.isfinite(eig).all(axis=1)):
        slowest = float(eig[k].real.max())
        out.append({**{n: float(x[i, k]) for i, n in enumerate(s.model.states)}, "kind": kind_of(eig[k]), "growth": slowest,
                    "ringing_hz": float(np.abs(eig[k].imag).max() * 1000.0 / (2 * np.pi)), "stable": slowest < 0})
    return out


# -- zero lines -------------------------------------------------------------------------------------------


def zero_lines(f: Callable[[np.ndarray, np.ndarray], np.ndarray], x: np.ndarray, y: np.ndarray) -> List[np.ndarray]:
    """Curves on which ``f(x, y)`` is zero, as lists of points (points by 2). Marching squares with exact crossings."""
    X, Y = np.meshgrid(x, y)
    F = f(X, Y)
    F = np.where(np.isfinite(F), F, np.nan)

    def crossings(a0: np.ndarray, b0: np.ndarray, a1: np.ndarray, b1: np.ndarray, f0: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        lo, hi = np.zeros(a0.size), np.ones(a0.size)
        for _ in range(40):
            t = 0.5 * (lo + hi)
            same = np.sign(f(a0 + t * (a1 - a0), b0 + t * (b1 - b0))) == np.sign(f0)
            lo, hi = np.where(same, t, lo), np.where(same, hi, t)
        t = 0.5 * (lo + hi)
        return a0 + t * (a1 - a0), b0 + t * (b1 - b0)

    sign = np.where(np.isnan(F), 0, np.where(F >= 0, 1, -1))
    points: Dict[Tuple[int, int, int], Tuple[float, float]] = {}
    across = np.argwhere(sign[:, :-1] * sign[:, 1:] < 0)
    if across.size:
        r, c = across.T
        a, b = crossings(X[r, c], Y[r, c], X[r, c + 1], Y[r, c + 1], F[r, c])
        points.update({(0, int(i), int(j)): (float(u), float(w)) for i, j, u, w in zip(r, c, a, b)})
    down = np.argwhere(sign[:-1] * sign[1:] < 0)
    if down.size:
        r, c = down.T
        a, b = crossings(X[r, c], Y[r, c], X[r + 1, c], Y[r + 1, c], F[r, c])
        points.update({(1, int(i), int(j)): (float(u), float(w)) for i, j, u, w in zip(r, c, a, b)})
    # Join the crossings inside every square, then walk along the joints.
    joints: Dict[Tuple[int, int, int], List[Tuple[int, int, int]]] = {k: [] for k in points}
    cells = {(i, j) for kind, i, j in points for i, j in (((i, j), (i - 1, j)) if kind == 0 else ((i, j), (i, j - 1)))}
    for i, j in cells:
        if not (0 <= i < len(y) - 1 and 0 <= j < len(x) - 1):
            continue
        sides = [k for k in ((0, i, j), (1, i, j + 1), (0, i + 1, j), (1, i, j)) if k in points]
        pairs = [(sides[0], sides[1])] if len(sides) == 2 else []
        if len(sides) == 4:  # a saddle of f: the value in the middle says which corners belong together
            middle = np.sign(f(np.array([(x[j] + x[j + 1]) / 2]), np.array([(y[i] + y[i + 1]) / 2]))[0]) or 1
            pairs = [(sides[0], sides[1]), (sides[2], sides[3])] if middle == sign[i, j] else [(sides[3], sides[0]), (sides[1], sides[2])]
        for a, b in pairs:
            joints[a].append(b)
            joints[b].append(a)
    left = {k for k, v in joints.items() if v}
    curves = []
    while left:
        start = next((k for k in left if len(joints[k]) == 1), None) or next(iter(left))
        walk, here = [start], start
        left.discard(start)
        while True:
            step = next((k for k in joints[here] if k in left), None)
            if step is None:
                if len(walk) > 2 and start in joints[here]:
                    walk.append(start)  # a closed ring
                break
            walk.append(step)
            left.discard(step)
            here = step
        curves.append(np.array([points[k] for k in walk]))
    return sorted(curves, key=len, reverse=True)


# -- running a setting from any starting point -------------------------------------------------------------------


@dataclass
class Course:
    """What several neurons did after they had time to settle."""

    low: np.ndarray
    high: np.ndarray
    rate: np.ndarray
    spikes: List[np.ndarray]
    end: Dict[str, np.ndarray]


def run(s: Setting, p: Mapping[str, Any], start: Optional[Mapping[str, np.ndarray]], duration: float, skip: float = 0.0,
        dt: Optional[float] = None, watch: Optional[Callable[[Dict[str, np.ndarray]], None]] = None, tell: Tell = None) -> Course:
    model, dt = s.model, dt or s.model.dt
    n = max([np.size(v) for v in p.values()] + [np.size(v) for v in (start or {}).values()])
    full = {k: np.broadcast_to(np.asarray(v, dtype=float), (n,)).copy() for k, v in p.items()}
    state = model.init(full, n)
    for k, v in (start or {}).items():
        if k in model.states:
            state[k] = np.broadcast_to(np.asarray(v, dtype=float), (n,)).copy()
    low, high = np.full(n, np.inf), np.full(n, -np.inf)
    times: List[List[float]] = [[] for _ in range(n)]
    steps, first = int(round(duration / dt)), int(round(skip / dt))
    for i in range(steps):
        when = model.advance(state, full, full["I"], dt)
        if i >= first:
            np.fmin(low, state["v"], out=low)
            np.fmax(high, state["v"], out=high)
            for k in np.flatnonzero(~np.isnan(when)):
                times[k].append((i + float(when[k])) * dt)
        if watch:
            watch(state)
        if tell and i % 512 == 0:
            tell(i / steps)
    spikes = [np.array(t) - skip for t in times]
    span = duration - skip
    rate = np.array([1000.0 * (t.size - 1) / (t[-1] - t[0]) if t.size > 2 else 1000.0 * t.size / span if span > 0 else 0.0 for t in spikes])
    return Course(low, high, rate, spikes, {k: state[k] for k in model.states})


# -- phase plane ----------------------------------------------------------------------------------------------------


def phase(s: Setting, *, against: str = "", starts: Sequence[Tuple[float, float]] = (), duration: float = 400.0) -> Recording:
    """The plane of voltage and recovery: who pushes where, and the path the neuron takes."""
    model = s.model
    if not s.others:
        raise ValueError(f"{model.name} has only one variable, so it has no phase plane. Try: lab bifurcation")
    second = against or model.slow_variable
    if second not in s.others:
        raise ValueError(f"'{second}' is not one of its variables. Choose from: {', '.join(s.others)}")
    p = s.with_()
    points = equilibria(s)
    quiet = equilibria(s, {"I": 0.0})
    rest = next((q for q in quiet if q["stable"]), None)
    # 1. The path from rest, after the current is switched on.
    begin = {n: np.array([rest[n]]) for n in model.states} if rest else {}
    paths = [_path(s, p, begin, duration)]
    for v, w in starts:
        paths.append(_path(s, p, {"v": np.array([float(v)]), second: np.array([float(w)])}, duration, settle=second))
    # 2. A window that shows the path and the equilibria.
    top = min(model.v_range[1], s.ceiling)
    seen_v = np.concatenate([q["v"] for q in paths] + [[e["v"] for e in points]])
    seen_w = np.concatenate([q[second] for q in paths] + [[e[second] for e in points]])
    seen_v, seen_w = seen_v[np.isfinite(seen_v)], seen_w[np.isfinite(seen_w)]
    v0, v1 = min(model.v_range[0] + 5, seen_v.min()), max(min(top, model.v_range[1]), min(seen_v.max(), top))
    span = max(np.ptp(seen_w), 1e-3 + 0.05 * abs(seen_w.mean()))
    w0, w1 = seen_w.min() - 0.18 * span, seen_w.max() + 0.18 * span
    v, w = np.linspace(v0, v1, 221), np.linspace(w0, w1, 161)
    fast = [n for n in s.others if n != second]
    # In a model with more than two variables, the others are drawn at the place they run to at each voltage.
    frozen: Dict[str, float] = {}
    if fast:
        base = points[0] if points else {n: float(paths[0][n][0]) for n in model.states}
        speed = _own_speed(s, base, p)
        frozen = {n: base[n] for n in fast if speed[n] < 3 * speed[second]}

    def field(V: np.ndarray, W: np.ndarray) -> np.ndarray:
        shape = np.shape(V)
        a, b = np.ravel(V).astype(float), np.ravel(W).astype(float)
        flat = {k: np.broadcast_to(x, a.shape) for k, x in p.items()}
        known = {"v": a, second: b, **{n: np.full(a.shape, value) for n, value in frozen.items()}}
        missing = [n for n in fast if n not in frozen]
        with np.errstate(all="ignore"):
            found = model.settle(known, missing, flat, flat["I"]) if missing else {}
        x = np.stack([{**known, **found}[n] for n in model.states])
        return _speeds(s, x, p).reshape(len(model.states), *shape)

    at, other = model.states.index("v"), model.states.index(second)
    lines = [panels.line("voltage stands still", *_joined(zero_lines(lambda a, b: field(a, b)[at], v, w)), color=1),
             panels.line(f"{second} stands still", *_joined(zero_lines(lambda a, b: field(a, b)[other], v, w)), color=2)]
    for k, q in enumerate(paths):
        a, b = _broken(q["v"], q[second], top if model.resets else np.inf)
        if k == 0:
            lines.append(panels.line("path from rest", a, b, color=0))
        elif k == 1:
            more = [_broken(o["v"], o[second], top if model.resets else np.inf) for o in paths[1:]]
            lines.append(panels.line("paths from your points", *_joined([np.column_stack(m) for m in more]), color="soft"))
    inside = [e for e in points if v0 <= e["v"] <= v1]
    for stable in (True, False):
        some = [e for e in inside if e["stable"] == stable]
        if some:
            lines.append(panels.line("resting point" if stable else "unstable point", [e["v"] for e in some], [e[second] for e in some],
                                     style="dots" if stable else "rings", color=3, labels=[f"{e['kind']}" for e in some]))
    gv, gw = np.meshgrid(np.linspace(v0, v1, 23)[1:-1], np.linspace(w0, w1, 15)[1:-1])
    speed = field(gv, gw)
    arrows = np.stack([speed[at] / (v1 - v0), speed[other] / (w1 - w0)])
    size = np.hypot(*arrows)
    with np.errstate(all="ignore"):
        arrows = np.where(size > 0, arrows / size * np.clip(0.4 + 0.2 * np.log10(size / np.nanmedian(size) + 1e-9), 0.18, 0.62), 0.0)
    unit = f" ({model.current_unit})" if model.current_unit else ""
    plane = panels.xy("The phase plane", lines, "Voltage (mV)", _long_name(second), x_range=(v0, v1), y_range=(w0, w1),
                      field={"x": gv, "y": gw, "dx": arrows[0], "dy": arrows[1]},
                      note="Every point is a state of the neuron, and the arrows say where it goes from there. Where the two lines cross, nothing moves."
                           + (f" Drawn with {', '.join(frozen)} held at the first equilibrium." if frozen else "")
                           + (f" {', '.join(n for n in fast if n not in frozen)} follows at once." if len(frozen) < len(fast) else ""))
    first = paths[0]
    wave = panels.xy("The same path over time", [panels.line("voltage", first["t"], first["v"])], "Time (ms)", "mV")
    spikes = paths[0]["spikes"]
    said = [_what_happens(points, spikes.size, model.name)]
    if inside:
        said.append(f"It has {_count(len(points), 'equilibrium', 'equilibria')} at I = {s.params['I']:g}{unit[2:-1] and ' ' + model.current_unit}: "
                    + ", ".join(f"{'an' if e['kind'][0] == 'u' else 'a'} {e['kind']} at {e['v']:.1f} mV" for e in points) + ".")
    table = panels.table("Points where nothing moves", ["Voltage (mV)", second, "Kind", "What it means", "Pushes grow by (1/ms)", "Rings at (Hz)"],
                         [[e["v"], e[second], e["kind"], WORDS[e["kind"]], e["growth"], round(e["ringing_hz"], 1) or None] for e in points]) if points else None
    return panels.analysis(f"Phase plane of {s.title}", said, [plane, wave, *([table] if table else [])], tool="phase", reference=model.reference,
                           data={"model": model.id, "params": s.params, "equilibria": points, "spikes": int(spikes.size)}, duration=duration)


def _long_name(name: str) -> str:
    return {"w": "Recovery w", "u": "Recovery u", "n": "Potassium gate n", "h": "Sodium gate h"}.get(name, name)


def _count(n: int, one: str, many: str) -> str:
    return f"one {one}" if n == 1 else f"{['no', 'one', 'two', 'three', 'four', 'five'][n] if n < 6 else n} {many}"


def _what_happens(points: Sequence[Mapping[str, Any]], spikes: int, name: str) -> str:
    stable = [e for e in points if e["stable"]]
    if stable and not spikes:
        return "The neuron rests: a push dies out and it comes back to its resting point."
    if stable:
        return "It fires at the start, although there is also a state in which it can rest."
    if not points:
        return "Nothing holds the neuron still, so it fires for as long as the current flows."
    return "Its equilibrium is unstable: the neuron cannot stay there, so it keeps firing." if spikes else "Its equilibrium is unstable, so it cannot stay there."


def _own_speed(s: Setting, at: Mapping[str, float], p: Mapping[str, Any]) -> Dict[str, float]:
    """How fast each variable alone returns to its goal, per ms."""
    x = np.array([[at[n]] for n in s.model.states], dtype=float)
    out = {}
    for k, n in enumerate(s.model.states):
        step = 1e-4 * (1 + abs(x[k, 0]))
        up, down = x.copy(), x.copy()
        up[k] += step
        down[k] -= step
        out[n] = float(-(_speeds(s, up, p)[k, 0] - _speeds(s, down, p)[k, 0]) / (2 * step))
    return out


def _path(s: Setting, p: Mapping[str, Any], start: Mapping[str, np.ndarray], duration: float, settle: str = "") -> Dict[str, np.ndarray]:
    if settle and len(s.others) > 1:
        known = {k: np.asarray(v, dtype=float) for k, v in start.items()}
        flat = {k: np.broadcast_to(x, (1,)) for k, x in p.items()}
        start = {**known, **s.model.settle(known, [n for n in s.others if n != settle], flat, flat["I"])}
    kept: Dict[str, List[float]] = {n: [] for n in s.model.states}
    every = max(1, int(round(0.1 / s.model.dt)))
    count = [0]

    def watch(state: Dict[str, np.ndarray]) -> None:
        if count[0] % every == 0:
            for n in kept:
                kept[n].append(float(state[n][0]))
        count[0] += 1

    course = run(s, p, start, duration, watch=watch)
    out = {n: np.array(v) for n, v in kept.items()}
    out["t"] = np.arange(out["v"].size) * every * s.model.dt
    out["spikes"] = course.spikes[0]
    return out


def _joined(curves: Sequence[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    """Several curves as one series, with gaps between them."""
    if not curves:
        return np.array([np.nan]), np.array([np.nan])
    parts: List[np.ndarray] = []
    for c in curves:
        parts += [c, np.array([[np.nan, np.nan]])]
    whole = np.concatenate(parts[:-1])
    return whole[:, 0], whole[:, 1]


def _broken(v: np.ndarray, w: np.ndarray, top: float) -> Tuple[np.ndarray, np.ndarray]:
    """Lift the pen where the model resets, because that jump is not a path."""
    jump = np.flatnonzero(np.diff(v) < -8.0) + 1 if np.isfinite(top) else np.empty(0, dtype=int)
    return np.insert(v, jump, np.nan), np.insert(w, jump, np.nan)


# -- bifurcations ------------------------------------------------------------------------------------------------------


@dataclass
class Turn:
    """A point where the behaviour of the neuron changes."""

    at: float
    v: float
    kind: str        # "saddle-node" or "Hopf"
    ringing_hz: float = 0.0


def follow(s: Setting, name: str, low: float, high: float) -> Tuple[List[Dict[str, np.ndarray]], List[Turn]]:
    """All equilibria while one parameter goes from ``low`` to ``high``: branches, and the turns on them."""
    v_low, v_high = _window(s)
    along, volts = np.linspace(low, high, 161), np.linspace(v_low, min(v_high, 1e9), 401)

    def g(a: np.ndarray, v: np.ndarray) -> np.ndarray:
        return pull(s, v, s.with_(**{name: a}))[0]

    branches, turns = [], []
    for curve in zero_lines(g, along, volts):
        if len(curve) < 3:
            continue
        p = s.with_(**{name: curve[:, 0]})
        speed, rest = pull(s, curve[:, 1], p)
        x = np.stack([curve[:, 1] if n == "v" else rest[n] for n in s.model.states])
        eig = eigenvalues(s, x, p)
        fine = np.isfinite(eig).all(axis=1)
        curve, eig, x = curve[fine], eig[fine], x[:, fine]
        if len(curve) < 3:
            continue
        growing = (eig.real > 0).sum(axis=1)
        branches.append({"at": curve[:, 0], "v": curve[:, 1], "growing": growing, "stable": growing == 0})
        for k in np.flatnonzero(np.diff(growing)):
            change = abs(int(growing[k + 1]) - int(growing[k]))
            ring = max(np.abs(eig[k].imag).max(), np.abs(eig[k + 1].imag).max())
            lead = np.array([eig[j].real[np.argmin(np.abs(eig[j].real))] for j in (k, k + 1)])
            part = float(np.clip(lead[0] / (lead[0] - lead[1]), 0, 1)) if lead[0] * lead[1] < 0 else 0.5
            spot = curve[k] + part * (curve[k + 1] - curve[k])
            if change in (1, 2):
                sharp = _pinned(s, name, curve[k], curve[k + 1], growing[k], growing[k + 1])
            if change == 2 and ring > 1e-9:
                at, v, ring = sharp or (spot[0], spot[1], ring)
                turns.append(Turn(float(at), float(v), "Hopf", float(ring * 1000 / (2 * np.pi))))
            elif change == 1:  # a fold: the curve turns around here, so the tip is the best estimate
                near = slice(max(0, k - 3), k + 5)
                at, v = sharp[:2] if sharp else (_tip(curve[near]), spot[1])
                turns.append(Turn(float(at), float(v), "saddle-node"))
    return branches, sorted(_without_twins(turns), key=lambda t: t.at)


def _pinned(s: Setting, name: str, one: np.ndarray, two: np.ndarray, before: int, after: int) -> Optional[Tuple[float, float, float]]:
    """Close in on a turn between two points of the curve, by halving: where it is, the voltage there, and how fast it rings."""
    def there(v: float, guess: float) -> Optional[Tuple[float, int, float]]:
        a, b = guess, guess + 1e-4 * (1 + abs(guess))
        fa, fb = (float(pull(s, np.array([v]), s.with_(**{name: q}))[0][0]) for q in (a, b))
        for _ in range(40):
            if not (np.isfinite(fa) and np.isfinite(fb)) or fb == fa:
                break
            a, fa, b = b, fb, b - fb * (b - a) / (fb - fa)
            if abs(b - a) < 1e-13 * (1 + abs(b)):
                break
            fb = float(pull(s, np.array([v]), s.with_(**{name: b}))[0][0])
        if not np.isfinite(b) or abs(b - guess) > 5 * abs(two[0] - one[0]) + 1e-2 * (1 + abs(guess)):
            return None
        p = s.with_(**{name: b})
        rest = pull(s, np.array([v]), p)[1]
        eig = eigenvalues(s, np.stack([np.array([v]) if n == "v" else rest[n] for n in s.model.states]), p)[0]
        if not np.isfinite(eig).all():
            return None
        near = eig[np.argmin(np.abs(eig.real))]
        return b, int((eig.real > 0).sum()), abs(near.imag)

    low, high = float(one[1]), float(two[1])
    if abs(high - low) < 1e-9:
        return None
    ends = there(low, float(one[0])), there(high, float(two[0]))
    if ends[0] is None or ends[1] is None or ends[0][1] != before or ends[1][1] != after:
        return None
    last = ends[0]
    for _ in range(45):
        middle = (low + high) / 2
        got = there(middle, last[0])
        if got is None or got[1] not in (before, after):
            return None
        last = got
        low, high = (middle, high) if got[1] == before else (low, middle)
    return last[0], (low + high) / 2, last[2]


def _tip(points: np.ndarray) -> float:
    """Where a folding curve turns around: the vertex of a parabola through it."""
    a, v = points[:, 0], points[:, 1]
    c = v.mean()
    try:
        q = np.polyfit(v - c, a, 2)
    except (np.linalg.LinAlgError, ValueError):
        return float(a[len(a) // 2])
    vertex = float(np.polyval(q, -q[1] / (2 * q[0]))) if q[0] else float(a[len(a) // 2])
    return vertex if a.min() - np.ptp(a) - 1e-9 <= vertex <= a.max() + np.ptp(a) + 1e-9 else float(a[len(a) // 2])


def _without_twins(turns: Sequence[Turn]) -> List[Turn]:
    out: List[Turn] = []
    for t in turns:
        if not any(o.kind == t.kind and abs(o.at - t.at) < 1e-3 * (1 + abs(t.at)) and abs(o.v - t.v) < 1.0 for o in out):
            out.append(t)
    return out


def bifurcation(s: Setting, name: str, low: float, high: float, *, count: int = 81, duration: float = 1000.0, tell: Tell = None) -> Recording:
    """What the neuron does while one parameter goes from ``low`` to ``high``."""
    s.model.param(name)
    if not low < high:
        raise ValueError("The range should go from low to high")
    branches, turns = follow(s, name, low, high)
    if tell:
        tell(0.15)
    values = np.linspace(low, high, count)
    p = s.with_(**{name: values})
    dt = min(0.05, 2 * s.model.dt) if s.model.definition.method == "rk4" and not s.model.resets else s.model.dt
    skip = 0.4 * duration
    # Two crowds with a different past. The first one rested, as the parameter was moved up slowly.
    rested = run(s, p, _calm(s, name, values), duration, skip, dt, tell=lambda d: tell and tell(0.2 + 0.3 * d))
    # The second one was firing. It starts from several moments between two spikes, of the first and the last neuron that fires.
    going = np.flatnonzero(rested.rate > 0)
    moments: List[Dict[str, float]] = []
    for donor, wanted in ((going[0], 6), (going[-1], 2)) if going.size else ():
        one = {k: np.atleast_1d(v)[donor if np.size(v) > 1 else 0] for k, v in p.items()}
        apart = max(1, int(round(1000.0 / rested.rate[donor] / wanted / dt)))
        ticks, seen = [0], []

        def watch(state: Dict[str, np.ndarray], apart: int = apart, ticks: List[int] = ticks, seen: List[Dict[str, float]] = seen) -> None:
            if ticks[0] % apart == 0:
                seen.append({n: float(state[n][0]) for n in s.model.states})
            ticks[0] += 1

        run(s, one, {n: np.array([row[donor]]) for n, row in rested.end.items()}, wanted * apart * dt, 0, dt, watch=watch)
        moments += seen[:wanted]
    if not moments:
        middle = 0.5 * (s.model.v_range[0] + min(s.model.v_range[1], s.ceiling))
        moments = [{n: float(rested.end[n][0]) if n != "v" else v for n in s.model.states} for v in (middle, s.model.v_range[1] - 5)]
    many = len(moments)
    crowd = {k: np.tile(np.broadcast_to(v, (count,)), many) for k, v in p.items()}
    fired = run(s, crowd, {n: np.repeat([m[n] for m in moments], count) for n in s.model.states}, duration, skip, dt, tell=lambda d: tell and tell(0.5 + 0.35 * d))
    swing = 0.05 * np.ptp(s.model.v_range)
    size = (fired.high - fired.low).reshape(many, count)
    pick = (np.argmax(fired.rate.reshape(many, count) * 1e3 + np.nan_to_num(size), axis=0), np.arange(count))
    rate, top, bottom = (a.reshape(many, count)[pick] for a in (fired.rate, fired.high, fired.low))
    slow_rate = rested.rate
    rests = (rested.high - rested.low <= swing) & (slow_rate == 0)
    moving = top - bottom > swing
    both = (rate > 0) & rests
    # A last, longer run looks closely at the places that matter: just above the point where firing starts,
    # to see how slowly it can fire, and between each value that keeps firing and its silent neighbour.
    asked: List[Tuple[np.ndarray, Dict[str, np.ndarray]]] = []
    starts = np.flatnonzero(slow_rate > 0)
    onset = bool(starts.size and starts[0] > 0)
    if onset:
        edge = _onset(values, slow_rate, turns)[0]
        just = edge + (high - low) * np.array([0.0005, 0.001, 0.002, 0.004, 0.008])
        asked.append((just, {n: np.full(5, v[starts[0] - 1]) for n, v in rested.end.items()}))
    on = rate > 0
    sides = [(int(i), int(k)) for i in np.flatnonzero(on) for k in (i - 1, i + 1) if 0 <= k < count and not on[k]][:8]
    for i, k in sides:
        between = np.linspace(values[i], values[k], 33)[1:-1]
        going_on = {n: float(fired.end[n][pick[0][i] * count + i]) for n in s.model.states}
        asked.append((np.tile(between, many + 1), {n: np.repeat([m[n] for m in (going_on, *moments)], 31) for n in s.model.states}))
    ends: Dict[Tuple[int, int], float] = {}
    onset_rate = None
    if asked:
        near = run(s, s.with_(**{name: np.concatenate([a for a, _ in asked])}), {n: np.concatenate([b[n] for _, b in asked]) for n in s.model.states},
                   2000.0, 600.0, dt, tell=lambda d: tell and tell(0.85 + 0.14 * d))
        if onset:
            steady = near.rate[:5][near.rate[:5] > 0]
            onset_rate = float(steady.min()) if steady.size else float(slow_rate[starts[0]])
        lasts = np.array([t.size > 0 and t[-1] > 600 for t in near.spikes[5 * onset:]]).reshape(len(sides), many + 1, 31).any(axis=1)
        for (i, k), row in zip(sides, lasts):
            far = 31 if row.all() else int(np.argmin(row))  # the first one, seen from the firing side, that falls silent
            ends[i, k] = float(values[i] + (values[k] - values[i]) * (far + 0.5) / 32)
    unit = s.model.param(name).unit or (s.model.current_unit if name == "I" else "")
    axis = f"{'Injected current I' if name == 'I' else name}" + (f" ({unit})" if unit and unit != "a.u." else "")

    series = []
    for stable, style, label in ((True, "line", "rests here"), (False, "dash", "unstable")):
        pieces = [_piece(b, stable) for b in branches]
        pieces = [q for q in pieces if q is not None]
        if pieces:
            xs, ys = _joined([np.column_stack(q) for q in pieces])
            series.append(panels.line(label, xs, ys, style=style, color=0 if stable else "soft"))
    if moving.any():
        gap = np.where(moving, 1.0, np.nan)
        series += [panels.line("top and bottom while firing", np.concatenate([values, [np.nan], values]),
                               np.concatenate([top * gap, [np.nan], bottom * gap]), color=1)]
    marks = [{"x": t.at, "label": f"{t.kind} {t.at:.4g}"} for t in turns]
    lowest, highest = [f([np.nanmin(np.array(q["y"], dtype=float)) if f is min else np.nanmax(np.array(q["y"], dtype=float)) for q in series], default=x)
                       for f, x in ((min, -80.0), (max, 0.0))]
    shown = [panels.xy("What the neuron can do", series, axis, "Voltage (mV)", marks=marks, x_range=(low, high),
                       y_range=(max(lowest - 3, s.model.v_range[0] - 0.3 * np.ptp(s.model.v_range)), highest + 3) if np.isfinite(lowest + highest) else None,
                       note="Solid: a resting voltage. Dashed: an equilibrium it cannot stay at. Violet: how far the voltage swings while it fires."),
             panels.xy("How fast it fires", [panels.line("starting from a spike", values, rate, style="both", color=1),
                                             panels.line("starting from rest", values, slow_rate, style="both", color=0)] if both.any() else
                       [panels.line("firing rate", values, rate, style="both", color=1)], axis, "Spikes per second", marks=marks, x_range=(low, high))]
    if turns:
        shown.append(panels.table("Where it changes", [name, "Voltage (mV)", "Kind", "What it means"],
                                  [[t.at, t.v, t.kind, _turn_words(t)] for t in turns]))
    said, key, found = _story(name, unit, values, turns, rate, slow_rate, both, moving, onset_rate, ends)
    return panels.analysis(f"Bifurcations of {s.title} along {name}", said, shown, key=key, tool="bifurcation", reference=s.model.reference,
                           notes=["Equilibria are exact solutions of the model's equations. The firing part is simulated, so it only shows states the neuron really settles into.",
                                  "Near a turn, everything becomes slow. A neuron there may need longer than the simulated time to settle."],
                           data={"model": s.model.id, "params": s.params, "along": name, "turns": [vars(t) for t in turns], "values": values, "rate": rate,
                                 "rate_from_rest": slow_rate, **found}, duration=duration)


def _piece(b: Mapping[str, np.ndarray], stable: bool) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """The part of a branch that is stable (or not), with its neighbours so that the line has no holes."""
    want = b["stable"] == stable
    if not want.any():
        return None
    grown = want.copy()
    if not stable:
        grown[1:] |= want[:-1]
        grown[:-1] |= want[1:]
    return np.where(grown, b["at"], np.nan), np.where(grown, b["v"], np.nan)


def _turn_words(t: Turn) -> str:
    if t.kind == "Hopf":
        return f"rest gains or loses its hold while ringing at {t.ringing_hz:.0f} Hz"
    return "two equilibria meet and vanish, or appear"


def _onset(values: np.ndarray, from_rest: np.ndarray, turns: Sequence[Turn]) -> Tuple[float, str]:
    """Where firing begins: at the bifurcation next to the first value that fires, when there is one."""
    k = int(np.flatnonzero(from_rest > 0)[0])
    middle = 0.5 * (values[k] + values[max(0, k - 1)])
    near = [t for t in turns if abs(t.at - middle) <= 2.5 * (values[1] - values[0])]
    if not near:
        return middle, ""
    best = min(near, key=lambda t: abs(t.at - middle))
    return best.at, best.kind


def _calm(s: Setting, name: str, values: np.ndarray) -> Optional[Dict[str, np.ndarray]]:
    """The resting state at each value for a neuron that rested at the lowest one while the parameter crept up.

    Where that state is gone, the neuron starts from the last place where it could still rest. Where a new resting
    state appears further on, it starts there.
    """
    rows: List[Dict[str, float]] = []
    last: Optional[Dict[str, float]] = None
    lost = False
    for a in values:
        rest = [e for e in equilibria(s, {name: float(a)}) if e["stable"]]
        if last is not None and not lost:
            rest = [e for e in rest if abs(e["v"] - last["v"]) < 0.08 * np.ptp(s.model.v_range)]
        if last is not None:
            rest.sort(key=lambda e: abs(e["v"] - last["v"]))
        lost = not rest
        if rest:
            last = {n: rest[0][n] for n in s.model.states}
        rows.append(last or {})
    first = next((r for r in rows if r), None)
    if first is None:
        return None
    return {n: np.array([(r or first)[n] for r in rows]) for n in s.model.states}


def _story(name: str, unit: str, values: np.ndarray, turns: Sequence[Turn], rate: np.ndarray, from_rest: np.ndarray, both: np.ndarray,
           moving: np.ndarray, onset_rate: Optional[float], ends: Mapping[Tuple[int, int], float]) -> Tuple[List[str], List[List[Any]], Dict[str, Any]]:
    """The findings in words."""
    tail = f" {unit}" if unit and unit != "a.u." else ""
    said: List[str] = []
    key: List[List[Any]] = []
    fires = np.flatnonzero(from_rest > 0)
    found: Dict[str, Any] = {"class": None, "onset": None}
    if not fires.size and not (rate > 0).any():
        said.append(f"The neuron never keeps firing between {name} = {values[0]:g} and {values[-1]:g}{tail}.")
    elif fires.size:
        if fires[0] > 0:
            onset, kind = _onset(values, from_rest, turns)
            said.append(f"From rest, it starts to fire at {name} = {onset:.4g}{tail}{f' through a {kind} bifurcation' if kind else ''}.")
            key.append([f"Starts firing at {name}", onset, unit])
            found["onset"] = onset
            slowest = onset_rate or float(from_rest[fires[0]])
            sudden = slowest > 5 and slowest > 0.2 * float(from_rest.max())
            found["class"], found["slowest"] = 2 if sudden else 1, slowest
            key += [["Rate just above that point", slowest, "Hz"], ["Excitability", f"class {found['class']}", ""]]
            said.append(f"It starts suddenly, at {slowest:.0f} spikes per second: class 2 excitability, the kind that prefers inputs at its own rhythm." if sudden else
                        "It can fire slowly when the input is just strong enough: class 1 excitability, the kind that turns input strength into rate.")
    going = np.flatnonzero(rate > 0)
    if going.size and going[-1] < values.size - 1:
        stop = int(going[-1])
        last = ends.get((stop, stop + 1), float(values[stop]))
        said.append(f"Above {name} = {last:.4g}{tail} " + ("its spikes have shrunk to ripples too small to count." if moving[stop + 1] else
                    "it stops firing: the voltage is stuck high, which is called depolarization block."))
        key.append([f"Stops firing at {name}", last, unit])
    ranges = []
    marks = np.flatnonzero(both)
    for group in np.split(marks, np.flatnonzero(np.diff(marks) > 1) + 1) if marks.size else ():
        edge = []
        for i, k in ((int(group[0]), int(group[0]) - 1), (int(group[-1]), int(group[-1]) + 1)):
            here = float(values[i])
            if 0 <= k < values.size:  # firing is lost here, or rest is
                a, b = sorted((here, float(values[k])))
                near = [t.at for t in turns if a <= t.at <= b]
                here = ends.get((i, k), here) if rate[k] == 0 else near[0] if near else here
            edge.append(here)
        ranges.append(edge)
    if ranges:
        words = " and ".join(f"{a:.4g} to {b:.4g}" if a < b else f"{a:.4g}" for a, b in ranges)
        said.append(f"{'It' if len(ranges) == 1 else 'In two ranges it' if len(ranges) == 2 else 'In several ranges it'} has two habits: it stays at rest if it was resting, and keeps firing if it was firing. "
                    f"This holds for {name} from {words}{tail}.")
        key.append(["Two habits", words, unit])
        found["two_habits"] = ranges
    return said, key, found


# -- maps over two parameters ----------------------------------------------------------------------------------------------

PATTERNS = ("silent", "single spike", "transient", "initial burst", "tonic", "adapting", "accelerating", "irregular", "bursting")
MEASURES = {"rate": ("Firing rate", "Hz"), "pattern": ("Firing pattern", ""), "latency": ("Time to the first spike", "ms"),
            "irregularity": ("Irregularity of the intervals (CV)", ""), "adaptation": ("Last interval, compared with the first", "times"),
            "burst": ("Spikes per burst", "")}


def _value(row: Mapping[str, Any], measure: str) -> float:
    found = {"rate": row["rate_hz"], "pattern": float(PATTERNS.index(row["pattern"])) if row["pattern"] in PATTERNS else np.nan,
             "latency": row["first_spike_ms"], "irregularity": row["isi_cv"], "adaptation": row["adaptation"], "burst": row["spikes_per_burst"]}[measure]
    return np.nan if found is None else float(found)


def neuron_map(name: str, x: Tuple[str, Sequence[float]], y: Tuple[str, Sequence[float]], *, preset: str = "", params: Optional[Mapping[str, float]] = None,
               measure: str = "rate", duration: float = 1000.0, workspace: Optional[Path] = None, tell: Tell = None) -> Recording:
    """One neuron for every combination of two parameters."""
    from ..neurons.simulate import simulate

    if measure not in MEASURES:
        raise ValueError(f"I cannot measure '{measure}'. Choose from: {', '.join(MEASURES)}")
    model = find_model(name, workspace)
    for key, _ in (x, y):
        model.param(key)
    if x[0] == y[0]:
        raise ValueError("Choose two different parameters")
    xs, ys = np.array(x[1], dtype=float), np.array(y[1], dtype=float)
    X, Y = np.meshgrid(xs, ys)
    if X.size > 40_000:
        raise ValueError("That is more than 40,000 neurons. Use fewer steps")
    rec = simulate(model, duration, preset=preset, params={**(params or {}), x[0]: X.ravel(), y[0]: Y.ravel()}, traces=False, strict=False, progress=tell)
    rows = [measure_train(t, duration) for t in rec.trains()]
    lost = np.zeros(X.size, dtype=bool)
    lost[list(rec.meta.get("lost") or [])] = True
    grid = np.where(lost, np.nan, [_value(r, measure) for r in rows]).reshape(X.shape)
    title, unit = MEASURES[measure]
    names = {n: f"{n} ({model.param(n).unit})" if model.param(n).unit not in ("", "a.u.") else n for n in (x[0], y[0])}
    if measure == "pattern":
        seen = sorted({int(v) for v in grid.ravel() if np.isfinite(v)})
        plot = panels.heat(title, np.where(np.isfinite(grid), np.searchsorted(seen, np.nan_to_num(grid)), np.nan), names[x[0]], names[y[0]], "", xs=xs, ys=ys,
                           limits=(-0.5, len(seen) - 0.5), classes=[PATTERNS[k] for k in seen])
        shares = {PATTERNS[k]: float((grid == k).sum() / grid.size) for k in seen}
        said = ["Patterns found: " + ", ".join(f"{n} ({part:.0%})" for n, part in sorted(shares.items(), key=lambda q: -q[1])) + "."]
        key = [[n, f"{part:.0%}", ""] for n, part in sorted(shares.items(), key=lambda q: -q[1])][:5]
    else:
        plot = panels.heat(title, grid, names[x[0]], names[y[0]], unit, xs=xs, ys=ys)
        if np.isfinite(grid).any():
            r, c = np.unravel_index(int(np.nanargmax(grid)), grid.shape)
            said = [f"{title} goes from {np.nanmin(grid):.3g} to {np.nanmax(grid):.3g} {unit}".rstrip() + f", highest at {x[0]} = {xs[c]:.3g} and {y[0]} = {ys[r]:.3g}."]
            key = [["Lowest", float(np.nanmin(grid)), unit], ["Highest", float(np.nanmax(grid)), unit]]
            silent = np.mean([r_["spikes"] == 0 for r_ in rows])
            if silent:
                said.append(f"{silent:.0%} of the combinations stay silent.")
        else:
            said, key = [f"None of the combinations fires enough to measure the {title.lower()}."], []
    if lost.any():
        said.append(f"{int(lost.sum())} combinations ran off to infinity and are left empty.")
    label = " ".join(q for q in (model.name, preset) if q)
    return panels.analysis(f"{label}: {title.lower()} for {x[0]} and {y[0]}", said, [plot], key=key, tool="map", reference=model.reference,
                           notes=[f"{grid.size:,} neurons, {duration:g} ms each."], data={"model": model.id, "x": [x[0], xs], "y": [y[0], ys], "measure": measure, "grid": grid},
                           duration=duration)


def sensitivity(name: str, *, preset: str = "", params: Optional[Mapping[str, float]] = None, change: float = 0.1, duration: float = 1000.0,
                workspace: Optional[Path] = None) -> Recording:
    """Which parameters matter: change each by the same share, up and down, and see how much the firing rate moves."""
    from ..neurons.simulate import simulate

    model = find_model(name, workspace)
    base = {k: float(v) for k, v in model.resolve(preset, params).items()}
    rows = [(k, sign) for k, v in base.items() if v for sign in (-1, 1)]
    table = {k: np.full(len(rows) + 1, v) for k, v in base.items()}
    for i, (k, sign) in enumerate(rows, 1):
        table[k][i] = base[k] * (1 + sign * change)
    rec = simulate(model, duration, params=table, traces=False, strict=False)
    rates = np.array([t.size for t in rec.trains()]) * 1000.0 / duration
    usual = rates[0]
    found = [(k, rates[1 + i] - usual, rates[2 + i] - usual) for i, (k, sign) in enumerate(rows) if sign == -1]
    found.sort(key=lambda q: -max(abs(q[1]), abs(q[2])))
    top = found[:12]
    words = [k for k, a, b in found[:3] if max(abs(a), abs(b)) > 0]
    percent = f"{change:.0%}"
    plot = panels.bars(f"How much the firing rate changes when a parameter changes by {percent}", [k for k, *_ in top],
                       [[a for _, a, _ in top], [b for *_, b in top]], "spikes per second, more or less", names=[f"{percent} closer to zero", f"{percent} further from zero"])
    rest = [k for k, a, b in found if max(abs(a), abs(b)) == 0]
    said = [f"It fires {usual:.0f} times a second. " + (f"What matters most: {', '.join(words)}." if words else f"No parameter changes that when it moves by {percent}.")]
    if rest and words:
        said.append(f"These make no difference here: {', '.join(rest)}.")
    label = " ".join(q for q in (model.name, preset) if q)
    return panels.analysis(f"What matters in {label}", said, [plot, panels.table("All parameters", ["Parameter", "Now", f"-{percent}", f"+{percent}", "What it is"],
                           [[k, base[k], a, b, model.param(k).help] for k, a, b in found])], key=[["Firing rate now", usual, "Hz"]], tool="sensitivity",
                           reference=model.reference, notes=["One parameter at a time. Two that change together can do something else: see lab map."],
                           data={"model": model.id, "params": base, "change": change, "effect": {k: [a, b] for k, a, b in found}}, duration=duration)
