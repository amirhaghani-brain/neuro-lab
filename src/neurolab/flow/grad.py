"""Slopes of a calculation, worked out backwards: what training needs.

Every step of a calculation is written on a tape together with the rule for its slope. Going back along the tape
gives, in one pass, how the result would change with every number that went in (reverse-mode differentiation, the
same idea as in PyTorch or JAX). Here it is small enough to read.

A spike is a step, and the slope of a step is zero almost everywhere. So on the way back a spike pretends to be a
smooth hill around its threshold: a surrogate slope (Zenke and Ganguli 2018, Neural Computation 30:1514-1541).
"""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Tuple, Union

import numpy as np

Back = Callable[[np.ndarray], None]
STEEP = 4.0                                    # how narrow the hill of a spike is, in units of 1 / threshold distance


class T:
    """A number, or many, with the slope of the result along it."""

    __slots__ = ("v", "g", "tape", "back")

    def __init__(self, v: Any, tape: Optional[List["T"]] = None, back: Optional[Back] = None):
        self.v = np.asarray(v, dtype=np.float32)
        self.g: Optional[np.ndarray] = None
        self.tape, self.back = tape, back
        if tape is not None and back is not None:
            tape.append(self)

    def add(self, g: np.ndarray) -> None:
        g = _fit(g, self.v.shape)
        self.g = g if self.g is None else self.g + g

    # -- sums and products --
    def __add__(self, o: "Value") -> "T":
        return _two(self, o, lambda a, b: a + b, lambda g, a, b: g, lambda g, a, b: g)
    __radd__ = __add__

    def __sub__(self, o: "Value") -> "T":
        return _two(self, o, lambda a, b: a - b, lambda g, a, b: g, lambda g, a, b: -g)

    def __rsub__(self, o: "Value") -> "T":
        return _two(o, self, lambda a, b: a - b, lambda g, a, b: g, lambda g, a, b: -g)

    def __mul__(self, o: "Value") -> "T":
        return _two(self, o, lambda a, b: a * b, lambda g, a, b: g * b, lambda g, a, b: g * a)
    __rmul__ = __mul__

    def __truediv__(self, o: "Value") -> "T":
        return _two(self, o, lambda a, b: a / b, lambda g, a, b: g / b, lambda g, a, b: -g * a / (b * b))

    def __rtruediv__(self, o: "Value") -> "T":
        return _two(o, self, lambda a, b: a / b, lambda g, a, b: g / b, lambda g, a, b: -g * a / (b * b))

    def __neg__(self) -> "T":
        return one(self, -self.v, lambda g: -g)


Value = Union[T, float, np.ndarray]


def _fit(g: np.ndarray, shape: Tuple[int, ...]) -> np.ndarray:
    """A slope in the shape of the number it belongs to: where one number was used for many, their slopes add up."""
    if g.shape == shape:
        return g
    while g.ndim > len(shape):
        g = g.sum(axis=0)
    for i, n in enumerate(shape):
        if n == 1 and g.shape[i] != 1:
            g = g.sum(axis=i, keepdims=True)
    return np.broadcast_to(g, shape)


def raw(x: Value) -> Any:
    return x.v if isinstance(x, T) else x


def _tape(*xs: Any) -> Optional[List[T]]:
    return next((x.tape for x in xs if isinstance(x, T) and x.tape is not None), None)


def one(x: T, v: np.ndarray, slope: Callable[[np.ndarray], np.ndarray]) -> T:
    if x.tape is None:
        return T(v)
    return T(v, x.tape, lambda g: x.add(slope(g)))


def _two(a: Value, b: Value, f: Any, ga: Any, gb: Any) -> T:
    va, vb, tape = raw(a), raw(b), _tape(a, b)
    v = f(va, vb)
    if tape is None:
        return T(v)

    def back(g: np.ndarray) -> None:
        if isinstance(a, T) and a.tape is not None:
            a.add(ga(g, va, vb))
        if isinstance(b, T) and b.tape is not None:
            b.add(gb(g, va, vb))

    return T(v, tape, back)


def leaf(v: Any, tape: Optional[List[T]]) -> T:
    """A number that training may change, or an input whose influence is asked for."""
    out = T(v)
    out.tape = tape
    return out


def matmul(x: Value, w: T) -> T:
    """(batch, k) times (k, m)."""
    vx, vw, tape = raw(x), w.v, _tape(x, w)
    v = vx @ vw
    if tape is None:
        return T(v)

    def back(g: np.ndarray) -> None:
        if w.tape is not None:
            w.add(vx.T @ g)
        if isinstance(x, T) and x.tape is not None:
            x.add(g @ vw.T)

    return T(v, tape, back)


def total(x: Value) -> T:
    """The sum over the last axis, which stays with length one."""
    if not isinstance(x, T):
        return T(np.asarray(x).sum(axis=-1, keepdims=True))
    shape = x.v.shape
    return one(x, x.v.sum(axis=-1, keepdims=True), lambda g: np.broadcast_to(g, shape))


