"""Spike sorting: from the voltage on a few wires to the spikes of single neurons.

An electrode outside the cells hears several neurons at once. Each has a shape of its own on
the wires, and that is what tells them apart. The steps: keep the band of spikes, make the noise
alike on every wire, find the troughs, describe each by a few numbers, group those, and then go
back to the signal with one template for each neuron, which also takes apart spikes that overlap.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import panels
from ..recording import Recording, Trace

BEFORE, AFTER = 0.7, 1.3  # ms around the trough
DEAD = 1.0                # ms: nothing fires twice within this


# -- the steps -----------------------------------------------------------------------------------------------------------


def band_gain(f: np.ndarray, rate: float, low: float, high: float) -> np.ndarray:
    return 1.0 / np.sqrt(1.0 + (low / np.maximum(f, 1e-9)) ** 8) / np.sqrt(1.0 + (f / min(high, 0.45 * rate)) ** 8)


def band_pass(x: np.ndarray, rate: float, low: float = 300.0, high: float = 6000.0) -> np.ndarray:
    """Keep the band of spikes, without shifting anything in time."""
    return shaped(x, rate, lambda f: band_gain(f, rate, low, high))


def level_out(z: np.ndarray, rate: float, low: float, high: float) -> np.ndarray:
    """Make the noise equally strong at every frequency of the band, with a size of 1 along any shape."""
    n = 1024
    starts = np.unique(np.linspace(0, z.shape[1] - n, 1500).astype(int))
    power = np.zeros(n // 2 + 1)
    for row in z:  # the middle one of many stretches, which spikes in a few of them do not move
        power += np.median(np.abs(np.fft.rfft(row[starts[:, None] + np.arange(n)] * np.hanning(n), axis=1)) ** 2, axis=0) / math.log(2) / (np.hanning(n) ** 2).sum()
    power = np.convolve(np.pad(power / len(z), 4, mode="edge"), np.full(9, 1 / 9), mode="valid")
    grid = np.fft.rfftfreq(n, 1.0 / rate)
    inside = (grid >= low) & (grid <= min(high, 0.45 * rate))
    floor = 0.05 * float(np.median(power[inside]))
    # The band was cut already, so its slopes are left as they are instead of being raised again.
    gain = np.where(inside, 1.0 / np.sqrt(np.maximum(power, floor)), 0.0)
    gain[grid < low] = gain[inside][0]
    gain[grid > min(high, 0.45 * rate)] = gain[inside][-1]
    return shaped(z, rate, lambda f: np.interp(f, grid, gain))


def shaped(x: np.ndarray, rate: float, gain_at: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """Filter in stretches, so long recordings fit in memory."""
    size, side = 1 << 18, int(rate * 0.05)
    out = np.empty_like(x)
    step = size - 2 * side
    gain = gain_at(np.fft.rfftfreq(size, 1.0 / rate))
    padded = np.pad(x, [(0, 0), (side, side + step)], mode="constant")
    padded[:, :side], padded[:, side + x.shape[1]:side + x.shape[1] + side] = x[:, :1], x[:, -1:]
    for begin in range(0, x.shape[1], step):
        piece = padded[:, begin:begin + size]
        if piece.shape[1] < size:
            piece = np.pad(piece, [(0, 0), (0, size - piece.shape[1])])
        clean = np.fft.irfft(np.fft.rfft(piece - piece.mean(axis=1, keepdims=True), axis=1) * gain, size, axis=1)
        take = min(step, x.shape[1] - begin)
        out[:, begin:begin + take] = clean[:, side:side + take]
    return out


def spread_of(x: np.ndarray) -> np.ndarray:
    """The size of the noise on every channel, blind to spikes."""
    skip = max(1, x.shape[1] // 400_000)
    return np.maximum(np.median(np.abs(x[:, ::skip]), axis=1) / 0.6745, 1e-12)


def whitener(x: np.ndarray, noise: np.ndarray) -> np.ndarray:
    """What makes the noise equal and independent on every channel, from moments without spikes."""
    skip = max(1, x.shape[1] // 400_000)
    z = x[:, ::skip] / noise[:, None]
    calm = np.abs(z).max(axis=0) < 3.5
    cov = np.cov(z[:, calm]) if calm.sum() > 1000 and len(x) > 1 else np.eye(len(x))
    cov = np.atleast_2d(cov) + 1e-3 * np.eye(len(x))
    size, axes = np.linalg.eigh(cov)
    return (axes / np.sqrt(size)) @ axes.T / noise[None]


def troughs(z: np.ndarray, dt: float, level: float) -> np.ndarray:
    """Samples where some channel dips below ``level`` times the noise, and nothing deeper is near."""
    deep = z.min(axis=0)
    at = np.flatnonzero(deep < -level)
    if not at.size:
        return at
    reach = max(1, int(0.4 / dt))
    at = at[(at > reach) & (at < deep.size - reach - 1)]
    keep = np.ones(at.size, dtype=bool)
    for shift in range(1, reach + 1):
        keep &= (deep[at] <= deep[at - shift]) & (deep[at] < deep[at + shift])
        if shift % 4 == 0:
            at, keep = at[keep], keep[keep]
    return at[keep]


def cut(z: np.ndarray, at: np.ndarray, dt: float, guide: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The pieces around each trough, moved so that the trough itself is centred between the samples too.

    ``guide`` is the signal that tells where the trough is, if that is another one.
    """
    lo, hi = int(round(BEFORE / dt)), int(round(AFTER / dt))
    # The depth on all wires together. One wire alone would do, but which one is deepest changes from spike to spike.
    g = -(np.minimum(z if guide is None else guide, 0.0) ** 2).sum(axis=0)
    at = at[(at >= lo + 8) & (at < z.shape[1] - hi - 8)]
    at = np.unique(at - 3 + g[at[:, None] + np.arange(-3, 4)].argmin(axis=1))
    a, b, c = g[at - 1], g[at], g[at + 1]
    bend = a - 2 * b + c
    shift = np.clip(np.where(np.abs(bend) > 1e-12, 0.5 * (a - c) / np.where(bend == 0, 1, bend), 0.0), -0.5, 0.5)
    pieces = z[:, at[:, None] + np.arange(-lo - 2, hi + 3)].transpose(1, 0, 2)
    # Cubic interpolation at the shifted samples.
    s = shift[:, None, None]
    p0, p1, p2, p3 = pieces[:, :, :-3], pieces[:, :, 1:-2], pieces[:, :, 2:-1], pieces[:, :, 3:]
    u = np.where(s >= 0, s, s + 1.0)

    def cubic(q0: np.ndarray, q1: np.ndarray, q2: np.ndarray, q3: np.ndarray) -> np.ndarray:
        return q1 + 0.5 * u * (q2 - q0 + u * (2 * q0 - 5 * q1 + 4 * q2 - q3 + u * (3 * (q1 - q2) + q3 - q0)))

    whole = cubic(p0, p1, p2, p3)       # value at index i + 1 + u
    n = lo + hi + 1
    ahead, behind = whole[:, :, 1:1 + n], whole[:, :, 0:n]
    return at, shift, np.where(s >= 0, ahead, behind)


