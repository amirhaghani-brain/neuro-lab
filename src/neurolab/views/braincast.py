"""The real brain surface, turning in the terminal, lit by simulated activity.

Every vertex of the anatomical surface is projected onto a grid of half-block
pixels. Brightness shows shape: which way the surface faces, and how deep a fold
is. Colour shows the activity of the region that the point belongs to.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Optional, Tuple

import numpy as np
from rich.style import Style

from ..engine.brains.brain import anatomy, mesh_bytes

SHADES, HEATS = 14, 12
POINTS_PER_PIXEL = 24
_CORTEX = np.array([[34, 26, 25], [196, 172, 161]], dtype=float)    # in shadow, in light
_CONTEXT = np.array([[24, 18, 18], [118, 93, 87]], dtype=float)     # cerebellum and brainstem
_GLOW = np.array([[20, 120, 128], [60, 226, 210], [236, 255, 250]], dtype=float)


@lru_cache(maxsize=1)
def surface() -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Positions and normals (3 x points), region (or -1) and fold depth of every surface point."""
    about, raw = anatomy(), np.frombuffer(mesh_bytes(), dtype=np.uint8)
    low, high = np.array(about["low"]), np.array(about["high"])
    at = 0
    parts: List[Tuple[np.ndarray, ...]] = []

    def take(count: int, width: int) -> np.ndarray:
        nonlocal at
        block = raw[at:at + count * width].reshape(width, count).astype(np.uint32)
        at += count * width
        return sum(block[b] << (8 * b) for b in range(width))

    for m in about["meshes"]:
        n = m["verts"]
        grid = np.cumsum(take(n * 3, 2).reshape(3, n).astype(np.int64), axis=1) % 65536
        points = (low[:, None] + grid / 65535.0 * (high - low)[:, None]).T
        at += 2 * n  # directions, which are worked out again below
        tag = take(n, 1).astype(int)
        at += 2 * n  # the region next door, and how much it takes part
        depth = 1.0 - take(n, 1) / 255.0  # how little light gets there
        at += n
        step = take(m["tris"] * 3, 4).astype(np.int64)
        if m["kind"] == "deep":
            continue  # hidden inside
        # The file stores each corner as its distance from the newest vertex.
        newest = np.concatenate([[0], np.cumsum(step == 0)[:-1]])
        faces = (newest - step).reshape(-1, 3)
        a, b, c = (points[faces[:, k]] for k in range(3))
        flat = np.cross(b - a, c - a)
        normal = np.stack([sum(np.bincount(faces[:, k], flat[:, axis], n) for k in range(3)) for axis in range(3)], 1)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
        tag = np.where(tag == 255, -1, tag)
        # Triangle centres as well as corners, so a large picture has no gaps.
        middle = normal[faces].mean(axis=1)
        area = np.linalg.norm(flat, axis=1)
        around = sum(np.bincount(faces[:, k], area, n) for k in range(3)) / 3
        parts.append((points, normal, tag, depth, around))
        parts.append(((a + b + c) / 3, middle, tag[faces[:, 1]], depth[faces].mean(axis=1), area))
    points, normal, tag, depth, share = (np.concatenate(p) for p in zip(*parts))
    # Shuffle, with points that stand for a large patch first. The first part of the list then
    # covers the whole surface evenly, and a small picture can stop there.
    order = np.argsort(np.random.default_rng(0).exponential(size=len(points)) / np.maximum(share, 1e-9))
    points = (points - np.array([0.0, -16.0, 4.0]))[order].T
    return (np.ascontiguousarray(points, dtype=np.float32), np.ascontiguousarray(normal[order].T, dtype=np.float32),
            tag[order], depth[order].astype(np.float32))


def _along(rows: np.ndarray, way: np.ndarray) -> np.ndarray:
    """How far each point lies in one direction. Written out, because BLAS would wake every core for it."""
    x, y, z = (float(v) for v in way)
    return rows[0] * x + rows[1] * y + rows[2] * z


@lru_cache(maxsize=30_000)
def _style(top: int, bottom: int) -> Style:
    return Style(color=_color(top), bgcolor=_color(bottom) if bottom >= 0 else None)


@lru_cache(maxsize=1)
def _palette() -> np.ndarray:
    """Colours for (context or cortex, shade, heat)."""
    out = np.empty((2, SHADES, HEATS, 3))
    for kind, (dark, light) in enumerate((_CONTEXT, _CORTEX)):
        for s in range(SHADES):
            lit = s / (SHADES - 1)
            base = dark + (light - dark) * lit
            for h in range(HEATS):
                heat = h / (HEATS - 1) if kind else 0.0
                spot = min(heat, 1.0) * (len(_GLOW) - 1)
                k = min(int(spot), len(_GLOW) - 2)
                glow = _GLOW[k] + (_GLOW[k + 1] - _GLOW[k]) * (spot - k)
                out[kind, s, h] = base * (1 - 0.86 * heat) + glow * (0.32 + 0.68 * lit) * 0.86 * heat
    return np.clip(np.round(out), 0, 255).astype(int)


