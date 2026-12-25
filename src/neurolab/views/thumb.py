"""A small picture of a run for lists: the first of its panels, or its spikes, or its voltage. The colours work on light and on dark."""

from __future__ import annotations

from typing import Any, List

import numpy as np

from .ink import MIDDLE

W, H = 240, 120
INKS, SOFT = MIDDLE, "#8b9099"


def _frame(parts: List[str]) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" preserveAspectRatio="none">{"".join(parts)}</svg>'


def _scale(values: np.ndarray, size: float, flip: bool = False, pad: float = 6.0) -> np.ndarray:
    fine = values[np.isfinite(values)]
    low, high = (float(fine.min()), float(fine.max())) if fine.size else (0.0, 1.0)
    span = high - low or 1.0
    part = (values - low) / span
    return pad + (size - 2 * pad) * ((1 - part) if flip else part)


def _path(x: np.ndarray, y: np.ndarray, ink: str, width: float = 1.6) -> str:
    """At most two points for every step to the right: the highest and the lowest there."""
    good = np.isfinite(x) & np.isfinite(y)
    if not good.any():
        return ""
    if not good.all() and np.count_nonzero(np.diff(good.astype(int))) < 200:  # a line with gaps is several lines
        edges = np.flatnonzero(np.diff(np.concatenate([[0], good.astype(int), [0]])))
        return "".join(_path(x[a:b], y[a:b], ink, width) for a, b in zip(edges[::2], edges[1::2]))
    x, y = x[good], y[good]
    if x.size > 4 * W and np.all(np.diff(x) >= 0):
        cuts = np.linspace(0, x.size, W + 1).astype(int)
        picked = np.unique(np.concatenate([[a + int(np.argmin(y[a:b])), a + int(np.argmax(y[a:b]))] for a, b in zip(cuts[:-1], cuts[1:]) if b > a]))
        x, y = x[picked], y[picked]
    if x.size < 2:
        return ""
    return f'<path d="M{" ".join(f"{a:.1f},{b:.1f}" for a, b in zip(x, y))}" fill="none" stroke="{ink}" stroke-width="{width}" stroke-linejoin="round"/>'