def describe(pieces: np.ndarray, quiet: np.ndarray, most: int = 14) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A few numbers for each spike: the directions in which spikes differ more than noise does, with the noise made 1 in each.

    Also gives the same numbers for a flat signal, which is where a spike of size zero would be, and
    the way in which each spike would move if it were cut out one sample later.
    """
    flat, hush = pieces.reshape(len(pieces), -1), quiet.reshape(len(quiet), -1)
    middle = flat.mean(axis=0)
    sample = flat if len(flat) <= 20_000 else flat[np.random.default_rng(0).choice(len(flat), 20_000, replace=False)]
    size, axes = np.linalg.eigh((sample - middle).T @ (sample - middle) / len(sample))
    order = np.argsort(-size)[:most]
    kept = order[size[order] > 1.4 * np.mean((hush @ axes[:, order]) ** 2, axis=0)]
    axes = axes[:, kept if kept.size else order[:2]]
    cov = np.atleast_2d(np.cov((hush @ axes).T)) + 1e-6 * np.eye(axes.shape[1])
    fix = np.linalg.inv(np.linalg.cholesky(cov)).T
    turn = axes @ fix
    return (flat - middle) @ turn, -middle @ turn, np.gradient(pieces, axis=2).reshape(len(pieces), -1) @ turn


def _centres(x: np.ndarray, count: int, rng: np.random.Generator) -> np.ndarray:
    """k-means with well spread starts: which centre each point belongs to."""
    centres = [x[rng.integers(len(x))]]
    near = ((x - centres[0]) ** 2).sum(axis=1)
    for _ in range(count - 1):
        centres.append(x[rng.choice(len(x), p=near / near.sum())] if near.sum() > 0 else x[rng.integers(len(x))])
        near = np.minimum(near, ((x - centres[-1]) ** 2).sum(axis=1))
    c = np.array(centres)
    label = np.full(len(x), -1)
    for _ in range(40):
        new = ((x ** 2).sum(axis=1)[:, None] - 2 * x @ c.T + (c ** 2).sum(axis=1)).argmin(axis=1)
        if (new == label).all():
            break
        label = new
        for k in range(count):
            if (label == k).any():
                c[k] = np.median(x[label == k], axis=0)
    return label


def apart(a: np.ndarray, b: np.ndarray, slope: Optional[np.ndarray] = None) -> float:
    """The distance between two shapes, once one may be up to a quarter larger or smaller. Neurons in a burst shrink like that.

    With the ``slope`` of the shape, a shift of up to a sample and a half does not count either.
    """
    s = float(np.clip(a @ b / max(a @ a, 1e-12), 0.75, 1.33))
    r = float(np.clip(a @ b / max(b @ b, 1e-12), 0.75, 1.33))
    rest = min(b - s * a, a - r * b, key=np.linalg.norm)
    if slope is not None:
        rest = rest - np.clip(rest @ slope / max(slope @ slope, 1e-12), -1.5, 1.5) * slope
    return float(np.linalg.norm(rest))


def group(x: np.ndarray, zero: np.ndarray, slopes: np.ndarray, seed: int = 1, least: int = 20, close: float = 2.5) -> np.ndarray:
    """Which spikes belong together.

    The noise is known, so every neuron is a cloud of a known size, a little stretched because its
    spikes vary in height, and because noise moves the point where each is cut out. It starts with too many clouds. Those that share one neuron drift
    together while the fit goes on, and are joined once they are ``close``.
    """
    rng = np.random.default_rng(seed)
    if len(x) < 2 * least:
        return np.zeros(len(x), dtype=int)
    y, dims, vary = x - zero, x.shape[1], 0.10 ** 2  # from here on, the length of a point is the size of the spike
    size2 = (y ** 2).sum(axis=1)
    label = _centres(y, int(np.clip(len(y) // 40, 4, 40)), rng)
    keys = [k for k in np.unique(label) if (label == k).sum() >= 4]
    mid = np.array([y[label == k].mean(axis=0) for k in keys])
    tilt = np.array([slopes[label == k].mean(axis=0) for k in keys])
    part = np.array([(label == k).mean() for k in keys])
    late = 0.5 ** 2  # samples
    wide = 1.15  # clouds are a little larger than the noise alone, as shapes are never sampled at quite the same moment
    nowhere = -0.5 * (dims + 5.0 * math.sqrt(2.0 * dims)) - math.log(50.0)  # a spike this far from all clouds belongs to none

    def chance() -> np.ndarray:
        length = (mid ** 2).sum(axis=1)
        cast = y @ mid.T
        far = size2[:, None] - 2 * cast + length
        # A shape and its slope are at right angles, so the two directions can be loosened one by one.
        steep = (tilt ** 2).sum(axis=1)
        far -= vary * (cast - length) ** 2 / (1.0 + vary * length)
        far -= late * (y @ tilt.T - (mid * tilt).sum(axis=1)) ** 2 / (1.0 + late * steep)
        out = np.log(part) - 0.5 * np.maximum(far, 0.0) / wide - 0.5 * np.log(1.0 + vary * length) - 0.5 * np.log(1.0 + late * steep)
        return np.column_stack([out, np.full(len(y), nowhere / wide)])

    for round_ in range(80):
        for _ in range(5):
            log = chance()
            share = np.exp(log - log.max(axis=1, keepdims=True))
            share /= share.sum(axis=1, keepdims=True)
            weight = share[:, :-1].sum(axis=0) + 1e-9
            before, mid = mid, (share[:, :-1].T @ y) / weight[:, None]
            tilt = (share[:, :-1].T @ slopes) / weight[:, None]
            part = weight / len(y)
        held = weight >= 0.5 * least
        moved = float(np.abs(mid - before).max()) if held.all() else 1.0
        mid, part, tilt = mid[held], part[held], tilt[held]
        joined = False
        while len(mid) > 1:
            gaps = [(apart(mid[i], mid[j], tilt[j]), i, j) for i in range(len(mid)) for j in range(i)]
            gap, i, j = min(gaps)
            if gap > close:
                break
            mid[j] = (part[i] * mid[i] + part[j] * mid[j]) / (part[i] + part[j])
            part[j] += part[i]
            mid, tilt, part, joined = np.delete(mid, i, axis=0), np.delete(tilt, i, axis=0), np.delete(part, i), True
        if not joined and held.all() and moved < 0.01:
            break
    label = chance().argmax(axis=1)
    out = np.full(len(x), -1)
    kept = [rows for k in range(len(mid)) if (rows := np.flatnonzero(label == k)).size >= least]
    for k, rows in enumerate(sorted(kept, key=lambda r: -r.size)):
        out[rows] = k
    return out


def match(z: np.ndarray, templates: np.ndarray, dt: float, level: float = 4.5, passes: int = 12, progress: Optional[Callable[[float], None]] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Explain the signal as a sum of templates: (samples, which template, amplitudes). The best match goes first and is taken out."""
    kinds, wires, n = templates.shape
    lo = int(round(BEFORE / dt))
    count = z.shape[1]
    power = (templates ** 2).sum(axis=(1, 2))
    size = 1 << 17
    step = size - n
    score = np.zeros((kinds, count))
    shapes = np.conj(np.fft.rfft(templates, size, axis=2))
    for begin in range(0, count, step):
        piece = z[:, begin:begin + size]
        got = np.fft.irfft((np.fft.rfft(piece, size, axis=1)[None] * shapes).sum(axis=1), size, axis=1)
        take = min(step, count - begin)
        score[:, begin:begin + take] = got[:, :take]
    score[:, max(0, count - n):] = 0.0
    cross = np.array([[sum(np.correlate(templates[a, c], templates[b, c], "full") for c in range(wires)) for b in range(kinds)] for a in range(kinds)])
    # cross[a, b, n - 1 + lag]: how much a spike of b, starting at s, adds to the score of a at s + lag... with the sign below.
    found_t, found_k, found_a = [], [], []
    reach = max(1, int(0.3 / dt))
    quiet = np.zeros((kinds, count), dtype=bool)
    lags = np.arange(-(n - 1), n)
    for round_ in range(passes):
        # By how much one more spike lowers the squared error, with an amplitude near 1.
        amp = np.clip(score / power[:, None], 0.75, 1.3)
        gain = 2 * amp * score - amp ** 2 * power[:, None] - 0.0
        gain[quiet] = 0.0
        best = gain.max(axis=0)
        at = np.flatnonzero(best > level ** 2)
        if not at.size:
            break
        at = at[(at > n + reach) & (at < count - 2 * n - reach)]
        keep = np.ones(at.size, dtype=bool)
        for shift in range(1, n):
            keep &= (best[at] >= best[at - shift]) & (best[at] > best[at + shift])
            if shift % 8 == 0:
                at, keep = at[keep], keep[keep]
        at = at[keep]
        if not at.size:
            break
        kind = gain[:, at].argmax(axis=0)
        ok = gain[kind, at] > 0.45 * power[kind]
        quiet[kind[~ok], at[~ok]] = True
        at, kind = at[ok], kind[ok]
        if not at.size:
            continue
        a = amp[kind, at]
        found_t.append(at)
        found_k.append(kind)
        found_a.append(a)
        for b in range(kinds):
            mine = kind == b
            if mine.any():
                where = at[mine][:, None] + lags
                for target in range(kinds):
                    np.subtract.at(score[target], where, a[mine][:, None] * cross[b, target][::-1][None])
        dead = int(DEAD / dt)
        spots = at[:, None] + np.arange(-dead, dead + 1)
        quiet[np.repeat(kind, spots.shape[1]), np.clip(spots, 0, count - 1).ravel()] = True
        if progress:
            progress((round_ + 1) / passes)
    if not found_t:
        return np.empty(0, dtype=int), np.empty(0, dtype=int), np.empty(0)
    t, k, a = np.concatenate(found_t) + lo, np.concatenate(found_k), np.concatenate(found_a)
    order = np.argsort(t)
    return t[order], k[order], a[order]


