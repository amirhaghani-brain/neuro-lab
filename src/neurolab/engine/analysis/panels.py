"""Figures as data: what an analysis shows, without saying how it is drawn.

One description is drawn three ways: as text in the terminal, as an interactive
chart in the report, and as a vector file for a paper (``lab export last figure.svg``).
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..recording import Recording, Trace, plain

Panel = Dict[str, Any]
MOST_POINTS = 4000
# A firing pattern keeps its colour in every map. Quiet ones are grey.
CLASS_COLORS = {"silent": "#9aa0a8", "single spike": "#c9ccd1", "transient": "#6d7178", "initial burst": "#f0a3b2", "tonic": "#17a398",
                "adapting": "#5b54e8", "accelerating": "#84a83a", "irregular": "#d08a1d", "bursting": "#d13d62"}
SPARE_COLORS = ("#17a398", "#5b54e8", "#d13d62", "#d08a1d", "#84a83a", "#6d7178")


def _digits(values: Any, digits: int = 6) -> List[Any]:
    """Numbers short enough to store as text. Gaps stay gaps."""
    return [None if v is None or not np.isfinite(v) else float(f"{float(v):.{digits}g}") for v in np.ravel(values).tolist()]


def thin(x: np.ndarray, y: np.ndarray, most: int = MOST_POINTS) -> Tuple[np.ndarray, np.ndarray]:
    """Fewer points, keeping the lowest and highest of every stretch, so no spike is lost."""
    if y.size <= most:
        return x, y
    block = int(np.ceil(y.size / (most / 2)))
    usable = y[: y.size // block * block].reshape(-1, block)
    ends = np.sort(np.stack([np.nanargmin(np.where(np.isfinite(usable), usable, np.inf), axis=1),
                             np.nanargmax(np.where(np.isfinite(usable), usable, -np.inf), axis=1)], axis=1), axis=1)
    at = (np.arange(len(usable))[:, None] * block + ends).ravel()
    return x[at], y[at]


def line(name: str, x: Any, y: Any, *, style: str = "line", color: Any = None, low: Any = None, high: Any = None,
         labels: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """One series. ``style``: line, dash, dots, rings, both, steps or area. ``low`` and ``high`` add a band around it."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    out: Dict[str, Any] = {"name": name, "style": style}
    if low is None and labels is None:
        x, y = thin(x, y)
    out["x"], out["y"] = _digits(x), _digits(y)
    if low is not None:
        out["low"], out["high"] = _digits(low), _digits(high)
    if color is not None:
        out["color"] = color
    if labels is not None:
        out["labels"] = list(labels)
    return out


def xy(title: str, series: Sequence[Mapping[str, Any]], x: str = "", y: str = "", *, note: str = "", log_x: bool = False,
       log_y: bool = False, marks: Iterable[Mapping[str, Any]] = (), x_range: Optional[Sequence[float]] = None,
       y_range: Optional[Sequence[float]] = None, square: bool = False, field: Optional[Mapping[str, Any]] = None) -> Panel:
    """Lines and dots on two axes. A mark is ``{"x": 3, "label": "threshold"}`` or the same with ``y``.

    ``field`` adds small arrows: places ``x``, ``y`` and lengths ``dx``, ``dy`` between -1 and 1.
    """
    out: Panel = {"type": "xy", "title": title, "note": note, "x": x, "y": y, "series": [dict(s) for s in series], "marks": plain(list(marks))}
    for key, value in (("log_x", log_x), ("log_y", log_y), ("square", square)):
        if value:
            out[key] = True
    if field:
        out["field"] = {k: _digits(field[k], 4) for k in ("x", "y", "dx", "dy")}
    for key, pair in (("x_range", x_range), ("y_range", y_range)):
        if pair is not None:
            out[key] = _digits(pair)
    return out


def bars(title: str, labels: Sequence[str], values: Any, y: str = "", *, note: str = "", x: str = "", errors: Any = None,
         line_at: Optional[float] = None, line_label: str = "", names: Sequence[str] = ()) -> Panel:
    """Bars side by side. ``values`` may hold several rows, one for each of ``names``."""
    rows = np.atleast_2d(np.asarray(values, dtype=float))
    out: Panel = {"type": "bars", "title": title, "note": note, "x": x, "y": y, "labels": [str(v) for v in labels],
                  "values": [_digits(r) for r in rows], "names": list(names)}
    if errors is not None:
        out["errors"] = [_digits(r) for r in np.atleast_2d(np.asarray(errors, dtype=float))]
    if line_at is not None:
        out["line_at"], out["line_label"] = float(line_at), line_label
    return out


