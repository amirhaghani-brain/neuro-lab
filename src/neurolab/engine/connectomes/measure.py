"""What a wiring diagram looks like as a network, and how much of that is more than chance."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from .diagram import Connectome, Links


def summary(c: Connectome) -> Dict[str, Any]:
    """The numbers that papers give first."""
    x, n = c.chemical, len(c)
    out, into = c.degree()
    sent, got = c.strength()
    return {"neurons": n, "connections": x.size, "count": float(x.count.sum()), "counted": c.counted, "gaps": c.electrical.size, "gap count": float(c.electrical.count.sum()),
            "chance": x.size / (n * (n - 1)) if n > 1 else 0.0, "out": float(out.mean()), "in": float(into.mean()), "most out": int(out.argmax()), "most in": int(into.argmax()),
            "returned": returned(x, n), "strongest": int(x.count.argmax()) if x.size else -1, "exciting": int((c.sign > 0).sum()), "calming": int((c.sign < 0).sum()), "unknown": int((c.sign == 0).sum()),
            "alone": int(((out + into + np.bincount(c.electrical.pre, minlength=n) + np.bincount(c.electrical.post, minlength=n)) == 0).sum())}


def returned(x: Links, n: int) -> float:
    """The share of connections that go both ways."""
    if not x.size:
        return 0.0
    there = x.pre.astype(np.int64) * n + x.post               # in order, because connections are kept that way
    back = np.sort(x.post.astype(np.int64) * n + x.pre)
    same = there[np.minimum(np.searchsorted(there, back), there.size - 1)] == back
    selves = int((x.pre == x.post).sum())
    return float(same.sum() - selves) / max(1, x.size - selves)


def largest_part(c: Connectome, both_ways: bool = True) -> np.ndarray:
    """The largest set of neurons in which every one can reach every other, along the connections (or in any direction)."""
    out, into = c.degree()
    left = np.ones(len(c), dtype=bool)
    best = np.zeros(0, dtype=int)
    while left.sum() > best.size:
        start = int(np.argmax(np.where(left, out * into if both_ways else out + into, -1)))
        if both_ways:
            part = (c.reach(start, 10_000, "to") >= 0) & (c.reach(start, 10_000, "from") >= 0)
        else:
            part = c.reach(start, 10_000, "both") >= 0
        if part.sum() > best.size:
            best = np.flatnonzero(part)
        left &= ~part
    return best


def clustering(c: Connectome) -> float:
    """How often two partners of a neuron are partners themselves, directions left aside. For up to 5,000 neurons."""
    n = len(c)
    if n > 5000:
        raise ValueError("this is worked out for up to 5,000 neurons. Cut out a circuit first")
    a = np.zeros((n, n), dtype=np.float32)
    a[c.chemical.pre, c.chemical.post] = 1
    a = np.maximum(a, a.T)
    np.fill_diagonal(a, 0)
    k = a.sum(1)
    many = k > 1
    return float(((a @ a) * a).sum(1)[many].dot(1 / (k[many] * (k[many] - 1))) / many.sum()) if many.any() else 0.0


def steps_apart(c: Connectome, seed: int = 1, tries: int = 60) -> float:
    """The mean number of connections on the shortest way from one neuron to another, from a sample of starting points."""
    rng = np.random.default_rng(seed)
    start = rng.permutation(len(c))[:tries]
    far = [d[d > 0] for d in (c.reach(int(s), 50) for s in start)]
    far = [d for d in far if d.size]
    return float(np.concatenate(far).mean()) if far else 0.0


def against_chance(c: Connectome, times: int = 10, seed: int = 1) -> List[Dict[str, Any]]:
    """Compare with the same neurons joined at random, with as many connections for each. A large z means: this is no accident."""
    tests = [("returned", "connections that go both ways", lambda d: returned(d.chemical, len(d)))]
    if len(c) <= 5000:
        tests += [("clustering", "partners that are partners of each other", clustering), ("steps", "connections on the shortest way", steps_apart)]
    here = {k: f(c) for k, _, f in tests}
    random: Dict[str, List[float]] = {k: [] for k in here}
    for i in range(times):
        other = c.scrambled(seed + i)
        for k, _, f in tests:
            random[k].append(f(other))
    rows = []
    for key, said, _ in tests:
        mean, sd = float(np.mean(random[key])), float(np.std(random[key], ddof=1)) if times > 1 else 0.0
        rows.append({"key": key, "what": said, "here": here[key], "random": mean, "spread": sd, "z": (here[key] - mean) / sd if sd > 0 else 0.0})
    return rows


__all__ = ["against_chance", "clustering", "largest_part", "returned", "steps_apart", "summary"]
