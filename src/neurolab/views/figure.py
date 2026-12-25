"""Draw the panels of an analysis as text, or as a vector file that is ready for a paper."""

from __future__ import annotations

import math
from html import escape
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from rich.console import RenderableType
from rich.table import Table
from rich.text import Text

from ..engine.panels import pictures_of
from .term import ACCENT, FAINT, MUTED, SECOND, SERIES, HOT, Canvas, _axis, draw_lines, frame, heat as heat_color, nice_ticks

GREY = len(SERIES)
INKS = (*SERIES, "#7d8ba0")
_DIVERGE = ((124, 127, 242), (24, 32, 48), (14, 165, 160))


def _values(values: Sequence[Any]) -> np.ndarray:
    return np.array([np.nan if v is None else v for v in values], dtype=float)


def ink_of(series: Mapping[str, Any], k: int) -> int:
    color = series.get("color", k)
    return GREY if color == "soft" or not isinstance(color, int) or color >= len(SERIES) else color


def limits(panel: Mapping[str, Any], axis: str) -> Tuple[float, float]:
    """The range an axis has to cover, on its own scale (logarithms when it is logarithmic)."""
    log = panel.get(f"log_{axis}")
    given = panel.get(f"{axis}_range")
    if given:
        low, high = float(given[0]), float(given[1])
        return (math.log10(low), math.log10(high)) if log else (low, high)
    parts = [_values(s[axis]) for s in panel["series"]]
    if axis == "y":
        parts += [_values(s[k]) for s in panel["series"] for k in ("low", "high") if k in s]
    parts += [np.array([m[axis]], dtype=float) for m in panel.get("marks", []) if m.get(axis) is not None]
    every = np.concatenate(parts) if parts else np.empty(0)
    every = every[np.isfinite(every) & ((every > 0) if log else True)]
    if not every.size:
        return 0.0, 1.0
    if log:
        every = np.log10(every)
    low, high = float(every.min()), float(every.max())
    if axis == "y" and not log and 0 < low < 0.35 * high:
        low = 0.0
    if axis == "y" and not log and 0 > high > 0.35 * low:
        high = 0.0
    if high - low < 1e-12:
        pad = abs(high) * 0.1 or 1.0
        return low - pad, high + pad
    pad = (high - low) * (0.05 if axis == "y" else 0.0 if any(s["style"] in ("line", "area", "steps") for s in panel["series"]) else 0.04)
    return low - (pad if low or log else 0.0), high + pad