# -- the whole way ----------------------------------------------------------------------------------------------------------


def contamination(train: np.ndarray, duration: float, dead: float = 2.0) -> float:
    """The share of spikes that belong to somebody else, from intervals that no neuron can make (Hill et al. 2011)."""
    if train.size < 2:
        return 0.0
    wrong = float((np.diff(train) < dead).sum())
    c = wrong * duration / (2 * dead * train.size ** 2)
    return 0.5 if c >= 0.25 else float((1 - math.sqrt(1 - 4 * c)) / 2)


def agreement(a: np.ndarray, b: np.ndarray, window: float = 0.6) -> int:
    """Spikes that two trains share."""
    i = j = hits = 0
    while i < a.size and j < b.size:
        if abs(a[i] - b[j]) <= window:
            hits += 1
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return hits


def sort(rec: Recording, *, level: float = 4.5, low: float = 300.0, high: float = 6000.0, seed: int = 1, progress: Optional[Callable[[float], None]] = None) -> Recording:
    """Find the neurons in a recording from outside the cells. The answer holds their spikes, so other tools can go on with it."""
    trace = next((rec.trace(n) for n in ("extracellular", "voltage", "lfp", "signal") if rec.trace(n) is not None), None) or (rec.traces[0] if rec.traces else None)
    if trace is None:
        raise ValueError("Sorting needs the raw signal, and this recording only has spikes")
    if trace.dt > 0.2:
        raise ValueError(f"The signal has only {1000 / trace.dt:,.0f} samples a second. Spikes need 5,000 or more, and 20,000 is usual")
    if np.median(trace.data) < -30:
        raise ValueError("This was recorded inside a cell, so there is nothing to sort. Try: lab open")
    tell = progress or (lambda x: None)
    dt = trace.dt
    x = band_pass(trace.data, 1000.0 / dt, low, high)
    tell(0.15)
    noise = spread_of(x)
    if (noise < 1e-9).all():
        raise ValueError("The signal is flat in the band of spikes")
    turn = whitener(x, noise)
    z = turn @ x
    z /= spread_of(z)[:, None]
    at = troughs(z, dt, level)
    if at.size < 40:
        raise ValueError(f"Only {at.size} spikes stand {level:g} times above the noise. Lower --level, or check the recording")
    guide, z = z, level_out(z, 1000.0 / dt, low, high)
    at, _, pieces = cut(z, at, dt, guide)
    tell(0.3)
    few = np.arange(len(at)) if len(at) <= 30_000 else np.sort(np.random.default_rng(seed).choice(len(at), 30_000, replace=False))
    rng = np.random.default_rng(seed)
    calm = rng.integers(200, z.shape[1] - 200, 6000)
    calm = calm[np.abs(at[np.clip(np.searchsorted(at, calm), 0, at.size - 1)] - calm) > 3 / dt]
    calm = calm[np.abs(at[np.clip(np.searchsorted(at, calm) - 1, 0, at.size - 1)] - calm) > 3 / dt]
    if calm.size < 300:
        raise ValueError("There is hardly a moment without spikes. Raise --level")
    lo, hi = int(round(BEFORE / dt)), int(round(AFTER / dt))
    marks, zero, slopes = describe(pieces[few], z[:, calm[:, None] + np.arange(-lo, hi + 1)].transpose(1, 0, 2))
    label = group(marks, zero, slopes, seed)
    kinds = label.max() + 1
    if kinds < 1:
        raise ValueError("The spikes form no clear groups. A longer recording may help")
    templates = np.array([np.median(pieces[few][label == k], axis=0) for k in range(kinds)])
    tell(0.5)
    t, k, amp = match(z, templates, dt, level, progress=lambda p: tell(0.5 + 0.35 * p))
    # Once more with better shapes, and without groups that were only overlaps of others.
    alive = [j for j in range(kinds) if (k == j).sum() >= 20]
    lone = np.minimum(np.diff(t, prepend=-10 ** 9), np.diff(t, append=10 ** 12)) > (lo + hi)
    better = []
    for j in alive:
        rows = t[(k == j) & lone] if ((k == j) & lone).sum() >= 20 else t[k == j]
        rows = rows[(rows > lo) & (rows < z.shape[1] - hi - 1)][:4000]
        better.append(np.median(z[:, rows[:, None] + np.arange(-lo, hi + 1)], axis=1))
    better = _distinct(better)
    if not better:
        raise ValueError("No group kept enough spikes. A longer recording may help")
    t, k, amp = match(z, np.array(better), dt, level, progress=lambda p: tell(0.85 + 0.15 * p))
    k = _join(t, k, np.array(better), dt, z.shape[1])
    return _judge(rec, trace, x, z, noise, t, k, amp, np.array(better), level)


