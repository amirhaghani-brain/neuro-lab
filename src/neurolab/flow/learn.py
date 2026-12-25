"""Learning a map from data, and always saying how well it does on a part it has not seen."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .values import FlowError, Signal, Spikes, Table, Value

Follow = Callable[[np.ndarray], np.ndarray]


def explained(truth: np.ndarray, guess: np.ndarray) -> float:
    """The share of the ups and downs that the guess explains. 1 is all, 0 is no better than the average."""
    rest = ((truth - guess) ** 2).sum()
    return float(1 - rest / max(((truth - truth.mean(axis=0)) ** 2).sum(), 1e-300))


def ridge(x: np.ndarray, y: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
    """A straight-line map. How much it holds back is chosen by leaving out one sample at a time (generalized cross-validation)."""
    mx, my = x.mean(axis=0), y.mean(axis=0)
    u, s, vt = np.linalg.svd(x - mx, full_matrices=False)
    uy, best = u.T @ (y - my), None
    for held in np.geomspace(1e-6, 1e3, 28) * (s[0] ** 2 if len(s) else 1.0):
        shrink = s ** 2 / (s ** 2 + held)
        rest = (((y - my) - u @ (shrink[:, None] * uy)) ** 2).sum()
        score = rest / max(1 - (shrink.sum() + 1) / len(x), 1e-3) ** 2
        if best is None or score < best[0]:
            best = (score, held)
    held = best[1] if best else 1.0
    w = vt.T @ ((s / (s ** 2 + held))[:, None] * uy)
    return w, my - mx @ w, float(held)


def network(x: np.ndarray, y: np.ndarray, hidden: int = 24, seed: int = 1, rounds: int = 400, tell: Optional[Callable[[float], None]] = None) -> Tuple[Follow, List[float]]:
    """A small network with one hidden layer, trained with Adam. It stops when a held-back piece gets no better."""
    rng = np.random.default_rng(seed)
    mx, sx, my, sy = x.mean(axis=0), x.std(axis=0) + 1e-9, y.mean(axis=0), y.std(axis=0) + 1e-9
    a, b = (x - mx) / sx, (y - my) / sy
    keep = max(1, len(a) // 6)
    seen, held = slice(0, len(a) - keep), slice(len(a) - keep, len(a))
    f, k = a.shape[1], b.shape[1]
    p = [rng.normal(0, 1 / np.sqrt(f), (f, hidden)), np.zeros(hidden), rng.normal(0, 0.1 / np.sqrt(hidden), (hidden, k)), np.zeros(k)]
    m, v = [np.zeros_like(q) for q in p], [np.zeros_like(q) for q in p]
    best, best_p, story, step, since = np.inf, [q.copy() for q in p], [], 0, 0
    A, B = a[seen], b[seen]
    size = min(256, len(A))
    for turn in range(rounds):
        order = rng.permutation(len(A))
        for i in range(0, len(A) - size + 1, size):
            j = order[i:i + size]
            h = np.tanh(A[j] @ p[0] + p[1])
            miss = (h @ p[2] + p[3] - B[j]) / len(j)
            back = (miss @ p[2].T) * (1 - h ** 2)
            grads = [A[j].T @ back + 1e-4 * p[0], back.sum(axis=0), h.T @ miss + 1e-4 * p[2], miss.sum(axis=0)]
            step += 1
            for n, g in enumerate(grads):
                m[n] = 0.9 * m[n] + 0.1 * g
                v[n] = 0.999 * v[n] + 0.001 * g * g
                p[n] = p[n] - 0.004 * (m[n] / (1 - 0.9 ** step)) / (np.sqrt(v[n] / (1 - 0.999 ** step)) + 1e-8)
        score = float(((np.tanh(a[held] @ p[0] + p[1]) @ p[2] + p[3] - b[held]) ** 2).mean())
        story.append(score)
        if score < best * 0.9995:
            best, best_p, since = score, [q.copy() for q in p], 0
        else:
            since += 1
            if since > 40:
                break
        if tell and turn % 10 == 0:
            tell(turn / rounds)
    w0, b0, w1, b1 = best_p
    return lambda q: (np.tanh((q - mx) / sx @ w0 + b0) @ w1 + b1) * sy + my, story


@dataclass
class Learned:
    guess: Signal
    truth: Signal
    split: float                      # ms: what comes later was never seen while learning
    score: float
    each: List[float]
    line: Optional[float]             # how well a straight line does on the same part, if a network was asked for
    weight: Dict[str, float]          # what it listens to
    story: List[float]


def _features(values: Sequence[Tuple[str, Value]], width: float, steps: int) -> Tuple[np.ndarray, List[str]]:
    rows, names = [], []
    for name, value in values:
        if isinstance(value, Spikes):
            rows.append(value.binned(width, steps * width) * 1000 / width)
            names += [f"{name} {n}".strip() for n in value.names]
        elif isinstance(value, Signal):
            count = max(1, int(round(width / value.dt)))
            use = steps * count
            v = value.values[:, :use]
            if v.shape[1] < use:
                v = np.pad(v, [(0, 0), (0, use - v.shape[1])], mode="edge")
            rows.append(v.reshape(len(v), steps, count).mean(axis=2) if abs(count * value.dt - width) < 1e-6 else value.at((np.arange(steps) + 0.5) * width))
            names += [f"{name} {n}".strip() for n in value.names]
        else:
            raise FlowError("To learn over time it needs signals or spikes. A table is learned by itself, without a second input.")
    return np.vstack(rows), names


def over_time(values: Sequence[Tuple[str, Value]], target: Signal, *, width: float = 0.0, back: float = 100.0, ahead: float = 0.0, way: str = "line", hidden: int = 24,
              part: float = 70.0, seed: int = 1, tell: Optional[Callable[[float], None]] = None) -> Learned:
    """Learn to say ``target`` from what the inputs did in the last ``back`` ms."""
    span = min([target.duration, *[v.duration for _, v in values]])                  # type: ignore[union-attr]
    width = width or max(target.dt, span / 5000)
    steps = int(span / width + 1e-9)
    if steps < 60:
        raise FlowError(f"There are only {steps} steps of {width:g} ms to learn from. Take a longer piece, or shorter steps.")
    x, names = _features(values, width, steps)
    y, _ = _features([("", target)], width, steps)
    shift = int(round(ahead / width))
    lags = np.unique(np.linspace(0, max(0, int(round(back / width))), min(12, int(round(back / width)) + 1)).astype(int))
    if len(names) * len(lags) > 3000:
        lags = lags[: max(1, 3000 // len(names))]
    first = int(lags.max()) + max(shift, 0)
    at = np.arange(first, steps)
    wide = np.concatenate([x[:, at - shift - lag] for lag in lags]).T
    truth = y[:, at].T
    cut = int(len(at) * min(max(part, 20.0), 95.0) / 100)
    if cut < 40 or len(at) - cut < 15:
        raise FlowError("There is too little to learn from and to test on. Take a longer piece.")
    w, b, _ = ridge(wide[:cut], truth[:cut])
    line = wide @ w + b
    straight = explained(truth[cut:], line[cut:])
    story: List[float] = []
    guess = line
    if way == "network":
        follow, story = network(wide[:cut], truth[:cut], int(hidden), seed, tell=tell)
        guess = follow(wide)
    weight = np.abs(w.reshape(len(lags), len(names), -1) * wide[:cut].std(axis=0).reshape(len(lags), len(names), 1)).sum(axis=(0, 2))
    full = np.full((truth.shape[1], steps), np.nan)
    full[:, at] = guess.T
    full[:, :first] = guess[:1].T
    order = np.argsort(-weight)[:12]
    return Learned(Signal(full, width, target.unit, list(target.names)), Signal(y, width, target.unit, list(target.names)), (at[0] + cut) * width,
                   explained(truth[cut:], guess[cut:]), [explained(truth[cut:, i:i + 1], guess[cut:, i:i + 1]) for i in range(truth.shape[1])],
                   straight if way == "network" else None, {names[i]: float(weight[i] / max(weight.sum(), 1e-300)) for i in order}, story)


@dataclass
class Sorted:
    """What came out of learning one column of a table."""

    kinds: List[str]                   # the classes, or empty for a number
    truth: np.ndarray
    guess: np.ndarray
    score: float                       # share that is right, or share explained
    chance: float
    grid: Optional[np.ndarray]
    weight: Dict[str, float]


def from_table(table: Table, column: str, *, way: str = "line", hidden: int = 24, parts: int = 5, seed: int = 1) -> Sorted:
    """Learn one column from the others. Every row is guessed by a rule that has not seen it."""
    wanted = table[column]
    inputs = [k for k in table.numbers() if k != column]
    if not inputs:
        raise FlowError("The table needs at least one other column with numbers to learn from.")
    x = np.array([table[k] for k in inputs], dtype=float).T
    good = np.isfinite(x).all(axis=1)
    words = wanted.dtype.kind not in "fiu" or (wanted.dtype.kind in "iu" and len(np.unique(wanted)) <= 10)
    if not words:
        good &= np.isfinite(wanted.astype(float))
    x, wanted = x[good], wanted[good]
    if len(x) < 4 * parts:
        raise FlowError(f"{len(x)} complete rows are too few to learn from and to test on. Give at least {4 * parts}.")
    kinds = [str(k) for k in np.unique(wanted.astype(str))] if words else []
    y = np.array([[float(str(v) == k) for k in kinds] for v in wanted.astype(str)]) if words else wanted.astype(float)[:, None]
    if words and len(kinds) < 2:
        raise FlowError(f"Every row has the same {column}, so there is nothing to learn.")
    order = np.random.default_rng(seed).permutation(len(x))
    out = np.empty_like(y)
    for k in range(parts):
        test = order[k::parts]
        seen = np.setdiff1d(order, test)
        mx, sx = x[seen].mean(axis=0), x[seen].std(axis=0) + 1e-9
        a, q = (x[seen] - mx) / sx, (x[test] - mx) / sx
        if way == "network":
            out[test] = network(a, y[seen], int(hidden), seed)[0](q)
        else:
            w, b, _ = ridge(a, y[seen])
            out[test] = q @ w + b
    w, _, _ = ridge((x - x.mean(axis=0)) / (x.std(axis=0) + 1e-9), y)
    weight = np.abs(w).sum(axis=1)
    named = {inputs[i]: float(weight[i] / max(weight.sum(), 1e-300)) for i in np.argsort(-weight)[:12]}
    if words:
        truth, guess = y.argmax(axis=1), out.argmax(axis=1)
        grid = np.zeros((len(kinds), len(kinds)))
        np.add.at(grid, (truth, guess), 1)
        return Sorted(kinds, truth, guess, float((truth == guess).mean()), float(np.bincount(truth).max() / len(truth)), grid / np.maximum(grid.sum(axis=1, keepdims=True), 1) * 100, named)
    return Sorted([], y[:, 0], out[:, 0], explained(y, out), 0.0, None, named)
