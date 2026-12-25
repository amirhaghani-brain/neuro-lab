"""The shape of a neuron: grown by a rule, or read from a file of a real one.

A shape is a tree of points. Each point has a place in micrometres, a radius, a
parent, and the part of the cell it belongs to. That is what an SWC file holds,
the format in which laboratories share neurons that were traced under a
microscope, so a real neuron drops in where a grown one would be.

Grown shapes follow one idea (Cuntz et al. 2010): a dendrite connects its
targets with as little cable as it can, without making the way to the cell body
too long. Targets are scattered where such a neuron looks for its inputs, and
they are joined one by one, always taking the cheapest next step. Diameters
follow Rall's rule: at a branch point, the 3/2 powers of the daughters add up to
the 3/2 power of the parent. A grown neuron is a likely shape, not a real cell.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

SOMA, AXON, BASAL, APICAL = 1, 2, 3, 4          # the numbers that SWC files use
START, INTERNODE, NODE = 5, 6, 7                # and three more for the parts of an axon
PARTS = {SOMA: "soma", AXON: "axon", BASAL: "dendrite", APICAL: "apical", START: "start of the axon",
         INTERNODE: "myelin", NODE: "node"}
CUNTZ = "Cuntz et al. 2010, PLoS Computational Biology 6:e1000877"


@dataclass
class Shape:
    """A neuron as a tree of points. The first point is the cell body and has parent -1."""

    name: str
    points: np.ndarray      # n x 3, in micrometres; the cell body is at the origin and "up" is z
    radius: np.ndarray      # n
    parent: np.ndarray      # n, always smaller than the point's own number
    part: np.ndarray        # n
    note: str = ""

    def __len__(self) -> int:
        return len(self.points)

    @property
    def lengths(self) -> np.ndarray:
        """The length of the piece between each point and its parent."""
        out = np.sqrt(((self.points - self.points[np.maximum(self.parent, 0)]) ** 2).sum(axis=1))
        out[self.parent < 0] = 0.0
        return out

    @property
    def path(self) -> np.ndarray:
        """How far each point is from the cell body, along the branches."""
        out, step = np.zeros(len(self)), self.lengths
        for i in range(1, len(self)):
            out[i] = out[self.parent[i]] + step[i]
        return out

    def order(self) -> np.ndarray:
        """How many times the branch has split on the way to each point."""
        kids = np.bincount(self.parent[1:], minlength=len(self))
        out = np.zeros(len(self), dtype=int)
        for i in range(1, len(self)):
            p = self.parent[i]
            out[i] = out[p] + (1 if p > 0 and kids[p] > 1 else 0)
        return out

    def tips(self) -> np.ndarray:
        kids = np.bincount(self.parent[1:], minlength=len(self))
        return np.nonzero(kids == 0)[0]


# -- growing ---------------------------------------------------------------------------------------------

def _connect(root: np.ndarray, targets: np.ndarray, balance: float, limit: float = np.inf) -> Tuple[np.ndarray, np.ndarray]:
    """Join targets to a root, always the pair with the least new cable plus ``balance`` times the way home."""
    pts = np.vstack([root[None], targets])
    n = len(pts)
    parent, path = np.full(n, -1), np.zeros(n)
    near = np.sqrt(((targets - root) ** 2).sum(axis=1))
    cost, best = near + 0.0, np.zeros(n - 1, dtype=int)
    open_, order, splits = np.ones(n - 1, dtype=bool), [0], np.zeros(n, dtype=int)
    for _ in range(n - 1):
        k = int(np.argmin(np.where(open_, cost, np.inf)))
        if not np.isfinite(cost[k]):
            break
        i, p = k + 1, best[k]
        open_[k] = False
        parent[i], path[i] = p, path[p] + np.sqrt(((pts[i] - pts[p]) ** 2).sum())
        splits[p] += 1
        order.append(i)
        gap = np.sqrt(((targets - pts[i]) ** 2).sum(axis=1))
        gap[gap > limit] = np.inf
        fresh = gap + balance * path[i]
        better = open_ & (fresh < cost)
        cost[better], best[better] = fresh[better], i
        if splits[p] >= 2 and p > 0:
            # A branch splits in two, not in five: whoever counted on this point must look again.
            lost = np.nonzero(open_ & (best == p))[0]
            free = np.array([j for j in order if splits[j] < 2 or j == 0])
            for m in lost:
                d = np.sqrt(((pts[free] - targets[m]) ** 2).sum(axis=1)) + balance * path[free]
                j = int(np.argmin(d))
                cost[m], best[m] = d[j], free[j]
    keep = np.array(order)
    back = np.full(n, -1)
    back[keep] = np.arange(len(keep))
    return pts[keep], np.where(parent[keep] >= 0, back[parent[keep]], -1)


def _wiggle(a: np.ndarray, b: np.ndarray, rng: np.random.Generator, step: float, rough: float) -> np.ndarray:
    """Points from a to b that wander a little, as real branches do."""
    far = float(np.sqrt(((b - a) ** 2).sum()))
    n = max(1, int(round(far / step)))
    t = np.arange(1, n + 1) / n
    line = a + (b - a) * t[:, None]
    if n > 2:
        walk = np.cumsum(rng.normal(size=(n, 3)), axis=0)
        walk -= t[:, None] * walk[-1]
        line = line + walk * rough * step * 0.5
    return line


class _Grower:
    def __init__(self, seed: int):
        self.rng = np.random.default_rng(seed)
        self.p: List[np.ndarray] = [np.zeros(3)]
        self.r: List[float] = [8.0]
        self.up: List[int] = [-1]
        self.part: List[int] = [SOMA]

    def add(self, at: Sequence[float], radius: float, parent: int, part: int) -> int:
        self.p.append(np.asarray(at, dtype=float))
        self.r.append(float(radius))
        self.up.append(parent)
        self.part.append(part)
        return len(self.p) - 1

    def line(self, parent: int, to: Sequence[float], radius: Callable[[float], float], part: int, step: float = 10.0,
             rough: float = 0.25) -> int:
        a, last = self.p[parent], parent
        spots = _wiggle(a, np.asarray(to, dtype=float), self.rng, step, rough)
        for k, q in enumerate(spots):
            last = self.add(q, radius((k + 1) / len(spots)), last, part)
        return last

    def tree(self, parent: int, targets: np.ndarray, balance: float, thin: float, part: int, step: float = 10.0,
             rough: float = 0.25, thick: float = 9.0, limit: float = np.inf) -> List[int]:
        """Grow a branching tree from a point to targets, with Rall's diameters."""
        pts, up = _connect(self.p[parent], targets, balance, limit)
        kids: Dict[int, List[int]] = {}
        for i in range(1, len(pts)):
            kids.setdefault(int(up[i]), []).append(i)
        power = np.zeros(len(pts))
        for i in range(len(pts) - 1, 0, -1):     # children always come after their parent
            power[i] = max(power[i], thin ** 1.5)
            power[up[i]] += power[i] * 0.94      # the taper of a real branch: a little is lost on the way
        size = np.minimum(power ** (2 / 3), thick)
        place, tips = {0: parent}, []
        for i in range(1, len(pts)):
            a, r1 = place[int(up[i])], size[i]
            place[i] = self.line(a, pts[i], lambda t, r1=r1: r1, part, step, rough)
            if i not in kids:
                tips.append(place[i])
        return tips

    def shape(self, name: str, note: str) -> Shape:
        return Shape(name, np.array(self.p), np.array(self.r), np.array(self.up), np.array(self.part), note)