def _panel(panel: Any) -> str:
    rows = [(s, np.array([np.nan if v is None else v for v in s["x"]], float), np.array([np.nan if v is None else v for v in s["y"]], float)) for s in panel["series"][:6] if len(s.get("x") or []) > 1 and not isinstance((s.get("y") or [""])[0], (str, list))]
    if not rows:
        return ""
    with np.errstate(all="ignore"):
        rows = [(s, np.log10(x) if panel.get("log_x") else x, np.log10(y) if panel.get("log_y") else y) for s, x, y in rows]
    every_x, every_y = np.concatenate([r[1] for r in rows]), np.concatenate([r[2] for r in rows])
    at_x, at_y, out, begin = _scale(every_x, W), _scale(every_y, H, True), [], 0
    for k, (s, x, _) in enumerate(rows):
        a, b = at_x[begin:begin + x.size], at_y[begin:begin + x.size]
        begin += x.size
        color = s.get("color", k)
        ink = INKS[color % len(INKS)] if isinstance(color, int) else SOFT
        if s.get("style") in ("dots", "rings"):
            step = max(1, x.size // 260)
            out.append("".join(f'<circle cx="{p:.1f}" cy="{q:.1f}" r="2" fill="{ink}"/>' for p, q in zip(a[::step], b[::step]) if np.isfinite(p) and np.isfinite(q)))
        else:
            out.append(_path(a, b, ink))
    return "".join(out)


def _heat(panel: Any) -> str:
    grid = np.array([np.nan if v is None else v for v in panel["grid"]], dtype=float).reshape(panel["rows"], panel["cols"])
    step_y, step_x = max(1, grid.shape[0] // 20), max(1, grid.shape[1] // 40)
    grid = grid[::step_y, ::step_x]
    low, high = panel["limits"]
    part = np.clip((grid - low) / ((high - low) or 1.0), 0, 1)
    tall, wide, kinds, out = H / grid.shape[0], W / grid.shape[1], panel.get("classes"), []
    for i, row in enumerate(part):
        for j, v in enumerate(row):
            if not np.isfinite(v):
                continue
            ink, seen = INKS[0], 0.05 + 0.95 * v
            if kinds:
                ink, seen = kinds[int(grid[i, j]) % len(kinds)][1], 1.0
            elif panel.get("diverging"):
                ink, seen = (INKS[0] if v >= 0.5 else INKS[1]), abs(v - 0.5) * 2
            out.append(f'<rect x="{j * wide:.1f}" y="{H - (i + 1) * tall:.1f}" width="{wide + 0.3:.1f}" height="{tall + 0.3:.1f}" fill="{ink}" opacity="{seen:.2f}"/>')
    return "".join(out)


def _bars(panel: Any) -> str:
    rows = np.atleast_2d(np.array([[np.nan if v is None else v for v in r] for r in panel["values"]], dtype=float))[:4, :40]
    top, base = max(float(np.nanmax(rows)), 0.0), min(float(np.nanmin(rows)), 0.0)
    span, slot = (top - base) or 1.0, (W - 12) / rows.shape[1]
    wide, out = slot * 0.74 / rows.shape[0], []
    for k, row in enumerate(rows):
        for i, v in enumerate(row):
            if np.isfinite(v):
                a, b = sorted((H - 6 - (H - 12) * (v - base) / span, H - 6 - (H - 12) * (0 - base) / span))
                out.append(f'<rect x="{6 + slot * (i + 0.13) + k * wide:.1f}" y="{a:.1f}" width="{max(1.0, wide - 1):.1f}" height="{max(1.0, b - a):.1f}" rx="1.5" fill="{INKS[k]}"/>')
    return "".join(out)


def _raster(panel: Any) -> str:
    trains = panel["trains"][:: max(1, len(panel["trains"]) // 60)]
    a, b = panel["span"]
    colors = panel.get("colors") or [0] * len(panel["trains"])
    step, out = max(1, len(panel["trains"]) // 60), []
    slot = (H - 10) / max(1, len(trains))
    for k, train in enumerate(trains):
        x = 5 + (W - 10) * (np.array(train[:: max(1, len(train) // 80)], dtype=float) - a) / ((b - a) or 1.0)
        out.append(f'<path d="{"".join(f"M{v:.1f} {5 + slot * k:.1f}v{max(1.2, slot * 0.72):.1f}" for v in x)}" stroke="{INKS[colors[k * step] % len(INKS)]}" stroke-width="1.1"/>')
    return "".join(out)


def _pictures(panel: Any) -> str:
    from ..engine.analysis.panels import pictures_of
    from .figure import png

    count = min(int(panel["count"]), 21)
    size = H - 12 if count == 1 else (H - 18) / 2 if count < 9 else (H - 24) / 3
    across = max(1, int((W - 6) // (size + 6)))
    out = [f'<rect width="{W}" height="{H}" fill="#fff"/>']
    for k, v in enumerate(pictures_of(panel)[:count]):
        x, y = 6 + (k % across) * (size + 6), 6 + (k // across) * (size + 6)
        if y + size < H:
            out.append(f'<image x="{x:.1f}" y="{y:.1f}" width="{size:.1f}" height="{size:.1f}" style="image-rendering:pixelated" href="{png(v, bool(panel["signed"]))}"/>')
    return "".join(out)


DRAWN = {"pictures": _pictures, "xy": _panel, "heat": _heat, "bars": _bars, "raster": _raster}


def thumbnail(rec: Any) -> str:
    """The run as a small SVG picture. Never fails: an empty picture is better than none in a list."""
    from ..engine.analysis.panels import of_recording

    try:
        panels = of_recording(rec)
        if rec.units > 4 and not rec.meta.get("panels") and not rec.meta.get("sweep"):  # a network shows its spikes, not one of its voltages
            panels.sort(key=lambda p: p["type"] != "raster")
        for panel in panels:
            drawn = DRAWN[panel["type"]](panel) if panel["type"] in DRAWN else ""
            if drawn:
                return _frame([drawn])
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError):
        pass
    return _frame([f'<path d="M8 {H / 2}H{W - 8}" stroke="{SOFT}" stroke-width="1.5" opacity=".5"/>'])


__all__ = ["thumbnail"]
