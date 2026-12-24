"""Plots made of text, for the terminal and the dashboard.

Lines and dots use braille characters, so every character cell carries 2 x 4
points. Long signals are drawn by their highest and lowest value per column:
a one-sample spike stays visible however long the recording is.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np
from rich.text import Text

from ..engine.recording import Recording, Trace

SERIES = ("#0ea5a0", "#7c7ff2", "#e8637a", "#c98a12")
ACCENT, SECOND, HOT, WARM = SERIES
MUTED = "grey58"
FAINT = "grey42"
_BITS = np.array([[0x01, 0x08], [0x02, 0x10], [0x04, 0x20], [0x40, 0x80]], dtype=np.uint8)
_LEVELS = " ▁▂▃▄▅▆▇█"
# Dark navy, through teal, to near white: one hue family, so brighter is more.
_HEAT = ((11, 18, 32), (14, 62, 82), (14, 120, 130), (45, 190, 180), (200, 250, 240))


def soft(text: str, color: str = MUTED) -> Text:
    """Text in one colour, written so that Rich and Textual both keep it."""
    return Text.assemble((text, color))


class Canvas:
    """A grid of characters, each holding 2 x 4 dots of one colour."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = max(1, width), max(1, height)
        self.bits = np.zeros((self.height, self.width), dtype=np.uint8)
        self.ink = np.full((self.height, self.width), -1, dtype=int)

    @property
    def dots(self) -> Tuple[int, int]:
        return self.width * 2, self.height * 4

    def fill(self, mask: np.ndarray, color: int = 0) -> None:
        """Light every dot that is True in a grid of the size of ``dots``."""
        parts = mask.reshape(self.height, 4, self.width, 2)
        self.bits |= np.where(parts, _BITS[None, :, None, :], 0).sum(axis=(1, 3)).astype(np.uint8)
        self.ink[parts.any(axis=(1, 3))] = color

    def scatter(self, x: np.ndarray, y: np.ndarray, color: Union[int, np.ndarray] = 0) -> None:
        """Light many dots, each in its own colour or all in one. Dots outside the grid are left out."""
        x, y = np.atleast_1d(x), np.atleast_1d(y)
        inside = (x >= 0) & (x < self.width * 2) & (y >= 0) & (y < self.height * 4)
        x, y = x[inside], y[inside]
        np.bitwise_or.at(self.bits, (y // 4, x // 2), _BITS[y % 4, x % 2])
        self.ink[y // 4, x // 2] = color[inside] if isinstance(color, np.ndarray) else color

    def rows(self, colors: Sequence[str] = SERIES) -> List[Text]:
        lines = []
        for bits, ink in zip(self.bits, np.where(self.bits > 0, self.ink, -1)):
            line = Text(no_wrap=True)
            starts = [0, *(np.flatnonzero(np.diff(ink)) + 1).tolist(), self.width]
            for a, b in zip(starts, starts[1:]):
                if ink[a] < 0:
                    line.append(" " * (b - a))
                else:
                    line.append("".join(chr(0x2800 + code) for code in bits[a:b].tolist()), style=colors[ink[a] % len(colors)])
            lines.append(line)
        return lines


def nice_ticks(low: float, high: float, count: int) -> List[float]:
    """Round numbers that lie inside ``low`` to ``high``."""
    span = high - low
    if not math.isfinite(span) or span <= 0:
        return [low]
    raw = span / max(1, count)
    size = 10.0 ** math.floor(math.log10(raw))
    step = next(m * size for m in (1, 2, 5, 10) if m * size >= raw)
    first = math.ceil(low / step - 1e-9) * step
    ticks = [first + k * step for k in range(int((high - first) / step + 1e-9) + 1)]
    return [0.0 if abs(t) < step * 1e-9 else t for t in ticks]


def _bounds(low: float, high: float) -> Tuple[float, float]:
    if not (math.isfinite(low) and math.isfinite(high)):
        return 0.0, 1.0
    if high - low < 1e-12:
        pad = abs(high) * 0.1 or 1.0
        return low - pad, high + pad
    pad = (high - low) * 0.04
    return low - pad, high + pad


def _axis(ticks: Iterable[float], low: float, high: float, width: int, unit: str) -> Text:
    """Numbers under the plot, placed where they belong and never touching."""
    cells = [" "] * width
    room = width - len(unit) - 1 if unit else width
    free = 0
    for t in ticks:
        label = f"{t:g}"
        middle = int(round((t - low) / (high - low or 1.0) * (width - 1)))
        at = max(0, middle - len(label) // 2) if middle else 0
        if t == low or (at >= free and at + len(label) <= room):
            cells[at:at + len(label)] = label
            free = at + len(label) + 1
    if unit:
        cells[width - len(unit):] = unit[:width]
    return Text("".join(cells[:width]), style=MUTED)


def frame(rows: List[Text], low: float, high: float, unit: str, x_axis: Optional[Text], levels: int = 3) -> Text:
    """Put a value axis to the left of ``rows`` and a time axis under them."""
    height = len(rows)
    marks = {}
    for t in nice_ticks(low, high, levels):
        marks.setdefault(min(height - 1, max(0, int((high - t) / (high - low) * height))), f"{t:g}")
    pad = max([len(m) for m in marks.values()] + [len(unit), 4])
    out = Text(no_wrap=True)
    if unit:
        out.append(f"{unit:>{pad}}\n", style=MUTED)
    for r, row in enumerate(rows):
        label = marks.get(r)
        out.append(f"{label or '':>{pad}} ", style=MUTED)
        out.append("┤" if label else "│", style=FAINT)
        out.append_text(row)
        out.append("\n")
    if x_axis is not None:
        out.append(" " * (pad + 2))
        out.append_text(x_axis)
    else:
        out.right_crop(1)
    return out


def envelope(y: np.ndarray, columns: int) -> Tuple[np.ndarray, np.ndarray]:
    """Lowest and highest value in each of ``columns`` equal slices."""
    y = np.nan_to_num(np.asarray(y, dtype=float), nan=0.0)
    if y.size == 0:
        return np.zeros(columns), np.zeros(columns)
    if y.size < columns:
        smooth = np.interp(np.linspace(0, y.size - 1, columns), np.arange(y.size), y)
        return smooth, smooth
    edges = np.linspace(0, y.size, columns + 1).astype(int)
    return np.minimum.reduceat(y, edges[:-1]), np.maximum.reduceat(y, edges[:-1])


def draw_lines(canvas: Canvas, rows: Sequence[np.ndarray], low: float, high: float, colors: Sequence[int]) -> None:
    across, down = canvas.dots
    scale = (down - 1) / (high - low)
    for y, color in zip(rows, colors):
        floor, ceiling = envelope(y, across)
        tops = np.clip(np.round((high - ceiling) * scale), 0, down - 1).astype(int)
        ends = np.clip(np.round((high - floor) * scale), 0, down - 1).astype(int)
        # Join each column to the one before it, so steep rises have no holes.
        joined_top, joined_end = tops.copy(), ends.copy()
        joined_end[1:] = np.maximum(ends[1:], tops[:-1] - 1)
        joined_top[1:] = np.minimum(tops[1:], ends[:-1] + 1)
        level = np.arange(down)[:, None]
        canvas.fill((level >= joined_top) & (level <= joined_end), color)


def plot_trace(trace: Trace, width: int = 80, height: int = 10, most: int = 4, axis: bool = True,
               colors: Optional[Sequence[int]] = None) -> Text:
    """A signal against time. With several rows, up to ``most`` share the plot."""
    count = trace.data.shape[0]
    pick = list(range(count)) if count <= most else list(np.linspace(0, count - 1, most).astype(int))
    data = [trace.data[i] for i in pick]
    low, high = _bounds(min(float(np.nanmin(d)) for d in data), max(float(np.nanmax(d)) for d in data))
    inner = max(10, width - 9)
    canvas = Canvas(inner, height)
    draw_lines(canvas, data, low, high, colors or list(range(len(data))))
    start, stop = trace.start, trace.start + trace.data.shape[1] * trace.dt
    unit, scale = ("s", 1000.0) if stop - start >= 10_000 else ("ms", 1.0)
    bottom = _axis(nice_ticks(start / scale, stop / scale, max(2, inner // 14)), start / scale, stop / scale, inner, unit)
    out = frame(canvas.rows(), low, high, trace.unit, bottom if axis else None)
    if len(data) > 1:
        out.append("\n" + " " * 7)
        for k, i in enumerate(pick):
            name = trace.labels[i] if i < len(trace.labels) else f"signal {i + 1}"
            out.append("● ", style=SERIES[(colors or range(len(data)))[k] % len(SERIES)])
            out.append(f"{name}   ", style=MUTED)
        if count > len(pick):
            out.append(f"({len(pick)} of {count} shown)", style=MUTED)
    return out


def plot_xy(x: Sequence[float], y: Sequence[float], width: int = 80, height: int = 10, x_name: str = "",
            unit: str = "") -> Text:
    """One value against another, such as firing rate against current."""
    order = np.argsort(np.asarray(x, dtype=float))
    xs, ys = np.asarray(x, dtype=float)[order], np.asarray(y, dtype=float)[order]
    low, high = _bounds(min(0.0, float(ys.min())), float(ys.max()))
    inner = max(10, width - 9)
    canvas = Canvas(inner, height)
    across = canvas.dots[0]
    if xs.size > 1 and xs[-1] > xs[0]:
        draw_lines(canvas, [np.interp(np.linspace(xs[0], xs[-1], across), xs, ys)], low, high, [0])
        # Mark what was really simulated; the line between is only a guide.
        cx = np.round((xs - xs[0]) / (xs[-1] - xs[0]) * (across - 1)).astype(int)
        cy = np.round((high - ys) / (high - low) * (canvas.dots[1] - 1)).astype(int)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                canvas.scatter(cx + dx, cy + dy)
        bottom = _axis(nice_ticks(xs[0], xs[-1], max(3, inner // 12)), xs[0], xs[-1], inner, x_name)
    else:
        bottom = Text(x_name, style=MUTED)
    return frame(canvas.rows(), low, high, unit, bottom)


def plot_raster(rec: Recording, width: int = 80, height: int = 10) -> Text:
    """Every spike as a dot: time across, neurons down."""
    inner = max(10, width - 9)
    if rec.units <= max(2, height) and rec.units <= 24:
        return _tick_raster(rec, inner)
    canvas = Canvas(inner, height)
    across, down = canvas.dots
    shades = np.zeros(rec.units, dtype=int)
    for k, (_, first, last) in enumerate(rec.groups):
        shades[int(first):int(last)] = k
    xs = np.minimum((rec.spike_times / rec.duration * across).astype(int), across - 1)
    ys = (rec.spike_ids * down // max(rec.units, 1)).astype(int)
    if rec.spike_times.size > across * down:
        # Too many spikes for the dots there are: light a dot when it is busier than usual.
        counts = np.zeros((down, across), dtype=int)
        np.add.at(counts, (ys, xs), 1)
        y, x = np.nonzero(counts > max(1.0, float(np.median(counts))))
        canvas.scatter(x, y, shades[np.minimum(rec.units - 1, y * rec.units // down)])
    else:
        canvas.scatter(xs, ys, shades[rec.spike_ids])
    bottom = _axis(nice_ticks(0, rec.duration, max(2, inner // 14)), 0, rec.duration, inner, "ms")
    out = Text(no_wrap=True)
    for r, row in enumerate(canvas.rows()):
        label = "neuron" if r == 0 else (f"{rec.units:,}" if r == height - 1 else "")
        out.append(f"{label:>6} ", style=MUTED)
        out.append("│", style=FAINT)
        out.append_text(row)
        out.append("\n")
    out.append(" " * 8)
    out.append_text(bottom)
    if rec.groups:
        out.append("\n" + " " * 8)
        for k, (name, first, last) in enumerate(rec.groups):
            out.append("● ", style=SERIES[k % len(SERIES)])
            out.append(f"{name} ({int(last) - int(first):,})   ", style=MUTED)
    return out


def _tick_raster(rec: Recording, inner: int) -> Text:
    out = Text(no_wrap=True)
    names = [rec.label(i) for i in range(rec.units)]
    pad = min(18, max([len(n) for n in names] + [4]))
    inner = max(10, inner + 6 - pad)
    for i, name in enumerate(names):
        counts, _ = np.histogram(rec.train(i), bins=inner, range=(0, rec.duration))
        out.append(f"{name[:pad]:>{pad}} ", style=MUTED)
        out.append("│", style=FAINT)
        out.append("".join(" ┃"[1] if c else " " for c in counts), style=SERIES[0])
        out.append("\n")
    out.append(" " * (pad + 2))
    out.append_text(_axis(nice_ticks(0, rec.duration, max(2, inner // 14)), 0, rec.duration, inner, "ms"))
    return out


def heat(level: float) -> str:
    """The colour for a level between 0 and 1."""
    spot = min(max(level, 0.0), 1.0) * (len(_HEAT) - 1)
    k = min(int(spot), len(_HEAT) - 2)
    a, b, part = _HEAT[k], _HEAT[k + 1], spot - k
    return "#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(a, b))


def plot_heat(data: np.ndarray, width: int, height: int) -> List[Text]:
    """A grid of values as colour, two rows to each character."""
    rows, cols = data.shape
    r_edges = np.linspace(0, rows, min(rows, height * 2) + 1).astype(int)
    c_edges = np.linspace(0, cols, min(cols, width) + 1).astype(int)
    small = np.add.reduceat(np.add.reduceat(data, r_edges[:-1], axis=0), c_edges[:-1], axis=1)
    small = small / np.outer(np.diff(r_edges), np.diff(c_edges))
    low, high = np.percentile(small, [2, 98])
    small = (small - low) / (high - low or 1.0)
    out = []
    for r in range(0, small.shape[0], 2):
        line = Text(no_wrap=True)
        under = small[r + 1] if r + 1 < small.shape[0] else None
        for c in range(small.shape[1]):
            style = heat(small[r, c]) + (f" on {heat(under[c])}" if under is not None else "")
            line.append("▀", style=style)
        out.append(line)
    return out


def plot_brain(rec: Recording, width: int = 80, height: int = 12) -> Text:
    """All 76 regions over time, front of the brain at the top, left half first."""
    from ..engine.brain import regions

    trace = rec.trace("activity")
    places = regions()
    inner = max(10, width - 9)
    out = Text(no_wrap=True)
    half = max(2, height // 2)
    for side, name in (("L", "left"), ("R", "right")):
        order = sorted((i for i, p in enumerate(places) if p.side == side), key=lambda i: -places[i].center[1])
        # Regions rest at different levels. Remove that, so the colours show the waves.
        waves = trace.data[order] - trace.data[order].mean(axis=1, keepdims=True)
        lines = plot_heat(waves, inner, half)
        for r, line in enumerate(lines):
            label = name if r == 0 else ("front" if r == 1 and len(lines) > 3 else ("back" if r == len(lines) - 1 else ""))
            out.append(f"{label:>6} ", style=MUTED)
            out.append("│", style=FAINT)
            out.append_text(line)
            out.append("\n")
    out.append(" " * 8)
    out.append_text(_axis(nice_ticks(0, rec.duration / 1000, max(2, inner // 14)), 0, rec.duration / 1000, inner, "s"))
    return out


def sparkline(values: Sequence[float], width: int = 24) -> str:
    """A one-line plot for tables."""
    data = np.asarray(list(values), dtype=float)
    if data.size == 0:
        return ""
    if data.size > width:
        edges = np.linspace(0, data.size, width + 1).astype(int)
        data = np.maximum.reduceat(data, edges[:-1])
    span = float(data.max() - data.min())
    if span <= 0:
        return _LEVELS[1 if data.max() == 0 else 4] * data.size
    return "".join(_LEVELS[1 + int(round((v - data.min()) / span * 7))] for v in data)