@lru_cache(maxsize=4096)
def _color(code: int) -> str:
    kind, rest = divmod(code, SHADES * HEATS)
    r, g, b = _palette()[kind, rest // HEATS, rest % HEATS]
    return f"#{r:02x}{g:02x}{b:02x}"


def cast(width: int, height: int, turn: float, tilt: float = 0.16, activity: Optional[np.ndarray] = None) -> np.ndarray:
    """Colour codes for a grid of ``2 * height`` by ``width`` pixels, -1 where empty.

    ``turn`` is the angle around the vertical axis. ``activity`` holds one value
    between 0 and 1 for each region.
    """
    rows = height * 2
    # A small picture does not need every point.
    use = max(20_000, POINTS_PER_PIXEL * rows * width)
    points, normal, tag, depth = (part[..., :use] for part in surface())
    cy, sy, cp, sp = np.cos(turn), np.sin(turn), np.cos(tilt), np.sin(tilt)
    right = np.array([cy, sy, 0.0])
    towards = np.array([sy * cp, -cy * cp, sp])  # from the brain to the viewer
    up = np.cross(towards, right)
    seen = np.flatnonzero(_along(normal, towards) > -0.05)
    p = points[:, seen]
    near = _along(p, towards)
    size = min(width / 178.0, rows / 150.0) * (1.0 + near / 900.0)  # a little perspective
    x = (_along(p, right) * size + width / 2.0).astype(int)
    y = (rows / 2.0 - _along(p, up) * size).astype(int)
    keep = (x >= 0) & (x < width) & (y >= 0) & (y < rows)
    x, y, near, who = x[keep], y[keep], near[keep], seen[keep]
    cell = y * width + x
    front = np.full(rows * width, -1e9)
    np.maximum.at(front, cell, near)
    # Hide points that lie well behind their neighbours: they belong to the far side.
    top = near > np.maximum(front[cell] - 6.0, _widest(front.reshape(rows, width)).ravel()[cell] - 16.0)
    cell, who = cell[top], who[top]
    light = np.array([-0.35, 0.55, 0.76])
    lit = _along(normal[:, who], light[0] * right + light[1] * up + light[2] * towards)
    region = tag[who]
    count = np.bincount(cell, minlength=rows * width).astype(float)
    sums = [np.bincount(cell, values, rows * width) for values in (
        (0.18 + 0.82 * np.clip(lit, 0, 1)) * (1.0 - 0.62 * depth[who]),
        region >= 0,
        np.where(region >= 0, activity[region], 0.0) if activity is not None else np.zeros(cell.size))]
    # An empty pixel among filled ones, or one that shows the bottom of the brain through a gap,
    # takes the average of its neighbours.
    grid = [count, *sums]
    filled = (count > 0).astype(float)
    level = np.where(count > 0, front, 0.0)
    around = [_total(v.reshape(rows, width)).ravel() for v in (filled, *grid)]
    usual = _total(level.reshape(rows, width)).ravel() / np.maximum(around[0], 1.0)
    hole = (around[0] >= 4) & ((count == 0) | (front < usual - 5.0))
    count, shade, cortex, heat = (np.where(hole, extra, own) for extra, own in zip(around[1:], grid))
    share = np.maximum(count, 1.0)
    if size.max() < 0.36:
        # So small that one pixel covers a whole fold: soften it, or the surface looks like noise.
        near_by = _total((shade / share).reshape(rows, width)).ravel() / np.maximum(_total((count > 0).reshape(rows, width).astype(float)).ravel(), 1.0)
        shade = (0.4 * shade / share + 0.6 * near_by) * share
    code = ((cortex / share > 0.5) * SHADES * HEATS
            + np.clip(np.round(shade / share * 1.12 * (SHADES - 1)), 0, SHADES - 1).astype(int) * HEATS
            + np.clip(np.round(heat / share * (HEATS - 1)), 0, HEATS - 1).astype(int))
    return np.where(count > 0, code, -1).reshape(rows, width)


def _shifts(x: np.ndarray, blank: float) -> List[np.ndarray]:
    """The grid and its eight neighbours, moved into place."""
    wide = np.pad(x, 1, constant_values=blank)
    h, w = x.shape
    return [wide[i:i + h, j:j + w] for i in range(3) for j in range(3)]


def _widest(x: np.ndarray) -> np.ndarray:
    return np.maximum.reduce(_shifts(x, -1e9))


def _total(x: np.ndarray) -> np.ndarray:
    return np.add.reduce(_shifts(x, 0.0))


def row_segments(grid: np.ndarray, row: int) -> List[Tuple[str, Style]]:
    """One line of text: two pixels to a character."""
    out: List[Tuple[str, Style]] = []
    for top, bottom in zip(grid[2 * row].tolist(), grid[2 * row + 1].tolist()):
        if top < 0 and bottom < 0:
            piece = (" ", Style.null())
        elif top < 0:
            piece = ("▄", _style(bottom, -1))
        else:
            piece = ("▀", _style(top, bottom))
        if out and out[-1][1] is piece[1] and out[-1][0][0] == piece[0]:
            out[-1] = (out[-1][0] + piece[0], piece[1])
        else:
            out.append(piece)
    return out


def glow(activity: np.ndarray) -> np.ndarray:
    """Turn simulated activity (regions x time) into light between 0 and 1.

    Each region is shown against its own average, on one scale for all, so
    regions with large waves shine and quiet ones stay dark.
    """
    waves = activity - activity.mean(axis=1, keepdims=True)
    top = np.percentile(waves, 97) or 1.0
    return np.clip(waves / top, 0.0, 1.0) ** 1.4