def _cloud(rng: np.random.Generator, n: int, inside: Callable[[np.ndarray], np.ndarray], box: Sequence[float]) -> np.ndarray:
    """Points scattered in a region, given by a test, but never too close together."""
    size = np.asarray(box, dtype=float)
    out = np.empty((0, 3))
    while len(out) < n * 4:
        q = rng.uniform(-1, 1, (n * 12, 3)) * size
        out = np.vstack([out, q[inside(q)]])
    keep = [0]
    for i in range(1, len(out)):                 # each time the most lonely of a few candidates: an even spread
        if len(keep) >= n:
            break
        tries = rng.integers(0, len(out), 6)
        gap = ((out[tries][:, None] - out[keep][None]) ** 2).sum(axis=2).min(axis=1)
        keep.append(int(tries[int(np.argmax(gap))]))
    return out[np.unique(keep)]


def _axon(g: _Grower, base: Sequence[float], toward: Sequence[float], length: float, wrapped: bool = True, branches: int = 3,
          sheath: float = 90.0, radius: float = 0.55) -> None:
    """The start of the axon, then sheaths of myelin with bare nodes between them, and a few side branches."""
    way = np.asarray(toward, dtype=float)
    way /= np.sqrt((way ** 2).sum())
    here = g.add(base, 1.3, 0, START)
    here = g.line(here, np.asarray(base) + way * 14, lambda t: 1.3 - 0.5 * t, START, 5.0, 0.05)
    here = g.line(here, np.asarray(base) + way * 44, lambda t: 0.75 - 0.15 * t, START, 6.0, 0.05)
    gone, k, side = 44.0, 0, np.zeros(3)
    if not wrapped:
        g.line(here, np.asarray(base) + way * length, lambda t: radius * (1 - 0.4 * t), AXON, 12.0, 0.35)
        return
    while gone < length:
        side = 0.8 * side + g.rng.normal(size=3) * 5.0 * (1 - np.abs(way))
        here = g.line(here, g.p[here] + way * sheath + side, lambda t: radius, INTERNODE, 15.0, 0.08)
        here = g.add(g.p[here] + way * 1.5, radius * 0.9, here, NODE)
        gone, k = gone + sheath, k + 1
        if k <= branches:
            turn = g.rng.normal(size=3)
            turn -= way * (turn @ way)
            turn /= np.sqrt((turn ** 2).sum())
            spots = g.p[here] + _cloud(g.rng, 7, lambda q: (q ** 2).sum(axis=1) < 1, (1, 1, 1)) * [90, 90, 70] + turn * 110
            g.tree(here, spots, 0.6, 0.28, AXON, 14.0, 0.45, thick=0.45)