def alike(a: np.ndarray, b: np.ndarray, reach: int = 4) -> float:
    """The distance between two templates in units of the noise, whatever small shift or change of size separates them."""
    return min(apart(np.roll(a, shift, axis=1).ravel(), b.ravel()) for shift in range(-reach, reach + 1))


def _distinct(shapes: List[np.ndarray]) -> List[np.ndarray]:
    """Leave out shapes that are a copy of another one."""
    out: List[np.ndarray] = []
    for s in shapes:
        if all(alike(s, q) > 2.0 for q in out):
            out.append(s)
    return out


def _join(t: np.ndarray, k: np.ndarray, shapes: np.ndarray, dt: float, samples: int) -> np.ndarray:
    """Join two units when their shapes are close and they never fire together: then they were one neuron.

    Two neurons fire within 2 ms of each other now and then by chance. One neuron never does.
    """
    k = k.copy()
    pairs = sorted((alike(shapes[a], shapes[b]), a, b) for a in range(len(shapes)) for b in range(a))
    dead = 2.0 / dt
    for gap, a, b in pairs:
        if gap > 5.0:
            break
        one, two = t[k == a], t[k == b]
        if not one.size or not two.size:
            continue
        expected = 2 * dead * one.size * two.size / samples
        near = np.searchsorted(two, one + dead) - np.searchsorted(two, one - dead)
        if (expected >= 6 and near.sum() < 0.3 * expected) or (expected < 6 and gap < 2.5):
            k[k == a] = b
    return k


