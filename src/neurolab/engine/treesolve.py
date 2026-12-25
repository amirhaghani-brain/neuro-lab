"""Solving the cable equation of a whole neuron in a time that grows with its size, not with the square of it.

At every step, the voltages of all pieces follow from one system of equations. Each piece only knows its
neighbours, so nearly all entries of that system are zero, but its inverse has none that is. A tree has a
way out. Take away one piece in the middle, and the cell falls into halves that know nothing of each other.
Do the same with each half, and so on: after a dozen rounds every piece has been taken away once. Eliminating
the pieces in the reverse order touches, for each piece, only the few that were taken away before it
("nested dissection", George 1973). So the inverse is a product of two thin tables with about a dozen
entries per piece, and one solution is two small sums.
"""

from __future__ import annotations

from typing import List, Tuple

import numpy as np


class Tree:
    """The order in which the pieces are taken away. ``parent`` comes before its children; piece 0 is the cell body.

    Children of the same piece are neighbours of each other, except those of the cell body.
    """

    def __init__(self, parent: np.ndarray, a: np.ndarray, b: np.ndarray, g: np.ndarray):
        self.n = n = len(parent)
        self.a, self.b, self.g = a, b, g
        up = [int(p) for p in parent]
        level, over = [0] * n, [-1] * n
        inside, size = [-1] * n, [0] * n
        left: List[Tuple[List[int], int, int]] = [(list(range(n)), 0, -1)]
        while left:
            own, depth, above = left.pop()
            mark = own[0]
            for i in own:
                inside[i], size[i] = mark, 1
            for i in reversed(own):
                if up[i] >= 0 and inside[up[i]] == mark:
                    size[up[i]] += size[i]
            total = len(own)
            mid = min(own, key=lambda i: max(size[i] - 1, total - size[i]))
            level[mid], over[mid] = depth, above
            part = {}
            for i in own:                        # what hangs below the piece, and the rest
                if i != mid:
                    p = up[i]
                    part[i] = (i if mid == 0 else 1) if p == mid else part.get(p, 0) if inside[p] == mark else 0
            groups = {}
            for i, k in part.items():
                groups.setdefault(k, []).append(i)
            for i in own:
                inside[i] = -1
            left += [(group, depth + 1, mid) for group in groups.values()]
        self.level = np.array(level)
        self.height = int(self.level.max()) + 1
        self.above = np.zeros((n, self.height), dtype=int)       # above[i, h]: the piece of level h that i depends on
        for i in np.argsort(self.level, kind="stable"):
            if over[i] >= 0:
                self.above[i] = self.above[over[i]]
            self.above[i, level[i]] = i
        self.rows = [np.flatnonzero(self.level == h) for h in range(self.height)]
        deep = np.where(self.level[a] > self.level[b], a, b)
        self.deep, self.high = deep, self.level[np.where(deep == a, b, a)]

    def flow(self, v: np.ndarray) -> np.ndarray:
        """What leaves each piece towards its neighbours."""
        i = self.g * (v[self.a] - v[self.b])
        return np.bincount(self.a, i, self.n) - np.bincount(self.b, i, self.n)

    def solver(self, own: np.ndarray) -> "Solver":
        """Ready to solve (own + neighbours) x = y, where ``own`` is what a piece conducts by itself."""
        n, high = self.n, self.height
        d = own + np.bincount(self.a, self.g, n) + np.bincount(self.b, self.g, n)
        f = np.zeros((n, high))
        np.subtract.at(f, (self.deep, self.high), self.g)
        low = np.zeros((n, high))
        for h in range(high - 1, 0, -1):
            i = self.rows[h]
            get, share = f[i, :h], f[i, :h] / d[i, None]
            low[i, :h] = share
            for k in range(h):
                at = self.above[i, k]
                np.subtract.at(d, at, get[:, k] * share[:, k])
                if k:
                    np.subtract.at(f, (at[:, None], np.arange(k)), get[:, k, None] * share[:, :k])
        w = np.zeros((n, high))
        w[np.arange(n), self.level] = 1.0
        for h in range(high - 1, 0, -1):         # what reaches a piece is handed on to those above it
            i = np.flatnonzero(self.level >= h)
            w[i, :h] -= low[self.above[i, h], :h] * w[i, h, None]
        return Solver(self, w, 1 / d)


class Solver:
    def __init__(self, tree: Tree, w: np.ndarray, turn: np.ndarray):
        real = np.arange(tree.height) <= tree.level[:, None]
        self.n, self.turn = tree.n, turn
        self.at, self.w = tree.above[real], w[real]
        self.of = np.repeat(np.arange(tree.n), tree.level + 1)
        self.first = np.searchsorted(self.of, np.arange(tree.n))

    def __call__(self, y: np.ndarray) -> np.ndarray:
        up = np.bincount(self.at, self.w * y.take(self.of), self.n) * self.turn
        return np.add.reduceat(self.w * up.take(self.at), self.first)

    def diagonal(self) -> np.ndarray:
        """The diagonal of the inverse."""
        return np.add.reduceat(self.w ** 2 * self.turn[self.at], self.first)

    def columns(self, which: np.ndarray) -> np.ndarray:
        """Some columns of the inverse."""
        out = np.empty((self.n, len(which)))
        for k, i in enumerate(which):
            one = np.zeros(self.n)
            one[i] = 1.0
            out[:, k] = self(one)
        return out