def heat(title: str, grid: Any, x: str = "", y: str = "", z: str = "", *, xs: Any = None, ys: Any = None, note: str = "",
         diverging: bool = False, x_names: Optional[Sequence[str]] = None, y_names: Optional[Sequence[str]] = None,
         limits: Optional[Sequence[float]] = None, classes: Sequence[str] = ()) -> Panel:
    """A grid of colours. Row 0 is at the bottom. With ``classes``, a value is the number of a kind instead of a size."""
    grid = np.asarray(grid, dtype=float)
    good = grid[np.isfinite(grid)]
    if limits is None:
        limits = (float(good.min()), float(good.max())) if good.size else (0.0, 1.0)
        if diverging:
            top = max(abs(limits[0]), abs(limits[1])) or 1.0
            limits = (-top, top)
    out: Panel = {"type": "heat", "title": title, "note": note, "x": x, "y": y, "z": z, "rows": int(grid.shape[0]), "cols": int(grid.shape[1]),
                  "grid": _digits(grid, 4), "limits": _digits(limits), "diverging": bool(diverging)}
    out["xs"] = _digits(np.arange(grid.shape[1]) if xs is None else xs)
    out["ys"] = _digits(np.arange(grid.shape[0]) if ys is None else ys)
    if x_names:
        out["x_names"] = list(x_names)
    if y_names:
        out["y_names"] = list(y_names)
    if classes:
        out["classes"] = [[name, CLASS_COLORS.get(name, SPARE_COLORS[k % len(SPARE_COLORS)])] for k, name in enumerate(classes)]
    return out


def table(title: str, columns: Sequence[str], rows: Iterable[Sequence[Any]], *, note: str = "") -> Panel:
    return {"type": "table", "title": title, "note": note, "columns": list(columns), "rows": plain([list(r) for r in rows])}


def pictures(title: str, images: Any, labels: Sequence[str] = (), *, note: str = "", signed: bool = False, limit: Optional[float] = None) -> Panel:
    """Small grey pictures side by side. ``signed`` ones have two colours, for numbers above and below zero."""
    import base64

    grid = np.nan_to_num(np.asarray(images, dtype=float))
    grid = grid[None] if grid.ndim == 2 else grid
    top = float(limit or np.abs(grid).max() or 1.0)
    code = np.clip(np.round(grid / top * 127 + 128) if signed else np.round(grid / top * 255), 0, 255).astype(np.uint8)
    return {"type": "pictures", "title": title, "note": note, "rows": grid.shape[1], "cols": grid.shape[2], "count": len(grid), "signed": signed, "top": float(f"{top:.4g}"),
            "data": base64.b64encode(code.tobytes()).decode(), "labels": [str(v) for v in labels]}


def pictures_of(panel: Mapping[str, Any]) -> np.ndarray:
    """The pictures of a panel as numbers: 0 to 1, or -1 to 1 for signed ones."""
    import base64

    raw = np.frombuffer(base64.b64decode(panel["data"]), np.uint8).reshape(panel["count"], panel["rows"], panel["cols"]).astype(float)
    return (raw - 128) / 127 if panel["signed"] else raw / 255


def raster(title: str, trains: Sequence[Any], *, names: Sequence[str] = (), note: str = "", colors: Optional[Sequence[int]] = None,
           x: str = "Time (ms)", span: Optional[Sequence[float]] = None) -> Panel:
    """Rows of spikes, such as one row for each trial."""
    out: Panel = {"type": "raster", "title": title, "note": note, "x": x, "trains": [_digits(t, 7) for t in trains], "names": list(names)}
    if colors is not None:
        out["colors"] = [int(c) for c in colors]
    flat = [v for t in out["trains"] for v in t]
    out["span"] = _digits(span if span is not None else (min(flat, default=0.0), max(flat, default=1.0)))
    return out


def analysis(name: str, sentences: Sequence[str], panels: Sequence[Panel], *, key: Sequence[Sequence[Any]] = (), notes: Sequence[str] = (),
             command: str = "", reference: str = "", tool: str = "", duration: float = 0.0, seed: Optional[int] = None,
             data: Optional[Mapping[str, Any]] = None, traces: Sequence[Trace] = ()) -> Recording:
    """An answer that can be saved, listed, shown and exported like any other run."""
    meta = {"kind": "analysis", "tool": tool, "summary": [s for s in sentences if s], "panels": list(panels),
            "key": [[k[0], plain(k[1]), k[2] if len(k) > 2 else ""] for k in key], "notes": [n for n in notes if n], "command": command,
            "reference": reference, "data": plain(dict(data or {}))}
    if seed is not None:
        meta["seed"] = seed
    return Recording(name, max(float(duration), 1.0), np.empty(0), np.empty(0, dtype=int), 0, list(traces), meta=meta)