def ticks_for(low: float, high: float, count: int, log: bool) -> List[Tuple[float, str]]:
    if not log:
        return [(t, f"{t:g}") for t in nice_ticks(low, high, count)]
    first, last = math.ceil(low - 1e-9), math.floor(high + 1e-9)
    if last - first >= 2:
        step = max(1, (last - first + 1) // max(2, count))
        return [(float(k), f"{10.0 ** k:g}") for k in range(first, last + 1, step)]
    places = [m * 10.0 ** k for k in range(math.floor(low), last + 1) for m in (1, 2, 5)]
    places = [t for t in places if low - 1e-9 <= math.log10(t) <= high + 1e-9]
    if len(places) < 3:
        places = [t for t in nice_ticks(10 ** low, 10 ** high, count) if t > 0]
    return [(math.log10(t), f"{t:g}") for t in places]


def draw_panel(panel: Mapping[str, Any], width: int = 100, height: int = 11) -> List[RenderableType]:
    """The panel for a terminal, title first."""
    out: List[RenderableType] = []
    if panel.get("title"):
        head = Text(str(panel["title"]), style="bold")
        if panel.get("note"):
            head.append("   " + str(panel["note"]), style=MUTED)
        out.append(head)
    out += {"xy": _text_xy, "bars": _text_bars, "heat": _text_heat, "table": _text_table, "raster": _text_raster, "pictures": _text_pictures}[panel["type"]](panel, width, height)
    return out


def _names(panel: Mapping[str, Any]) -> Optional[Text]:
    named = [(s["name"], ink_of(s, k)) for k, s in enumerate(panel["series"]) if s.get("name")]
    if len(named) < 2:
        return None
    out = Text(" " * 7)
    for name, ink in named:
        out.append("● ", style=INKS[ink])
        out.append(f"{name}   ", style=MUTED)
    return out


def _text_xy(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    inner = max(10, width - 9)
    if panel.get("square"):
        height, inner = height + 5, min(inner, (height + 5) * 3)
    canvas = Canvas(inner, height)
    across, down = canvas.dots
    (x0, x1), (y0, y1) = limits(panel, "x"), limits(panel, "y")
    order = sorted(range(len(panel["series"])), key=lambda k: panel["series"][k].get("color") != "soft")
    for k in order:
        s = panel["series"][k]
        ink = ink_of(s, k)
        x, y = _values(s["x"]), _values(s["y"])
        with np.errstate(invalid="ignore", divide="ignore"):
            x = np.log10(x) if panel.get("log_x") else x
            y = np.log10(y) if panel.get("log_y") else y
        px, py = (x - x0) / (x1 - x0) * (across - 1), (y1 - y) / (y1 - y0) * (down - 1)
        good = np.isfinite(px) & np.isfinite(py)
        if s["style"] in ("dots", "both", "cross", "rings"):
            cx, cy = np.rint(px[good]).astype(int), np.rint(py[good]).astype(int)
            near = 1 if cx.size <= 60 else 0
            for dx in range(-near, near + 1):
                for dy in range(-near, near + 1):
                    canvas.scatter(cx + dx, cy + dy, ink)
        if s["style"] not in ("dots", "cross", "rings"):
            steady = good.all() and x.size > across and np.all(np.diff(px) >= 0) and np.ptp(np.diff(px)) < 1e-6 * across + 0.5
            if steady and px[0] < 1 and px[-1] > across - 2:
                draw_lines(canvas, [np.clip(y, y0, y1)], y0, y1, [ink])
            else:
                _stroke(canvas, px, py, ink, 3 if s["style"] == "dash" else 1)
    for m in panel.get("marks", []):
        if m.get("x") is not None:
            at = math.log10(m["x"]) if panel.get("log_x") else m["x"]
            col = int(round((at - x0) / (x1 - x0) * (across - 1)))
            canvas.scatter(np.full(down // 2 + 1, col), np.arange(0, down + 1, 2)[: down // 2 + 1], GREY)
        elif m.get("y") is not None:
            at = math.log10(m["y"]) if panel.get("log_y") else m["y"]
            row = int(round((y1 - at) / (y1 - y0) * (down - 1)))
            canvas.scatter(np.arange(0, across, 3), np.full(len(range(0, across, 3)), row), GREY)
    rows = canvas.rows(INKS)
    body = _framed(rows, ticks_for(y0, y1, 4, bool(panel.get("log_y"))), y0, y1, _text_axis(panel, x0, x1, inner))
    out: List[RenderableType] = []
    if panel.get("y"):
        out.append(Text(str(panel["y"]), style=MUTED))
    out.append(body)
    names = _names(panel)
    if names:
        out.append(names)
    said = [m["label"] if any(c.isdigit() for c in m["label"]) else f"{m['label']} at {m.get('x', m.get('y')):.4g}" for m in panel.get("marks", []) if m.get("label")]
    if said:
        out.append(Text(" " * 7 + "┊ " + ", ".join(said), style=MUTED))
    return out


def _stroke(canvas: Canvas, px: np.ndarray, py: np.ndarray, ink: int, gap: int = 1) -> None:
    """Join points by straight lines, wherever they go. Gaps stay open."""
    across, down = canvas.dots
    xs, ys = [], []
    for a, b, c, d in zip(px[:-1], py[:-1], px[1:], py[1:]):
        if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(c) and math.isfinite(d)):
            continue
        if max(a, c) < 0 or min(a, c) > across or max(b, d) < 0 or min(b, d) > down:
            continue
        n = int(min(4 * (across + down), max(abs(c - a), abs(d - b)))) + 1
        part = np.linspace(0, 1, n + 1)
        xs.append(a + (c - a) * part)
        ys.append(b + (d - b) * part)
    if not xs:
        return
    x, y = np.rint(np.concatenate(xs)).astype(int), np.rint(np.concatenate(ys)).astype(int)
    if gap > 1:
        keep = (np.arange(x.size) // 4) % 2 == 0
        x, y = x[keep], y[keep]
    canvas.scatter(x, y, ink)


def _framed(rows: List[Text], ticks: Sequence[Tuple[float, str]], low: float, high: float, x_axis: Text) -> Text:
    height = len(rows)
    marks: Dict[int, str] = {}
    for t, label in ticks:
        marks.setdefault(min(height - 1, max(0, int((high - t) / (high - low) * height))), label)
    pad = max([len(m) for m in marks.values()] + [6])
    out = Text(no_wrap=True)
    for r, row in enumerate(rows):
        label = marks.get(r)
        out.append(f"{label or '':>{pad}} ", style=MUTED)
        out.append("┤" if label else "│", style=FAINT)
        out.append_text(row)
        out.append("\n")
    out.append(" " * (pad + 2))
    out.append_text(x_axis)
    return out


def _text_axis(panel: Mapping[str, Any], low: float, high: float, inner: int) -> Text:
    unit = str(panel.get("x", ""))
    if not panel.get("log_x"):
        return _axis(nice_ticks(low, high, max(2, inner // 14)), low, high, inner, unit)
    cells = [" "] * inner
    for t, label in ticks_for(low, high, max(2, inner // 14), True):
        at = max(0, min(inner - len(label), int(round((t - low) / (high - low) * (inner - 1))) - len(label) // 2))
        if at + len(label) < inner - len(unit) - 1:
            cells[at:at + len(label)] = label
    cells[inner - len(unit):] = unit[:inner]
    return Text("".join(cells[:inner]), style=MUTED)


def _text_bars(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    names, labels = panel["names"], panel["labels"]
    rows = np.array([_values(r) for r in panel["values"]])
    top = max(float(np.nanmax(np.abs(rows))) if rows.size and np.isfinite(rows).any() else 0.0, abs(panel.get("line_at") or 0.0)) or 1.0
    if len(labels) > 24 and len(rows) == 1:  # many bars: draw their outline
        shown = {"series": [{"name": "", "x": list(range(len(labels))), "y": panel["values"][0], "style": "line"}], "x": panel.get("x", ""), "y": panel.get("y", "")}
        try:
            shown["series"][0]["x"] = [float(v) for v in labels]
        except ValueError:
            pass
        return _text_xy(shown, width, height)
    pad = min(30, max((len(v) for v in labels), default=0))
    room = max(10, min(60, width - pad - 14))
    grid = Table.grid(padding=(0, 1))
    grid.add_column(justify="right", style=MUTED, no_wrap=True, max_width=pad)
    grid.add_column(no_wrap=True)
    grid.add_column(justify="right", no_wrap=True)
    for i, label in enumerate(labels):
        for k, row in enumerate(rows):
            value = row[i]
            size = 0.0 if not np.isfinite(value) else abs(value) / top * room
            bar = Text("█" * int(size) + ("" if size - int(size) < 0.25 else "▌"), style=INKS[min(k, GREY)] if value >= 0 else HOT)
            grid.add_row(Text(label if k == 0 else ""), bar, Text("–" if not np.isfinite(value) else f"{value:.3g}"))
    out: List[RenderableType] = [grid]
    if len(names) > 1:
        out.append(Text(" " * 2).join(Text.assemble(("● ", INKS[min(k, GREY)]), (n, MUTED)) for k, n in enumerate(names)))
    foot = [panel.get("y") or ""] + ([f"{panel['line_label']}: {panel['line_at']:.3g}"] if panel.get("line_at") is not None else [])
    if any(foot):
        out.append(Text(", ".join(f for f in foot if f), style=MUTED))
    return out


def diverge(level: float) -> str:
    """A colour from violet (-1) over dark to teal (1)."""
    spot = (min(max(level, -1.0), 1.0) + 1.0)
    a, b = (_DIVERGE[0], _DIVERGE[1]) if spot < 1 else (_DIVERGE[1], _DIVERGE[2])
    part = spot if spot < 1 else spot - 1
    return "#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(a, b))


def grid_of(panel: Mapping[str, Any]) -> np.ndarray:
    return _values(panel["grid"]).reshape(panel["rows"], panel["cols"])


def _text_head(panel: Mapping[str, Any], height: int) -> List[RenderableType]:
    """A scalp map in half blocks: each character is two square points."""
    grid = grid_of(panel)[::-1]
    low, high = panel["limits"]
    side = 2 * (height + 4)
    picks = np.linspace(0, grid.shape[0] - 1, side).round().astype(int)
    small = grid[np.ix_(picks, picks)]

    def color(v: float) -> str:
        level = (v - low) / (high - low or 1.0)
        return diverge(level * 2 - 1) if panel.get("diverging") else heat_color(level)

    out = Text(" " * (10 + side // 2 - 2) + "nose\n", style=MUTED, no_wrap=True)
    for r in range(0, side, 2):
        out.append(" " * 10)
        for c in range(side):
            up, down = small[r, c], small[r + 1, c]
            if np.isfinite(up) and np.isfinite(down):
                out.append("▀", style=f"{color(up)} on {color(down)}")
            elif np.isfinite(up):
                out.append("▀", style=color(up))
            else:
                out.append("▄" if np.isfinite(down) else " ", style=color(down) if np.isfinite(down) else "")
        if r // 2 < 4:
            best = sorted(panel["head"], key=lambda q: -abs(q[3]))
            if r // 2 < len(best):
                out.append(f"     {best[r // 2][0]:<4} {best[r // 2][3]:.3g} {panel.get('z', '')}", style=MUTED)
        out.append("\n")
    out.append(" " * 10)
    for k in range(18):
        out.append("█", style=color(low + (high - low) * k / 17))
    out.append(f"  {low:.3g} to {high:.3g} {panel.get('z', '')}", style=MUTED)
    return [out]


def _text_pictures(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    """As many as fit beside each other, two points of a picture in one letter."""
    every = pictures_of(panel)
    rows, cols = every.shape[1:]
    skip = max(1, math.ceil(max(rows, cols) / 32))
    small = every[:, ::skip, ::skip] if skip > 1 else every
    rows, cols = small.shape[1:]
    show = max(1, min(len(small), (width - 2) // (cols + 2)))
    out = Text(no_wrap=True)

    def ink(v: float) -> str:
        return diverge(v) if panel["signed"] else heat_color(v)

    for r in range(0, rows, 2):
        for k in range(show):
            for c in range(cols):
                out.append("▀", style=f"{ink(small[k, r, c])} on {ink(small[k, r + 1, c]) if r + 1 < rows else 'default'}")
            out.append("  ")
        out.append("\n")
    if panel["labels"]:
        for k in range(show):
            out.append(str(panel["labels"][k])[:cols].ljust(cols + 2), style=MUTED)
        out.append("\n")
    if show < len(small):
        out.append(f"{show} of {len(small)}. See the others with --report.", style=MUTED)
    out.rstrip()
    return [out]


def _text_heat(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    if panel.get("head"):
        return _text_head(panel, height)
    grid = grid_of(panel)[::-1]  # row 0 goes to the bottom
    rows, cols = grid.shape
    low, high = panel["limits"]
    inner = max(10, width - 12)
    tall = min(rows, (height + 3) * 2)
    r_at = np.linspace(0, rows, tall + 1).astype(int)
    c_at = np.linspace(0, cols, min(cols, inner) + 1).astype(int)
    wide = max(1, min(inner // max(1, cols), 6)) if cols < inner else 1
    stretch = max(1, (height + 3) // max(1, (tall + 1) // 2)) if tall < height else 1

    kinds = panel.get("classes")

    def color(value: float) -> str:
        if not np.isfinite(value):
            return "#1c2740"
        if kinds:
            return kinds[min(max(int(round(value)), 0), len(kinds) - 1)][1]
        if panel.get("diverging"):
            return diverge((value - low) / (high - low or 1.0) * 2 - 1)
        return heat_color((value - low) / (high - low or 1.0))

    with np.errstate(invalid="ignore"):
        blend = np.nanmedian if kinds else np.nanmean
        small = np.array([[blend(grid[r_at[r]:r_at[r + 1], c_at[c]:c_at[c + 1]]) if np.isfinite(grid[r_at[r]:r_at[r + 1], c_at[c]:c_at[c + 1]]).any()
                           else np.nan for c in range(len(c_at) - 1)] for r in range(len(r_at) - 1)])
    out = Text(no_wrap=True)
    labels = (panel.get("y_names") or [f"{v:.4g}" for v in panel["ys"]])[::-1]
    pair = stretch == 1
    shown = range(0, small.shape[0], 2) if pair else range(small.shape[0])
    lines = len(shown) * stretch
    every = max(1, lines // 5) if not panel.get("y_names") or rows > height * 2 else 1
    n = 0
    for r in shown:
        for _ in range(stretch):
            source = r_at[r]
            label = str(labels[source])[:9] if n % every == 0 and (n // stretch * stretch == n) else ""
            out.append(f"{label:>9} ", style=MUTED)
            for c in range(small.shape[1]):
                under = small[r + 1, c] if pair and r + 1 < small.shape[0] else None
                out.append(("▀" if pair else "█") * wide, style=color(small[r, c]) + (f" on {color(under)}" if under is not None else ""))
            out.append("\n")
            n += 1
    across = (len(c_at) - 1) * wide
    xs = panel["xs"]
    names = panel.get("x_names")
    if names:
        cells = "".join(f"{str(v)[:max(1, wide - 1)]:<{wide}}" for v in names) if wide > 2 else f"{names[0]} … {names[-1]}"
        out.append(" " * 10 + cells, style=MUTED)
    else:
        out.append(" " * 10)
        out.append_text(_axis(nice_ticks(xs[0], xs[-1], max(2, across // 12)), xs[0], xs[-1], max(across, 10), str(panel.get("x", ""))[: max(10, across) - 1]))
    out.append("\n" + " " * 10)
    if kinds:
        for name, ink in kinds:
            out.append("■ ", style=ink)
            out.append(f"{name}   ", style=MUTED)
        if panel.get("y"):
            out.append(f"  up: {panel['y']}", style=MUTED)
        return [out]
    for k in range(18):
        out.append("█", style=color(low + (high - low) * k / 17))
    out.append(f"  {low:.3g} to {high:.3g} {panel.get('z', '')}" + (f",  up: {panel['y']}" if panel.get("y") else ""), style=MUTED)
    return [out]


def _text_table(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    from .present import table

    rows = panel["rows"]
    right = [i for i in range(len(panel["columns"])) if rows and all(isinstance(r[i], (int, float)) or r[i] is None for r in rows)]
    out: List[RenderableType] = [table(panel["columns"], rows[:40], right)]
    if len(rows) > 40:
        out.append(Text(f"and {len(rows) - 40} more, in the report", style=MUTED))
    return out


def _text_raster(panel: Mapping[str, Any], width: int, height: int) -> List[RenderableType]:
    trains = panel["trains"]
    inner = max(10, width - 9)
    height = max(2, min(height, (len(trains) + 3) // 4 if len(trains) > 8 else len(trains)))
    canvas = Canvas(inner, height)
    across, down = canvas.dots
    lo, hi = panel["span"]
    colors = panel.get("colors")
    for k, train in enumerate(trains):
        if train:
            x = np.clip(((_values(train) - lo) / (hi - lo or 1.0) * across).astype(int), 0, across - 1)
            top = int(k * down / len(trains))
            for y in range(top, max(top + 1, int((k + 1) * down / len(trains)) - (len(trains) <= 8))):
                canvas.scatter(x, np.full(x.size, y), min(colors[k], GREY) if colors else 0)
    names = panel.get("names") or []
    out = Text(no_wrap=True)
    for r, row in enumerate(canvas.rows(INKS)):
        label = str(names[r])[:7] if len(names) == height else ("1" if r == 0 else str(len(trains)) if r == height - 1 else "")
        out.append(f"{label:>7} ", style=MUTED)
        out.append("│", style=FAINT)
        out.append_text(row)
        out.append("\n")
    out.append(" " * 9)
    out.append_text(_axis(nice_ticks(lo, hi, max(2, inner // 14)), lo, hi, inner, str(panel.get("x", ""))))
    return [out]


# -- a vector file for a paper ----------------------------------------------------------------------

PAPER = ("#0b7a75", "#4f46e5", "#c2375a", "#9a6410", "#6b7785")
FONT = "Helvetica, Arial, sans-serif"


def write_svg(panels: Sequence[Mapping[str, Any]], width: float = 510.0) -> str:
    """Every panel under each other on white, 180 mm wide at the usual size: a full page column of a journal."""
    out: List[str] = []
    top = 14.0
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for k, p in enumerate(panels):
        height = _svg_height(p, width)
        out.append(f'<g transform="translate(0 {top:.1f})">')
        if len(panels) > 1 and k < 26:
            out.append(f'<text x="6" y="10" font-size="12" font-weight="700">{letters[k]}</text>')
        out.append(f'<text x="52" y="10" font-size="10" font-weight="600">{escape(str(p.get("title", "")))}</text>')
        out += {"xy": _svg_xy, "bars": _svg_bars, "heat": _svg_heat, "table": _svg_table, "raster": _svg_raster, "pictures": _svg_pictures}[p["type"]](p, width, height)
        out.append("</g>")
        top += height + 16
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {top:.0f}" width="180mm" font-family="{FONT}" font-size="8" fill="#1a2230">'
            f'<rect width="100%" height="100%" fill="#fff"/>{"".join(out)}</svg>\n')


def lying(p: Mapping[str, Any]) -> bool:
    """Bars with long names lie down, so that the names can be read."""
    return (p["type"] == "bars" and len(p["values"]) == 1 and not p.get("errors")
            and len(p["labels"]) > 4 and max(map(len, p["labels"])) > 12)


def _svg_height(p: Mapping[str, Any], width: float) -> float:
    if lying(p):
        return 40.0 + 11.0 * len(p["labels"]) + (10.0 if p.get("line_at") is not None else 0.0)
    if p["type"] == "pictures":
        across, size, step = _tiles(p, width)
        return 26.0 + math.ceil(p["count"] / across) * step
    if p["type"] == "table":
        return 34.0 + 12.0 * len(p["rows"])
    if p["type"] == "raster":
        return min(300.0, max(70.0, 60 + 2.2 * len(p["trains"])))
    if p["type"] == "heat" or p.get("square"):
        return 250.0
    return 170.0


def _svg_box(width: float, height: float, right: float = 12.0) -> Tuple[float, float, float, float]:
    return 52.0, 20.0, width - 52.0 - right, height - 52.0


def _svg_axes(p: Mapping[str, Any], box: Tuple[float, float, float, float], x: Tuple[float, float], y: Tuple[float, float],
              yticks: bool = True, xticks: bool = True) -> List[str]:
    bx, by, bw, bh = box
    out = [f'<path d="M{bx:.1f} {by:.1f}V{by + bh:.1f}H{bx + bw:.1f}" fill="none" stroke="#1a2230" stroke-width=".8"/>']
    if xticks:
        for t, label in ticks_for(x[0], x[1], 7, bool(p.get("log_x"))):
            px = bx + (t - x[0]) / (x[1] - x[0]) * bw
            out.append(f'<path d="M{px:.1f} {by + bh:.1f}v3" stroke="#1a2230" stroke-width=".8"/><text x="{px:.1f}" y="{by + bh + 12:.1f}" text-anchor="middle">{label}</text>')
    if yticks:
        for t, label in ticks_for(y[0], y[1], 5, bool(p.get("log_y"))):
            py = by + bh - (t - y[0]) / (y[1] - y[0]) * bh
            out.append(f'<path d="M{bx:.1f} {py:.1f}h-3" stroke="#1a2230" stroke-width=".8"/><text x="{bx - 5:.1f}" y="{py + 2.8:.1f}" text-anchor="end">{label}</text>')
    if p.get("x"):
        out.append(f'<text x="{bx + bw / 2:.1f}" y="{by + bh + 25:.1f}" text-anchor="middle">{escape(str(p["x"]))}</text>')
    if p.get("y"):
        out.append(f'<text transform="translate(12 {by + bh / 2:.1f}) rotate(-90)" text-anchor="middle">{escape(str(p["y"]))}</text>')
    return out


def _svg_xy(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    box = _svg_box(width, height)
    if p.get("square"):
        box = (box[0], box[1], box[3] * 1.15, box[3])
    bx, by, bw, bh = box
    x, y = limits(p, "x"), limits(p, "y")
    out = _svg_axes(p, box, x, y)
    named = []

    def place(a: Any, b: Any) -> Tuple[np.ndarray, np.ndarray]:
        a, b = _values(a), _values(b)
        with np.errstate(invalid="ignore", divide="ignore"):
            a, b = np.log10(a) if p.get("log_x") else a, np.log10(b) if p.get("log_y") else b
        return bx + (a - x[0]) / (x[1] - x[0]) * bw, by + bh - (b - y[0]) / (y[1] - y[0]) * bh

    out.append(f'<svg x="{bx}" y="{by}" width="{bw}" height="{bh}" viewBox="{bx} {by} {bw} {bh}">')
    if p.get("field"):
        out.append(_svg_arrows(p["field"], place, bw, bh))
    for k, s in enumerate(p["series"]):
        ink = PAPER[ink_of(s, k)]
        px, py = place(s["x"], s["y"])
        if "low" in s:
            (ax, ay), (_, cy) = place(s["x"], s["low"]), place(s["x"], s["high"])
            good = np.isfinite(ay) & np.isfinite(cy)
            ring = [f"{a:.1f},{b:.1f}" for a, b in zip(ax[good], ay[good])] + [f"{a:.1f},{b:.1f}" for a, b in zip(ax[good][::-1], cy[good][::-1])]
            out.append(f'<polygon points="{" ".join(ring)}" fill="{ink}" opacity=".18"/>')
        if s["style"] not in ("dots", "cross", "rings"):
            path, pen = [], "M"
            for a, b in zip(px, py):
                if math.isfinite(a) and math.isfinite(b):
                    path.append(f"{pen}{a:.1f} {b:.1f}")
                    pen = "L"
                else:
                    pen = "M"
            dash = ' stroke-dasharray="4 3"' if s["style"] == "dash" else ""
            out.append(f'<path d="{"".join(path)}" fill="none" stroke="{ink}" stroke-width="1.1" stroke-linejoin="round"{dash}/>')
        if s["style"] == "rings":
            out += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="2.6" fill="#fff" stroke="{ink}" stroke-width="1.2"/>' for a, b in zip(px, py) if math.isfinite(a) and math.isfinite(b)]
        if s["style"] in ("dots", "both", "cross"):
            size = 2.2 if len(px) <= 200 else 1.1
            out += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{size}" fill="{ink}"/>' for a, b in zip(px, py) if math.isfinite(a) and math.isfinite(b)]
        if s.get("name"):
            named.append((s["name"], ink))
    for m in p.get("marks", []):
        if m.get("x") is not None:
            at, _ = place([m["x"]], [1])
            out.append(f'<path d="M{at[0]:.1f} {by}v{bh}" stroke="#6b7785" stroke-width=".7" stroke-dasharray="2 2"/><text x="{at[0] + 3:.1f}" y="{by + 8}" fill="#4a5a70">{escape(str(m.get("label", "")))}</text>')
        elif m.get("y") is not None:
            _, at = place([1], [m["y"]])
            out.append(f'<path d="M{bx} {at[0]:.1f}h{bw}" stroke="#6b7785" stroke-width=".7" stroke-dasharray="2 2"/><text x="{bx + bw - 3:.1f}" y="{at[0] - 3:.1f}" text-anchor="end" fill="#4a5a70">{escape(str(m.get("label", "")))}</text>')
    out.append("</svg>")
    if len(named) > 1:
        out += _svg_names(named, bx + bw)
    return out


def _svg_arrows(field: Mapping[str, Any], place: Any, bw: float, bh: float) -> str:
    x, y = place(field["x"], field["y"])
    unit = min(bw / 23, bh / 14) * 1.35
    path = []
    for a, b, u, v in zip(x, y, _values(field["dx"]), _values(field["dy"])):
        size = math.hypot(u, v)
        if not (math.isfinite(a + b + u + v) and size):
            continue
        dx, dy = u * bw, -v * bh
        scale = size * unit / math.hypot(dx, dy)
        dx, dy = dx * scale, dy * scale
        turn, tx, ty = math.atan2(dy, dx), a + dx / 2, b + dy / 2
        path.append(f"M{a - dx / 2:.1f} {b - dy / 2:.1f}L{tx:.1f} {ty:.1f}L{tx - 2 * math.cos(turn - 0.5):.1f} {ty - 2 * math.sin(turn - 0.5):.1f}"
                    f"M{tx:.1f} {ty:.1f}L{tx - 2 * math.cos(turn + 0.5):.1f} {ty - 2 * math.sin(turn + 0.5):.1f}")
    return f'<path d="{"".join(path)}" fill="none" stroke="#6b7785" stroke-width=".5" opacity=".6"/>'


def _svg_names(named: Sequence[Tuple[str, str]], right: float) -> List[str]:
    out, at = [], right
    for name, ink in reversed(named):
        at -= 4.4 * len(name) + 16
        out.append(f'<rect x="{at:.1f}" y="4" width="9" height="3" fill="{ink}"/><text x="{at + 12:.1f}" y="8.5">{escape(name)}</text>')
    return out


def _svg_lying_bars(p: Mapping[str, Any], width: float) -> List[str]:
    row = _values(p["values"][0])
    left = min(190.0, 16 + 4.2 * max(map(len, p["labels"])))
    line = p.get("line_at")
    low, high = min(0.0, float(np.nanmin(row))), max(0.0, line or 0.0, float(np.nanmax(row))) or 1.0
    top = 20 if line is None else 30
    reach = width - left - 40
    zero = left + (0 - low) / (high - low) * reach
    out = []
    for i, (label, v) in enumerate(zip(p["labels"], row)):
        y = top + 11.0 * i
        out.append(f'<text x="{left - 6:.1f}" y="{y + 7:.1f}" text-anchor="end">{escape(label)}</text>')
        if math.isfinite(v):
            long = v / (high - low) * reach
            out.append(f'<rect x="{min(zero, zero + long):.1f}" y="{y:.1f}" width="{abs(long):.1f}" height="8.5" fill="{PAPER[0]}"/>'
                       f'<text x="{max(zero, zero + long) + 4:.1f}" y="{y + 7:.1f}">{v:.3g}</text>')
    out.append(f'<path d="M{zero:.1f} {top - 2}V{top + 11 * len(row)}" stroke="#1a2230" stroke-width=".8"/>'
               f'<text x="{left:.1f}" y="{top + 11 + 11 * len(row)}" fill="#4a5a70">{escape(str(p.get("y", "")))}</text>')
    if line is not None:
        x = zero + line / (high - low) * reach
        out.append(f'<path d="M{x:.1f} {top - 6}V{top + 11 * len(row)}" stroke="#1a2230" stroke-width=".8" stroke-dasharray="3 2"/>'
                   f'<text x="{x:.1f}" y="{top - 9}" text-anchor="{"end" if x > left + reach / 2 else "start"}">{escape(p.get("line_label", ""))}</text>')
    return out


def _svg_bars(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    if lying(p):
        return _svg_lying_bars(p, width)
    box = _svg_box(width, height)
    bx, by, bw, bh = box
    rows = [_values(r) for r in p["values"]]
    errors = [_values(r) for r in p.get("errors", [])]
    every = np.concatenate([*rows, *[r + e for r, e in zip(rows, errors)], np.array([p.get("line_at") or 0.0])])
    low, high = min(0.0, float(np.nanmin(every))), max(0.0, float(np.nanmax(every)))
    high += (high - low) * 0.06 or 1.0
    n = len(p["labels"])
    out = _svg_axes(p, box, (0, 1), (low, high), xticks=False)
    slot = bw / max(1, n)
    zero = by + bh - (0 - low) / (high - low) * bh
    for i, label in enumerate(p["labels"]):
        each = slot * 0.76 / len(rows)
        for k, row in enumerate(rows):
            if math.isfinite(row[i]):
                tall = row[i] / (high - low) * bh
                left = bx + i * slot + slot * 0.12 + k * each
                out.append(f'<rect x="{left:.1f}" y="{min(zero, zero - tall):.1f}" width="{max(0.5, each - 0.8):.1f}" height="{abs(tall):.1f}" fill="{PAPER[min(k, 4)]}"/>')
                if errors:
                    e = errors[k][i] / (high - low) * bh
                    out.append(f'<path d="M{left + each / 2:.1f} {zero - tall - e:.1f}V{zero - tall + e:.1f}" stroke="#1a2230" stroke-width=".8"/>')
        if n <= 30 or i % math.ceil(n / 12) == 0:
            out.append(f'<text x="{bx + (i + 0.5) * slot:.1f}" y="{by + bh + 11:.1f}" text-anchor="middle">{escape(label)}</text>')
    if p.get("line_at") is not None:
        at = by + bh - (p["line_at"] - low) / (high - low) * bh
        out.append(f'<path d="M{bx} {at:.1f}h{bw}" stroke="#6b7785" stroke-width=".8" stroke-dasharray="3 2"/><text x="{bx + bw}" y="{at - 3:.1f}" text-anchor="end" fill="#4a5a70">{escape(p.get("line_label", ""))}</text>')
    if len(p["names"]) > 1:
        out += _svg_names([(name, PAPER[min(k, 4)]) for k, name in enumerate(p["names"])], bx + bw)
    return out


def paper_heat(level: float, diverging: bool) -> str:
    """White is nothing, darker is more."""
    stops = ((79, 70, 229), (247, 249, 251), (11, 122, 117)) if diverging else ((247, 251, 252), (94, 184, 178), (6, 60, 72))
    spot = min(max(level, 0.0), 1.0) * 2
    a, b = stops[min(1, int(spot))], stops[min(2, int(spot) + 1)]
    part = spot - min(1, int(spot))
    return "#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(a, b))


def _svg_head(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    grid, (low, high) = grid_of(p), p["limits"]
    rows, cols = grid.shape
    span = p["xs"][-1]
    m = min((width - 80) / 2, (height - 40) / 2)
    cx, cy, u = 10 + m, 24 + m, m / span
    step = 2 * m / (cols - 1)
    out = [f'<clipPath id="head"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{u:.1f}"/></clipPath><g clip-path="url(#head)">']
    for r in range(rows):
        for c in range(cols):
            if math.isfinite(grid[r, c]):
                level = (grid[r, c] - low) / (high - low or 1)
                out.append(f'<rect x="{cx - m + (c - 0.5) * step:.2f}" y="{cy + m - (r + 0.5) * step:.2f}" width="{step + 0.2:.2f}" height="{step + 0.2:.2f}" '
                           f'fill="{paper_heat(level, bool(p.get("diverging")))}"/>')
    out.append(f'</g><g fill="none" stroke="#1a2230" stroke-width="1"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{u:.1f}"/>'
               f'<path d="M{cx - u * .12:.1f} {cy - u * .985:.1f}L{cx:.1f} {cy - u * 1.1:.1f}L{cx + u * .12:.1f} {cy - u * .985:.1f}"/>'
               f'<ellipse cx="{cx - u * 1.05:.1f}" cy="{cy:.1f}" rx="{u * .05:.1f}" ry="{u * .16:.1f}"/><ellipse cx="{cx + u * 1.05:.1f}" cy="{cy:.1f}" rx="{u * .05:.1f}" ry="{u * .16:.1f}"/></g>')
    top = sorted(p["head"], key=lambda q: -abs(q[3]))[:3]
    for q in p["head"]:
        x, y = cx + q[1] * u, cy - q[2] * u
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.1" fill="#1a2230"/>')
        if q in top:
            out.append(f'<text x="{x:.1f}" y="{y - 3:.1f}" text-anchor="middle" font-size="6.5">{escape(str(q[0]))}</text>')
    kx, kh = cx + m + 12, m * 1.2
    for k in range(40):
        out.append(f'<rect x="{kx:.1f}" y="{cy + kh / 2 - (k + 1) * kh / 40:.2f}" width="8" height="{kh / 40 + 0.2:.2f}" fill="{paper_heat(k / 39, bool(p.get("diverging")))}"/>')
    out.append(f'<text x="{kx + 11:.1f}" y="{cy - kh / 2 + 6:.1f}">{high:.3g}</text><text x="{kx + 11:.1f}" y="{cy + kh / 2:.1f}">{low:.3g}</text>'
               f'<text x="{kx:.1f}" y="{cy - kh / 2 - 6:.1f}">{escape(str(p.get("z", "")))}</text>')
    return out


def _tiles(p: Mapping[str, Any], width: float) -> Tuple[int, float, float]:
    """How many pictures fit side by side, how large one is, and how far down the next row begins."""
    size = 120.0 if p["count"] == 1 else 62.0 if p["count"] < 7 else 40.0
    return max(1, min(int(p["count"]), int((width - 64) // (size + 6)))), size, size + (14 if p["labels"] else 6)


def _svg_pictures(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    across, size, step = _tiles(p, width)
    out = []
    for k, picture in enumerate(pictures_of(p)):
        x, y = 52 + (k % across) * (size + 6), 18 + (k // across) * step
        out.append(f'<image x="{x:.1f}" y="{y:.1f}" width="{size:g}" height="{size:g}" style="image-rendering:pixelated" href="{png(picture, bool(p["signed"]))}"/>'
                   f'<rect x="{x:.1f}" y="{y:.1f}" width="{size:g}" height="{size:g}" fill="none" stroke="#c9cfd6" stroke-width=".5"/>')
        if p["labels"]:
            out.append(f'<text x="{x:.1f}" y="{y + size + 9:.1f}" font-size="7">{escape(str(p["labels"][k]))[:18]}</text>')
    return out


def png(picture: np.ndarray, signed: bool) -> str:
    """One picture as an address that holds all of it. Ink on white, or two colours for above and below zero."""
    import base64
    import struct
    import zlib

    v = np.clip(picture, -1, 1)
    inks = np.where((v > 0)[..., None], (79, 70, 229), (194, 55, 90)) if signed else np.full((*v.shape, 3), 21)
    rgb = np.round(255 + (inks - 255) * np.abs(v)[..., None]).astype(np.uint8)
    rows = b"".join(b"\0" + r.tobytes() for r in rgb)

    def part(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    whole = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", v.shape[1], v.shape[0], 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 9)) + part(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(whole).decode()


def _svg_heat(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    if p.get("head"):
        return _svg_head(p, width, height)
    kinds = p.get("classes")
    box = _svg_box(width, height, 12 if kinds else 70)
    bx, by, bw, bh = box
    grid, (low, high) = grid_of(p), p["limits"]
    rows, cols = grid.shape
    out = []
    for r in range(rows):
        for c in range(cols):
            if math.isfinite(grid[r, c]):
                out.append(f'<rect x="{bx + c * bw / cols:.2f}" y="{by + bh - (r + 1) * bh / rows:.2f}" width="{bw / cols + 0.15:.2f}" height="{bh / rows + 0.15:.2f}" '
                           f'fill="{kinds[int(round(grid[r, c]))][1] if kinds else paper_heat((grid[r, c] - low) / (high - low or 1), bool(p.get("diverging")))}"/>')

    def edges(values: Sequence[float], count: int) -> Tuple[float, float]:
        half = (values[-1] - values[0]) / max(1, count - 1) / 2 or 0.5
        return values[0] - half, values[-1] + half

    out += _svg_axes(p, box, edges(p["xs"], cols), edges(p["ys"], rows), yticks=not p.get("y_names"), xticks=not p.get("x_names"))
    for key, count in (("y_names", rows), ("x_names", cols)):
        for i, name in enumerate(p.get(key) or []):
            if count <= 30 or i % math.ceil(count / 20) == 0:
                x, y = (bx - 5, by + bh - (i + 0.5) * bh / rows + 2.5) if key == "y_names" else (bx + (i + 0.5) * bw / cols, by + bh + 11)
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{"end" if key == "y_names" else "middle"}" font-size="{min(8, bh / rows if key == "y_names" else 8):.1f}">{escape(str(name))[:16]}</text>')
    if kinds:
        return out + _svg_names(kinds, bx + bw)
    for k in range(40):
        out.append(f'<rect x="{bx + bw + 14}" y="{by + bh - (k + 1) * bh / 40:.2f}" width="9" height="{bh / 40 + 0.2:.2f}" fill="{paper_heat(k / 39, bool(p.get("diverging")))}"/>')
    out.append(f'<text x="{bx + bw + 26}" y="{by + 6}">{high:.3g}</text><text x="{bx + bw + 26}" y="{by + bh}">{low:.3g}</text>'
               f'<text transform="translate({bx + bw + 48} {by + bh / 2}) rotate(-90)" text-anchor="middle">{escape(str(p.get("z", "")))}</text>')
    return out


def _svg_table(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    from .present import number

    step = (width - 60) / max(1, len(p["columns"]))
    out = [f'<text x="{52 + i * step:.1f}" y="26" fill="#4a5a70">{escape(str(c))}</text>' for i, c in enumerate(p["columns"])]
    out.append(f'<path d="M52 30H{width - 8:.0f}" stroke="#1a2230" stroke-width=".6"/>')
    for r, row in enumerate(p["rows"]):
        out += [f'<text x="{52 + i * step:.1f}" y="{40 + r * 12}">{escape(number(v))}</text>' for i, v in enumerate(row)]
    return out


def _svg_raster(p: Mapping[str, Any], width: float, height: float) -> List[str]:
    box = _svg_box(width, height)
    bx, by, bw, bh = box
    lo, hi = p["span"]
    out = _svg_axes(p, box, (lo, hi), (0, 1), yticks=False)
    each = bh / max(1, len(p["trains"]))
    for k, train in enumerate(p["trains"]):
        ink = PAPER[min((p.get("colors") or [0] * (k + 1))[k], 4)]
        marks = "".join(f"M{bx + (t - lo) / (hi - lo or 1) * bw:.2f} {by + k * each + each * 0.1:.2f}v{each * 0.8:.2f}" for t in train)
        if marks:
            out.append(f'<path d="{marks}" stroke="{ink}" stroke-width=".8"/>')
        if p.get("names") and len(p["trains"]) <= 24:
            out.append(f'<text x="{bx - 5}" y="{by + (k + 0.5) * each + 2.5:.1f}" text-anchor="end">{escape(str(p["names"][k]))[:12]}</text>')
    return out


__all__ = ["ACCENT", "SECOND", "draw_panel", "frame", "write_svg"]