def _judge(rec: Recording, trace: Trace, x: np.ndarray, z: np.ndarray, noise: np.ndarray, t: np.ndarray, k: np.ndarray, amp: np.ndarray, shapes: np.ndarray, level: float) -> Recording:
    dt, duration = trace.dt, rec.duration
    lo, hi = int(round(BEFORE / dt)), int(round(AFTER / dt))
    order = sorted(range(len(shapes)), key=lambda j: -int((k == j).sum()))
    order = [j for j in order if (k == j).sum() >= 10]
    trains = [t[k == j] * dt for j in order]
    clock = np.arange(-lo, hi + 1) * dt
    names = [f"unit {n + 1}" for n in range(len(order))]
    rows, waves, verdicts, bests = [], [], [], []
    for n, j in enumerate(order):
        at = t[k == j]
        at = at[(at > lo) & (at < x.shape[1] - hi - 1)][:3000]
        cutout = x[:, at[:, None] + np.arange(-lo, hi + 1)]
        mean = cutout.mean(axis=1)
        wire = int(mean.min(axis=1).argmin())
        bests.append(wire)
        size = float(-mean[wire].min())
        ratio = size / noise[wire]
        # How far is the nearest other unit, in units of the noise along the line between them?
        near = min((alike(shapes[j], shapes[q]) for q in order if q != j), default=99.0)
        foreign = contamination(trains[n], duration)
        short = float((np.diff(trains[n]) < 2.0).mean()) if trains[n].size > 1 else 0.0
        third = np.histogram(trains[n], bins=10, range=(0, duration))[0]
        present = float((third > 0.1 * third.mean()).mean())
        verdict = "single neuron" if foreign < 0.1 and ratio > 5 and near > 4 else "mixed" if ratio > 3.5 else "noise"
        dip = int(mean[wire].argmin())
        width = float((dip + int(mean[wire][dip:].argmax()) - dip) * dt)
        rows.append([names[n], int((k == j).sum()), trains[n].size / duration * 1000.0, size, ratio, width, 100 * short, 100 * foreign, near, 100 * present, verdict])
        verdicts.append(verdict)
        waves.append((mean, cutout[wire].std(axis=1) if cutout[wire].ndim == 2 and cutout[wire].shape[1] == clock.size else None, wire))
    good = sum(v == "single neuron" for v in verdicts)
    unit = trace.unit or "signal"
    said = [f"{len(order)} units came out of {x.shape[0]} channel{'s' if x.shape[0] > 1 else ''} and {duration / 1000:.0f} seconds, with {t.size:,} spikes. {good} look like single neurons."]
    key: List[List[Any]] = [["Units", len(order), ""], ["Single neurons", good, ""], ["Spikes", int(t.size), ""], ["Noise", float(np.median(noise)), unit]]
    shown = []
    truth = rec.meta.get("truth")
    data: Dict[str, Any] = {"units": rows}
    if truth:
        score = against_truth(trains, truth)
        data["truth"] = score
        found = [r for r in score if r[4] >= 0.8]
        said.append(f"The true answer is known here: {len(found)} of the {len(score)} neurons were found with 80% of their spikes right or more. On average {np.mean([r[4] for r in score]):.0%} are right.")
        key.insert(2, ["Right on average", 100 * float(np.mean([r[4] for r in score])), "%"])
        shown.append(panels.table("Compared with the truth", ["Neuron", "Unit", "Missed (%)", "False (%)", "Right"], [[f"neuron {a + 1}", names[b] if b >= 0 else "not found", 100 * m, 100 * f, g] for a, b, m, f, g in score],
                                  note="Right counts spikes found, divided by all spikes that are in either list."))
    lines = [panels.line(f"{names[n]}, wire {w + 1}", clock, mean[w]) for n, (mean, _, w) in enumerate(waves[:4])]
    shown.insert(0, panels.xy("The shape of each unit", lines, "Time (ms)", unit, note="Average on the channel where it is largest. The first four units." if len(waves) > 4 else "Average on the channel where it is largest."))
    # A second of signal with the sorted spikes under it.
    begin = int(np.clip(np.median(t), 0, max(0, x.shape[1] - int(200 / dt))))
    end = min(x.shape[1], begin + int(200 / dt))
    busy = int(np.bincount(bests).argmax())
    shown.append(panels.xy(f"200 ms of channel {busy + 1}, with the band of spikes only", [panels.line("signal", np.arange(begin, end) * dt, x[busy, begin:end])], "Time (ms)", unit,
                           marks=[{"y": -level * float(noise[busy]), "label": "threshold"}]))
    shown.append(panels.raster("The same 200 ms, sorted", [tr[(tr >= begin * dt) & (tr < end * dt)] for tr in trains], names=names, colors=[min(n, 4) for n in range(len(trains))], span=(begin * dt, end * dt)))
    if len(order) > 1:
        flat = shapes[order].reshape(len(order), -1)
        axes = np.linalg.svd(flat - flat.mean(axis=0), full_matrices=False)[2][:2]
        dots = []
        for n, j in enumerate(order[:5]):
            at = t[k == j]
            at = at[(at > lo) & (at < z.shape[1] - hi - 1)]
            at = at[:: max(1, at.size // 300)]
            points = z[:, at[:, None] + np.arange(-lo, hi + 1)].transpose(1, 0, 2).reshape(at.size, -1) @ axes.T
            dots.append(panels.line(names[n], points[:, 0], points[:, 1], style="dots", **({"color": "soft"} if n > 3 else {})))
        shown.append(panels.xy("How far apart the units are", dots, "First difference between the shapes", "Second difference", square=True, note="Each dot is one spike. Clouds that touch are hard to tell apart."))
    shown.append(panels.table("Every unit", ["Unit", "Spikes", "Rate (Hz)", f"Size ({unit})", "Size / noise", "Trough to peak (ms)", "Under 2 ms (%)", "Foreign (%)", "Distance", "Present (%)", "Verdict"], rows,
                              note="Foreign: spikes of others, estimated from intervals that no neuron can make. Distance: to the most similar unit, in units of the noise."))
    out = panels.analysis(f"{rec.name}: sorted", said, shown, key=key, tool="sort", duration=duration, data=data,
                          notes=["A single neuron has few intervals under 2 ms, a size over 5 times the noise and a distance over 4. Look at the others before you use them."],
                          reference="Quiroga et al. 2004, Neural Computation 16:1661-1687; Hill et al. 2011, J. Neuroscience 31:8699-8705; Yger et al. 2018, eLife 7:e34518 (template matching)")
    flat_t, flat_i = np.concatenate(trains), np.concatenate([np.full(tr.size, n) for n, tr in enumerate(trains)])
    by = np.argsort(flat_t, kind="stable")
    out.spike_times, out.spike_ids, out.units, out.unit_labels = flat_t[by], flat_i[by].astype(int), len(trains), names
    return out


def against_truth(trains: Sequence[np.ndarray], truth: Any) -> List[List[Any]]:
    """For every true neuron: the unit that fits best, the share missed, the share that is false, and the share that is right."""
    times, ids = np.asarray(truth["times"], dtype=float), np.asarray(truth["ids"], dtype=int)
    real = [times[ids == k] for k in range(int(ids.max()) + 1)]
    hits = np.array([[agreement(a, b) for b in trains] for a in real])
    right = np.array([[hits[i, j] / max(1, a.size + b.size - hits[i, j]) for j, b in enumerate(trains)] for i, a in enumerate(real)])
    out = [[i, -1, 1.0, 0.0, 0.0] for i in range(len(real))]
    left = right.copy()
    for _ in range(min(left.shape)):
        i, j = np.unravel_index(int(left.argmax()), left.shape)
        if left[i, j] <= 0.05:
            break
        out[i] = [int(i), int(j), float(1 - hits[i, j] / real[i].size), float(1 - hits[i, j] / trains[j].size), float(right[i, j])]
        left[i, :], left[:, j] = -1, -1
    return out