def _pyramidal(g: _Grower) -> None:
    """A thick cell of layer 5: 12 to 17 mm of dendrite, 76 to 105 branch points, 1.1 mm high (rat; Hay et al. 2011)."""
    _trunk(g, height=800.0, thick=3.2, sides=0.95, reach=(110, 230), leaves=(6, 11), spread=62.0, tuft=(56, 215, 270), skirt=(98, 205))


def _small_pyramidal(g: _Grower) -> None:
    """A cell of layer 2/3 of a mouse: about 5 mm of dendrite (Mohan et al. 2015). In humans it is three times as much."""
    _trunk(g, height=252.0, thick=2.1, sides=0.86, reach=(56, 108), leaves=(3, 6), spread=52.0, tuft=(24, 111, 86), skirt=(44, 117), body=6.0, axon=405)


def _trunk(g: _Grower, height: float, thick: float, sides: float, reach: Tuple[float, float], leaves: Tuple[int, int], spread: float,
           tuft: Tuple[int, float, float], skirt: Tuple[int, float], body: float = 9.0, axon: float = 900.0) -> None:
    rng = g.rng
    g.r[0] = body
    # The trunk rises, sends out side branches, and spreads into a tuft under the surface.
    top = g.add((0, 0, body), 4.2 * body / 9, 0, APICAL)
    marks, here = [], top
    for z in np.linspace(30, height, 12):
        lean = np.array([14 * np.sin(z / 170.0), 9 * np.sin(z / 130.0 + 1), z])
        here = g.line(here, lean, lambda t, z=z: thick * (1 - 0.62 * min(1.0, z / height)) + (0.9 * (1 - t) if z < 40 else 0), APICAL, 9.0, 0.08)
        marks.append(here)
    for m in marks[1:9]:
        if rng.random() < sides:
            turn = rng.uniform(0, 2 * np.pi)
            aim = g.p[m] + np.array([np.cos(turn), np.sin(turn), rng.uniform(0.1, 0.55)]) * rng.uniform(*reach)
            spots = aim + _cloud(rng, int(rng.integers(*leaves)), lambda q: (q ** 2).sum(axis=1) < 1, (1, 1, 1)) * [spread, spread, 0.73 * spread]
            g.tree(m, spots, 0.35, 0.42, APICAL, 9.0, 0.3, thick=1.2)
    count, wide, high = tuft
    ends = np.array([0, 0, height]) + _cloud(rng, count, lambda q: (q[:, 0] ** 2 + q[:, 1] ** 2 < 1) & (q[:, 2] > -0.1), (1, 1, 1)) * [wide, wide, high]
    g.tree(marks[-1], ends[ends[:, 2] > height + 12], 0.5, 0.40, APICAL, 9.0, 0.28, thick=1.7)
    count, wide = skirt
    ends = _cloud(rng, count, lambda q: ((q ** 2).sum(axis=1) < 1) & ((q ** 2).sum(axis=1) > 0.07) & (q[:, 2] < 0.18), (1, 1, 1)) * [wide, wide, 0.86 * wide]
    _roots(g, ends, 6, 0.42, 0.30, BASAL)
    _axon(g, (2.0, 0, 0.5 - body), (0.05, 0.0, -1.0), axon)