# -- a recording as panels, for figures -----------------------------------------------------------


def group_rates(rec: Recording, width: Optional[float] = None) -> List[Dict[str, Any]]:
    """The firing rate of every group over time."""
    width = width or max(2.0, rec.duration / 150)
    count = max(1, int(round(rec.duration / width)))
    out = []
    for name, lo, hi in rec.groups or [("all", 0, rec.units)]:
        mine = rec.spike_times[(rec.spike_ids >= lo) & (rec.spike_ids < hi)]
        counts, edges = np.histogram(mine, bins=count, range=(0, rec.duration))
        out.append(line(str(name), (edges[:-1] + edges[1:]) / 2, counts / max(1, hi - lo) / (edges[1] - edges[0]) * 1000.0))
    return out


def of_recording(rec: Recording) -> List[Panel]:
    """The same pictures that the report shows, as panels."""
    if rec.meta.get("panels"):
        return list(rec.meta["panels"])
    out: List[Panel] = []
    for t in rec.traces:
        if t.name == "injected" or (t.name == "current" and np.ptp(t.data) == 0):
            continue
        if t.data.shape[0] > 12:
            step = max(1, t.data.shape[1] // 600)
            grid = t.data[:, ::step]
            out.append(heat(t.name.capitalize(), grid, "Time (ms)", "", t.unit, xs=t.start + np.arange(grid.shape[1]) * t.dt * step,
                            y_names=t.labels or None))
            continue
        names = t.labels or [t.name] * t.data.shape[0]
        for k in range(0, t.data.shape[0], 4):  # at most four lines share a plot, so each keeps a colour of its own
            out.append(xy({"voltage": "Membrane voltage", "current": "Injected current"}.get(t.name, t.name.capitalize()),
                          [line(names[i], t.times, t.data[i]) for i in range(k, min(k + 4, t.data.shape[0]))], "Time (ms)", t.unit))
    if rec.spike_times.size and (rec.units > 1 or not any(t.name == "voltage" for t in rec.traces)):
        rows = np.arange(rec.units) if rec.units <= 300 else np.unique(np.linspace(0, rec.units - 1, 300).astype(int))
        trains = rec.trains()
        colors = np.zeros(rec.units, dtype=int)
        for k, (_, lo, hi) in enumerate(rec.groups):
            colors[int(lo):int(hi)] = k
        out.append(raster("Spikes", [trains[i] for i in rows], names=[rec.label(i) for i in rows] if rec.units <= 24 else (),
                          colors=colors[rows], span=(0, rec.duration),
                          note=f"{rows.size} of {rec.units} neurons" if rows.size < rec.units else ""))
    if rec.units > 24 and rec.spike_times.size:
        out.append(xy("Firing rate", group_rates(rec), "Time (ms)", "Spikes per second"))
    out += rec.meta.get("extra_panels") or []
    sweep = rec.meta.get("sweep")
    if sweep and len(sweep["values"]) == rec.units:
        rates = [t.size / rec.duration * 1000.0 for t in rec.trains()]
        out.insert(0, xy(f"Firing rate against {sweep['name']}", [line("rate", sweep["values"], rates, style="both")],
                         f"{sweep['name']} ({sweep['unit']})" if sweep.get("unit") else sweep["name"], "Spikes per second"))
    return out


def as_columns(panels: Sequence[Panel]) -> Tuple[List[str], List[List[Any]]]:
    """Every number behind the panels, as one long table that any program can read."""
    rows: List[List[Any]] = []
    for p in panels:
        if p["type"] == "xy":
            for s in p["series"]:
                rows += [[p["title"], s["name"], a, b] for a, b in zip(s["x"], s["y"])]
        elif p["type"] == "bars":
            for name, values in zip(p["names"] or [""], p["values"]):
                rows += [[p["title"], name, a, b] for a, b in zip(p["labels"], values)]
        elif p["type"] == "heat":
            for r in range(p["rows"]):
                for c in range(p["cols"]):
                    rows.append([p["title"], p.get("y_names", p["ys"])[r], p.get("x_names", p["xs"])[c], p["grid"][r * p["cols"] + c]])
        elif p["type"] == "raster":
            for k, train in enumerate(p["trains"]):
                rows += [[p["title"], p["names"][k] if p["names"] else k + 1, t, 1] for t in train]
        elif p["type"] == "table":
            for r in p["rows"]:
                rows += [[p["title"], r[0], c, v] for c, v in zip(p["columns"][1:], r[1:])]
    return ["figure", "series", "x", "value"], rows