def where(test: Any, a: Value, b: Value) -> T:
    c = np.asarray(raw(test), dtype=bool)
    return _two(a, b, lambda p, q: np.where(c, p, q).astype(np.float32), lambda g, p, q: np.where(c, g, 0), lambda g, p, q: np.where(c, 0, g))


def power(a: Value, b: Value) -> T:
    def left(g: Any, p: Any, q: Any) -> Any:
        return g * q * np.power(p, q - 1)

    def right(g: Any, p: Any, q: Any) -> Any:
        return g * np.power(p, q) * np.log(np.maximum(p, 1e-12))

    return _two(a, b, np.power, left, right)


def spike(distance: T, scale: float = 1.0) -> T:
    """1 where the voltage is above its threshold. ``distance`` is voltage minus threshold, ``scale`` the size of a usual distance."""
    x = distance.v / scale
    return one(distance, (x > 0).astype(np.float32), lambda g: g / (scale * (1.0 + STEEP * np.abs(x)) ** 2))


def _exp(x: T) -> T:
    v = np.exp(np.minimum(x.v, 60.0))
    return one(x, v, lambda g: g * v)


def _tanh(x: T) -> T:
    v = np.tanh(x.v)
    return one(x, v, lambda g: g * (1 - v * v))


def _sqrt(x: T) -> T:
    v = np.sqrt(x.v)
    return one(x, v, lambda g: g / np.maximum(2 * v, 1e-6))


def _exprel(x: T) -> T:
    small = np.abs(x.v) < 1e-3
    safe = np.where(small, 1.0, np.minimum(x.v, 60.0))
    v = np.where(small, 1 + x.v / 2, np.expm1(safe) / safe).astype(np.float32)
    return one(x, v, lambda g: g * np.where(small, 0.5 + x.v / 3, (np.exp(safe) - v) / safe))


ONE = {
    "exp": _exp, "tanh": _tanh, "sqrt": _sqrt, "exprel": _exprel,
    "log": lambda x: one(x, np.log(x.v), lambda g: g / x.v),
    "log10": lambda x: one(x, np.log10(x.v), lambda g: g / (x.v * np.float32(np.log(10)))),
    "abs": lambda x: one(x, np.abs(x.v), lambda g: g * np.sign(x.v)),
    "sin": lambda x: one(x, np.sin(x.v), lambda g: g * np.cos(x.v)),
    "cos": lambda x: one(x, np.cos(x.v), lambda g: -g * np.sin(x.v)),
    "tan": lambda x: one(x, np.tan(x.v), lambda g: g / np.cos(x.v) ** 2),
    "sinh": lambda x: one(x, np.sinh(x.v), lambda g: g * np.cosh(x.v)),
    "cosh": lambda x: one(x, np.cosh(x.v), lambda g: g * np.sinh(x.v)),
}


def call(name: str, args: List[Value]) -> T:
    """One of the functions of :mod:`formula`, with its slope."""
    if name in ("min", "max"):
        a, b = args
        first = raw(a) < raw(b) if name == "min" else raw(a) > raw(b)
        return where(first, a, b)
    if name == "clip":
        return call("min", [call("max", [args[0], args[1]]), args[2]])
    if name == "where":
        return where(*args)
    x = args[0]
    return ONE[name](x if isinstance(x, T) else T(x))


def backwards(result: T) -> None:
    """Fill in the slope of ``result`` along everything on its tape."""
    result.g = np.ones_like(result.v)
    for node in reversed(result.tape or []):
        if node.g is not None and node.back is not None:
            node.back(node.g)
            if node is not result:
                node.g = None                          # what is done needs no memory


def soft_yes(z: T, y: np.ndarray) -> T:
    """The loss for yes or no: how surprised a network is that says z when the truth is y (0 or 1)."""
    x = z.v
    v = np.maximum(x, 0) - x * y + np.log1p(np.exp(-np.abs(x)))
    n = x.size
    return one(z, np.asarray(v.mean()), lambda g: g * (1 / (1 + np.exp(-np.clip(x, -60, 60))) - y) / n)


def soft_one(z: T, y: np.ndarray) -> T:
    """The loss for one of many: ``y`` holds the number of the right one."""
    x = z.v - z.v.max(axis=1, keepdims=True)
    p = np.exp(x)
    p /= p.sum(axis=1, keepdims=True)
    n, rows = len(y), np.arange(len(y))
    v = -np.log(np.maximum(p[rows, y], 1e-12)).mean()

    def slope(g: np.ndarray) -> np.ndarray:
        d = p.copy()
        d[rows, y] -= 1
        return g * d / n

    return one(z, np.asarray(v), slope)


def squares(z: T, y: np.ndarray) -> T:
    d = z.v - y
    return one(z, np.asarray((d * d).mean()), lambda g: g * 2 * d / d.size)