def _roots(g: _Grower, targets: np.ndarray, count: int, thin: float, balance: float, part: int, step: float = 9.0, thick: float = 1.9) -> None:
    """Share targets among a few stems that leave the cell body in different directions."""
    way = targets / np.sqrt((targets ** 2).sum(axis=1))[:, None]
    stems = [way[int(g.rng.integers(len(way)))]]
    while len(stems) < count:
        far = (way @ np.array(stems).T).max(axis=1)
        stems.append(way[int(np.argmin(far + g.rng.uniform(0, 0.25, len(way))))])
    mine = np.argmax(way @ np.array(stems).T, axis=1)
    for k, stem in enumerate(stems):
        group = targets[mine == k]
        if not len(group):
            continue
        a = g.add(stem * g.r[0] * 0.92, 2.0, 0, part)
        a = g.line(a, stem * (g.r[0] + 12), lambda t: 1.7 - 0.4 * t, part, 6.0, 0.05)
        g.tree(a, group, balance, thin, part, step, 0.3, thick)


def _basket(g: _Grower) -> None:
    g.r[0] = 7.0
    spots = _cloud(g.rng, 46, lambda q: ((q ** 2).sum(axis=1) < 1) & ((q ** 2).sum(axis=1) > 0.06), (1, 1, 1)) * [125, 125, 160]
    _roots(g, spots, 5, 0.36, 0.45, BASAL, thick=1.3)
    a = g.add((0, 0, 6.5), 1.1, 0, START)
    a = g.line(a, (6, 4, 44), lambda t: 0.9 - 0.4 * t, START, 6.0, 0.05)
    cloud = _cloud(g.rng, 90, lambda q: (q ** 2).sum(axis=1) < 1, (1, 1, 1)) * [190, 190, 120]
    g.tree(a, cloud, 0.12, 0.24, AXON, 13.0, 0.5, thick=0.5)


def _purkinje(g: _Grower) -> None:
    """About 9 mm of dendrite with 440 branch points in one plane, and a body of 25 um (guinea pig; Fiala & Harris 1999)."""
    g.r[0] = 12.5
    a = g.add((0, 0, 12.5), 3.6, 0, APICAL)
    a = g.line(a, (3, 0, 34), lambda t: 3.4 - 0.5 * t, APICAL, 6.0, 0.05)
    # A flat fan, like an espalier: wide in x, high in z, almost no depth.
    fan = _cloud(g.rng, 1400, lambda q: (q[:, 0] ** 2 + ((q[:, 2] - 0.02) / 0.98) ** 2 < 1) & (q[:, 2] > -0.02) & (q[:, 2] > np.abs(q[:, 0]) * 0.32 - 0.02),
                 (1, 1, 1)) * [165, 8, 245]
    g.tree(a, fan + [0, 0, 40], 0.22, 0.36, APICAL, 7.0, 0.22, thick=3.0, limit=60.0)
    _axon(g, (0, 0, -12), (0.1, 0.02, -1), 560, branches=0, sheath=100)


def _motor(g: _Grower) -> None:
    """About 50 mm of dendrite on 11 stems, and a body of 58 um (cat; Fiala & Harris 1999). The axon is that of a fibre of 10 um."""
    g.r[0] = 29.0
    spots = _cloud(g.rng, 300, lambda q: ((q ** 2).sum(axis=1) < 1) & ((q ** 2).sum(axis=1) > 0.05), (1, 1, 1))
    spots *= 850 * np.sqrt((spots ** 2).sum(axis=1))[:, None]       # denser near the body
    _roots(g, spots, 11, 0.75, 0.25, BASAL, 20.0, thick=5.5)
    _axon(g, (0, 28, -7), (0.05, 1, -0.05), 4700, branches=0, sheath=1150, radius=3.45)


def _star(g: _Grower) -> None:
    g.r[0] = 6.5
    spots = _cloud(g.rng, 30, lambda q: ((q ** 2).sum(axis=1) < 1) & ((q ** 2).sum(axis=1) > 0.08), (1, 1, 1)) * [105, 105, 105]
    _roots(g, spots, 5, 0.38, 0.4, BASAL, thick=1.2)
    _axon(g, (0, 1, -6), (0.1, 0.05, -1), 380, branches=1, sheath=70)


