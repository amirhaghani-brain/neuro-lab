"""What travels along a wire: a signal, spikes or a table. Each knows its time and its unit."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

import numpy as np

from ..engine.recording import Recording, Trace

NAMES = {"signal": "a signal", "spikes": "spikes", "table": "a table", "examples": "examples", "answers": "answers"}


class FlowError(ValueError):
    """A block cannot do its work. The message says why, and what to do about it."""

    def __init__(self, message: str, line: int = 0):
        super().__init__(message)
        self.line = line


def short(x: Any) -> str:
    """A number to read: three digits, and a real minus sign."""
    x = float(x)
    return (f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.3g}" if abs(x) >= 0.01 or not x else f"{x:.1g}").replace("-", "−")


def _some(names: Sequence[str], most: int = 3) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


@dataclass
class Signal:
    """Numbers over time: one row for every channel, one column for every ``dt`` ms."""

    values: np.ndarray
    dt: float
    unit: str = ""
    names: List[str] = field(default_factory=list)
    kind = "signal"

    def __post_init__(self) -> None:
        self.values = np.atleast_2d(np.asarray(self.values, dtype=float))
        self.dt = float(self.dt)
        if self.values.ndim != 2 or not self.values.size:
            raise FlowError("A signal is one row of numbers, or one row for every channel.")
        if not (np.isfinite(self.dt) and self.dt > 0):
            raise FlowError("A signal needs the time between two samples, in ms.")
        if len(self.names) != len(self.values):
            self.names = [str(i + 1) for i in range(len(self.values))] if len(self.values) > 1 else [""]

    @property
    def duration(self) -> float:
        return self.values.shape[1] * self.dt

    @property
    def times(self) -> np.ndarray:
        return np.arange(self.values.shape[1]) * self.dt

    @property
    def rate(self) -> float:
        """Samples per second."""
        return 1000.0 / self.dt

    def at(self, times: np.ndarray, fill: Optional[float] = None) -> np.ndarray:
        """Its values at other times, along straight lines between the samples."""
        own = self.times
        if len(own) == 1:
            return np.repeat(self.values, len(times), axis=1)
        return np.array([np.interp(times, own, row, left=fill, right=fill) for row in self.values])

    def said(self) -> str:
        n = len(self.values)
        return f"{n} channels" if n > 1 else "one channel"

    # A signal can be calculated with as if it were its numbers.
    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
        out = self.values[0] if len(self.values) == 1 else self.values
        return out.astype(dtype) if dtype is not None else out.copy() if copy else out

    def __len__(self) -> int:
        return self.values.shape[1]

    def __getitem__(self, key: Any) -> np.ndarray:
        return np.asarray(self)[key]

    def __iter__(self) -> Iterator[Any]:
        return iter(np.asarray(self))

    def _with(self, values: np.ndarray) -> "Signal":
        return Signal(values, self.dt, self.unit, list(self.names))

    def _other(self, other: Any) -> Any:
        if isinstance(other, Signal):
            return other.values if other.values.shape[1] == self.values.shape[1] else other.at(self.times)
        return other

    def __add__(self, o: Any) -> "Signal": return self._with(self.values + self._other(o))
    __radd__ = __add__
    def __sub__(self, o: Any) -> "Signal": return self._with(self.values - self._other(o))
    def __rsub__(self, o: Any) -> "Signal": return self._with(self._other(o) - self.values)
    def __mul__(self, o: Any) -> "Signal": return self._with(self.values * self._other(o))
    __rmul__ = __mul__
    def __truediv__(self, o: Any) -> "Signal": return self._with(self.values / self._other(o))
    def __pow__(self, o: Any) -> "Signal": return self._with(self.values ** self._other(o))
    def __neg__(self) -> "Signal": return self._with(-self.values)
    def __abs__(self) -> "Signal": return self._with(np.abs(self.values))


@dataclass
class Spikes:
    """The moments in ms at which each neuron fired."""

    trains: List[np.ndarray]
    duration: float
    names: List[str] = field(default_factory=list)
    kind = "spikes"

    def __post_init__(self) -> None:
        self.trains = [np.sort(np.asarray(t, dtype=float).ravel()) for t in self.trains]
        self.duration = float(self.duration)
        if len(self.names) != len(self.trains):
            self.names = [str(i + 1) for i in range(len(self.trains))]

    @property
    def count(self) -> int:
        return int(sum(len(t) for t in self.trains))

    @property
    def rate(self) -> float:
        """Spikes per second of one neuron, on average."""
        return self.count / max(len(self.trains), 1) / max(self.duration, 1e-9) * 1000

    def binned(self, width: float, duration: Optional[float] = None) -> np.ndarray:
        """How many spikes each neuron fired in every stretch of ``width`` ms."""
        steps = max(1, int(round((duration or self.duration) / width)))
        edges = np.arange(steps + 1) * width
        return np.array([np.histogram(t, bins=edges)[0] for t in self.trains], dtype=float).reshape(len(self.trains), steps)

    def __len__(self) -> int:
        return len(self.trains)

    def __iter__(self) -> Iterator[np.ndarray]:
        return iter(self.trains)

    def __getitem__(self, key: int) -> np.ndarray:
        return self.trains[key]

    def said(self) -> str:
        n = len(self.trains)
        return f"{n:,} neurons" if n != 1 else "one neuron"


@dataclass
class Table:
    """Rows of things that were measured, with a name for every column. Words are kept as words."""

    columns: Dict[str, np.ndarray]
    kind = "table"

    def __post_init__(self) -> None:
        self.columns = {str(k): np.asarray(v) for k, v in self.columns.items()}
        sizes = {len(v) for v in self.columns.values()}
        if len(sizes) != 1:
            raise FlowError("Every column of a table needs the same number of rows.")

    @property
    def rows(self) -> int:
        return len(next(iter(self.columns.values())))

    def numbers(self) -> List[str]:
        return [k for k, v in self.columns.items() if v.dtype.kind in "fiub"]

    def __getitem__(self, name: str) -> np.ndarray:
        if name not in self.columns:
            raise FlowError(f"The table has no column '{name}'. It has: {', '.join(self.columns)}")
        return self.columns[name]

    def likely_answer(self) -> str:
        """Where most tables keep their answer: the last column with names that come back, or simply the last one."""
        named = [c for c, v in self.columns.items() if v.dtype.kind not in "fiub" and 1 < len(set(v.tolist())) <= max(2, self.rows // 4)]
        return (named or list(self.columns))[-1]

    def said(self) -> str:
        return f"{self.rows:,} rows, {len(self.columns)} columns"


@dataclass
class Examples:
    """Things to learn from: a row of numbers for each, and what the right answer is.

    ``y`` holds the place of the answer in ``names``, or, without names, the answer itself as a number. What is set
    ``aside`` is never learned from. It is the exam. ``asked`` are things whose answer nobody has given.
    """

    x: np.ndarray
    y: np.ndarray
    names: List[str] = field(default_factory=list)
    aside: Optional[np.ndarray] = None
    shape: Optional[Tuple[int, int]] = None                   # rows and columns, if they are pictures
    columns: List[str] = field(default_factory=list)
    title: str = ""                                            # what the answer is called
    asked: Optional[np.ndarray] = None
    mark: str = ""
    kind = "examples"

    def __post_init__(self) -> None:
        self.x = np.asarray(self.x, dtype=np.float32)
        self.x = self.x.reshape(len(self.x), -1)
        self.y = np.asarray(self.y)
        if len(self.x) != len(self.y) or not len(self.x):
            raise FlowError("Every example needs its answer: there are " + f"{len(self.x)} examples and {len(self.y)} answers.")
        self.aside = np.zeros(len(self.x), bool) if self.aside is None else np.asarray(self.aside, dtype=bool)
        if self.aside.all():
            raise FlowError("All examples are set aside, so there is nothing to learn from.")
        if not self.mark:
            self.mark = stamp(hashlib.sha1(self.x.tobytes()).hexdigest(), hashlib.sha1(np.ascontiguousarray(self.y).tobytes()).hexdigest(), self.names, hashlib.sha1(self.aside.tobytes()).hexdigest(), self.columns)

    def __len__(self) -> int:
        return len(self.x)

    def said(self) -> str:
        what = "pictures" if self.shape else "examples"
        return f"{len(self.x):,} {what}, {int(self.aside.sum()):,} set aside"            # type: ignore[union-attr]


@dataclass
class Answers:
    """What a network says about examples. For kinds, above zero is a yes."""

    values: np.ndarray                                          # one row per example, one column per name
    names: List[str]
    about: Examples
    asked: Optional[np.ndarray] = None
    goal: str = "one"
    kind = "answers"

    def said(self) -> str:
        return f"{', '.join(self.names[:3])}{' …' if len(self.names) > 3 else ''}: {len(self.values):,} answers"


Value = Union[Signal, Spikes, Table, Examples, Answers]


def as_recording(value: Value, name: str = "flow") -> Recording:
    """The same as a recording, for every tool of NeuroLab that wants one."""
    if isinstance(value, Signal):
        n = len(value.values)
        return Recording(name, value.duration, np.empty(0), np.empty(0, dtype=int), 0,
                         [Trace("voltage" if value.unit == "mV" else "signal", value.values, value.dt, value.unit, list(value.names) if n > 1 else [])], meta={"kind": "flow"})
    if isinstance(value, Spikes):
        times = np.concatenate(value.trains) if value.trains else np.empty(0)
        ids = np.concatenate([np.full(len(t), i) for i, t in enumerate(value.trains)]).astype(int) if value.trains else np.empty(0, dtype=int)
        return Recording(name, value.duration, times, ids, len(value.trains), [], [], list(value.names), meta={"kind": "flow"})
    raise FlowError("A table is not a recording.")


def of_recording(rec: Recording) -> Dict[str, Value]:
    """What a recording holds, each part under its name."""
    out: Dict[str, Value] = {}
    for trace in rec.traces:
        out[trace.name] = Signal(trace.data, trace.dt, trace.unit, list(trace.labels))
    if len(rec.spike_times) or not out:
        out["spikes"] = Spikes(rec.trains(), rec.duration, [rec.label(i) for i in range(rec.units)])
    return out


def stamp(*things: Any) -> str:
    """A short name for exactly this content, so that work is done only once."""
    h = hashlib.sha1()
    for thing in things:
        h.update(repr(thing).encode() + b"\0")
    return h.hexdigest()[:20]