def _granule(g: _Grower) -> None:
    """About 3 mm of dendrite in a cone, on two stems (rat; Fiala & Harris 1999)."""
    g.r[0] = 6.0
    fan = _cloud(g.rng, 46, lambda q: (np.hypot(q[:, 0], q[:, 1]) < 0.15 + 0.8 * q[:, 2]) & (q[:, 2] > 0.25), (1, 1, 1)) * [175, 125, 300]
    for side, group in ((-1, fan[fan[:, 0] < 0]), (1, fan[fan[:, 0] >= 0])):
        a = g.add((side * 3.0, 0, 5), 1.1, 0, APICAL)
        g.tree(g.line(a, (side * 9, 0, 22), lambda t: 1.0, APICAL, 6.0, 0.05), group, 0.6, 0.36, APICAL, 9.0, 0.25, thick=1.0)
    _axon(g, (0, 0, -6), (0.15, 0, -1), 300, wrapped=False, radius=0.3)


GROWN: Dict[str, Tuple[Callable[[_Grower], None], str]] = {
    "pyramidal": (_pyramidal, "the main neuron of the cortex: a tall trunk, side branches, a tuft, and an axon in myelin"),
    "small pyramidal": (_small_pyramidal, "a pyramidal cell of the upper layers, with a short trunk, as large as in a mouse"),
    "basket": (_basket, "a neuron that holds others back: round dendrites and a dense, local axon"),
    "purkinje": (_purkinje, "the neuron of the cerebellum: one large, flat fan"),
    "motor": (_motor, "a neuron of the spinal cord that drives a muscle: very large, with a thick axon"),
    "stellate": (_star, "a small, star-shaped neuron that receives input from the senses"),
    "granule": (_granule, "a small neuron of the hippocampus with a cone of dendrites"),
}


def grow(name: str = "pyramidal", seed: int = 1) -> Shape:
    """Grow a neuron. The same name and seed always give the same shape."""
    wanted = name.strip().lower().replace("-", " ").replace("_", " ")
    if wanted not in GROWN:
        raise KeyError(f"I cannot grow a '{name}' neuron. I can grow: {', '.join(GROWN)}. "
                       "You can also give the path of an SWC file.")
    g = _Grower(seed)
    GROWN[wanted][0](g)
    return g.shape(wanted, f"grown by a rule ({CUNTZ}), seed {seed}: a likely shape, not a real cell")


# -- files -----------------------------------------------------------------------------------------------

def read_swc(path: Path) -> Shape:
    """Read a traced neuron. The cell body moves to the origin; nothing else is changed."""
    path = Path(path)
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        words = line.split("#")[0].split()
        if not words:
            continue
        try:
            rows.append([float(w) for w in words[:7]])
            if len(rows[-1]) < 7:
                raise ValueError
        except ValueError:
            raise ValueError(f"{path.name}, line {number}: an SWC line has seven numbers: id, part, x, y, z, radius, parent") from None
    if not rows:
        raise ValueError(f"{path.name} holds no neuron")
    if len(rows) > 200_000:
        raise ValueError(f"{path.name} has {len(rows):,} points; the most I read is 200,000")
    data = np.array(rows)
    if not np.isfinite(data).all():
        raise ValueError(f"{path.name} has missing numbers")
    ids, up = data[:, 0].astype(int), data[:, 6].astype(int)
    if len(set(ids.tolist())) != len(ids):
        raise ValueError(f"{path.name} uses the same id twice")
    where = {i: k for k, i in enumerate(ids.tolist())}
    kids: Dict[int, List[int]] = {}
    for k, p in enumerate(up.tolist()):
        kids.setdefault(where.get(p, -1) if p != ids[k] else -1, []).append(k)
    roots = kids.get(-1, [])
    if not roots:
        raise ValueError(f"{path.name} has no first point: every point has a parent")
    soma = [k for k in roots if data[k, 1] == SOMA]
    root = soma[0] if soma else roots[0]
    order, stack = [], [root]
    while stack:                                 # parents before children
        k = stack.pop()
        order.append(k)
        stack.extend(reversed(kids.get(k, [])))
    left = len(ids) - len(order)
    data = data[order]
    back = {k: i for i, k in enumerate(order)}
    parent = np.array([-1] + [back[where[int(p)]] for p in data[1:, 6]])
    # A cell body is often traced as several points. One point with the same surface stands in for them.
    body = data[:, 1] == SOMA
    body[0] = True
    radius = np.maximum(data[:, 5], 0.05)
    pts = data[:, 2:5].copy()
    if body.sum() > 1:
        step = np.sqrt(((pts - pts[np.maximum(parent, 0)]) ** 2).sum(axis=1))
        inner = body & (parent >= 0)
        area = (2 * np.pi * radius[inner] * step[inner]).sum()
        radius[0] = max(radius[0], np.sqrt(area / (4 * np.pi)))
        stand = np.arange(len(pts))
        stand[body] = 0
        keep = np.nonzero(~body | (np.arange(len(pts)) == 0))[0]
        new = np.full(len(pts), -1)
        new[keep] = np.arange(len(keep))
        parent = np.where(parent[keep] >= 0, new[stand[np.maximum(parent[keep], 0)]], -1)
        pts, radius, data = pts[keep], radius[keep], data[keep]
    pts = pts - pts[0]
    part = data[:, 1].astype(int)
    part[0] = SOMA
    part[(part != SOMA) & (part != AXON) & (part != APICAL)] = BASAL
    if len(part) > 1:
        part[1:][part[1:] == SOMA] = BASAL
    note = f"traced from a real neuron: {path.name}" + (f"; {left} loose points were left out" if left else "")
    return Shape(path.stem, pts, radius, parent, part, note)


def write_swc(shape: Shape, path: Path) -> Path:
    part = np.where(shape.part > APICAL, AXON, shape.part)
    lines = [f"# {shape.name}: {shape.note}", "# id part x y z radius parent"]
    for i in range(len(shape)):
        x, y, z = shape.points[i]
        lines.append(f"{i + 1} {part[i]} {x:.3f} {y:.3f} {z:.3f} {shape.radius[i]:.4f} {shape.parent[i] + 1 if shape.parent[i] >= 0 else -1}")
    path = Path(path)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def shape_of(what: object, seed: int = 1, base: Optional[Path] = None) -> Shape:
    """A shape from a name, a file or a shape."""
    if isinstance(what, Shape):
        return what
    text = str(what)
    if text.lower().endswith(".swc"):
        path = Path(text).expanduser()
        if not path.is_absolute() and base and not path.exists():
            path = Path(base) / path
        if not path.exists():
            raise FileNotFoundError(f"There is no file {text}")
        return read_swc(path)
    return grow(text, seed)


# -- pieces for the simulation ---------------------------------------------------------------------------

@dataclass
class Pieces:
    """A shape cut into cylinders that are short enough to have one voltage each."""

    of: np.ndarray          # for each point of the shape, the piece it belongs to
    parent: np.ndarray
    part: np.ndarray
    length: np.ndarray      # micrometres
    radius: np.ndarray
    middle: np.ndarray      # n x 3
    path: np.ndarray        # distance from the cell body

    def __len__(self) -> int:
        return len(self.parent)


def cut(shape: Shape, longest: float = 25.0) -> Pieces:
    """Cut a shape into short pieces. Branch points and parts are never mixed in a piece.

    ``longest`` is for a branch of half a micrometre in radius. Thick branches carry signals
    further (with the square root of the radius), so their pieces may be longer.
    """
    n = len(shape)
    most = np.clip(longest * np.sqrt(shape.radius / 0.5), longest * 0.6, longest * 4)
    most[shape.part == START] = longest * 0.32       # where spikes begin, the voltage differs from one end to the other
    step, kids = shape.lengths, np.bincount(shape.parent[1:], minlength=n)
    of = np.zeros(n, dtype=int)
    members: List[List[int]] = [[0]]
    grown, parent = [0.0], [-1]
    for i in range(1, n):
        p = int(shape.parent[i])
        c = of[p]
        same = c > 0 and kids[p] == 1 and shape.part[p] == shape.part[i] and grown[c] + step[i] <= most[i] and members[c][-1] == p
        if same:
            members[c].append(i)
            grown[c] += step[i]
            of[i] = c
        else:
            of[i] = len(members)
            members.append([i])
            grown.append(step[i])
            parent.append(int(c))
    m = len(members)
    length, radius, middle = np.zeros(m), np.zeros(m), np.zeros((m, 3))
    path, way = np.zeros(m), shape.path
    for c, own in enumerate(members):
        q = np.array(own)
        w = np.maximum(step[q], 1e-6)
        length[c] = max(w.sum(), 0.5)
        radius[c] = np.average(shape.radius[q], weights=w)
        middle[c] = np.average((shape.points[q] + shape.points[np.maximum(shape.parent[q], 0)]) / 2, axis=0, weights=w)
        path[c] = way[q].mean() if c else 0.0
    length[0], radius[0], middle[0] = 2 * shape.radius[0], shape.radius[0], 0.0
    return Pieces(of, np.array(parent), shape.part[np.array([o[0] for o in members])], length, radius, middle, path)
