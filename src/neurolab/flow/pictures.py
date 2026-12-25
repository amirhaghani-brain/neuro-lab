"""Pictures to learn from: handwritten numbers, a pad to draw on, and folders of picture files."""

from __future__ import annotations

import base64
import gzip
import json
import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

import numpy as np

from ..engine.analysis import panels as P
from .blocks import Arrived, Outcome, World, _place, block, choice, number, show_examples
from .values import Examples, FlowError, stamp

SIDES = (("8", "8 × 8"), ("16", "16 × 16"), ("32", "32 × 32"))
MOST_PICTURES = 20_000
MOST_POINTS = 60_000_000


@lru_cache(maxsize=1)
def digits() -> Tuple[np.ndarray, np.ndarray, int]:
    """5,620 numbers written by 43 people, 32 by 32 points each. The first ones, by 30 people, are there to learn from."""
    raw = gzip.decompress((Path(__file__).parent.parent / "data" / "digits.gz").read_bytes())
    total, known = struct.unpack("<II", raw[:8])
    y = np.frombuffer(raw[8:8 + total], np.uint8)
    x = np.unpackbits(np.frombuffer(raw[8 + total:], np.uint8)).reshape(total, 32, 32)
    return x, y, known


def smaller(x: np.ndarray, side: int) -> np.ndarray:
    """Pictures with fewer points: each is the average of a small square."""
    q = x.shape[-1] // side
    return x.reshape(len(x), side, q, side, q).mean(axis=(2, 4), dtype=np.float32)


def digits_to_learn(side: int = 8) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Handwritten numbers: pictures to learn from and what they show, then pictures for the exam and what they show.

    Every picture is one row of ``side * side`` numbers from 0 (paper) to 1 (ink). The exam was written by other people.
    """
    if side not in (8, 16, 32):
        raise ValueError("The side of a picture is 8, 16 or 32 points.")
    x, y, known = digits()
    rows = smaller(x, side).reshape(len(x), -1).astype(float)
    return rows[:known], y[:known].astype(int), rows[known:], y[known:].astype(int)


@lru_cache(maxsize=1)
def small_digits() -> bytes:
    """All pictures with 8 by 8 points for the window: ink from 0 to 16 as bytes, written in base64."""
    x, y, known = digits()
    ink = np.rint(smaller(x, 8) * 16).astype(np.uint8)
    return json.dumps({"side": 8, "known": known, "y": "".join(map(str, y.tolist())), "ink": base64.b64encode(ink.tobytes()).decode()}).encode()


@block("digits", "Handwritten numbers", "Data", "5,620 pictures to learn from",
       choice("side", "Detail", "16", SIDES), number("count", "Learn from", 3823, 20, 3823, step=1, least=20, most=3823, log=True),
       gives=[("pictures", "pictures", ("examples",))],
       more="Written by 43 people on paper forms. A network learns from 30 of them. The 1,797 pictures by the other 13 people are set aside as the exam, so it is always asked about handwriting it has never seen. "
            "E. Alpaydin and C. Kaynak, 1998, UCI Machine Learning Repository, CC BY 4.0.")
def numbers(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    x, y, known = digits()
    keep = np.arange(len(x))
    if s["count"] < known:                                       # fewer to learn from, and still the whole exam
        keep = np.concatenate([np.sort(np.random.default_rng(world.seed).choice(known, int(s["count"]), replace=False)), np.arange(known, len(x))])
    side = int(s["side"])
    out = Examples(smaller(x[keep], side), y[keep].astype(int), [str(i) for i in range(10)], keep >= known, (side, side), title="number", mark=stamp("digits", side, int(s["count"]), world.seed if s["count"] < known else 0))
    learn = int((~out.aside).sum())                                                  # type: ignore[operator]
    return Outcome({"pictures": out}, f"{learn:,} to learn from, {len(keep) - learn:,} for the exam", [show_examples(out, "Some of them", 60)])


# -- a pad to draw on ---------------------------------------------------------------------------------------------------------

def strokes_of(text: str) -> List[np.ndarray]:
    """Lines drawn on the pad: ``[[x, y, x, y, …], …]`` with x and y from 0 to 1."""
    if not text.strip():
        return []
    try:
        got = [np.asarray(s, dtype=float).reshape(-1, 2) for s in json.loads(text)]
    except (ValueError, TypeError):
        raise FlowError("This drawing cannot be read.") from None
    got = [np.clip(s, 0, 1) for s in got if len(s) and np.isfinite(s).all()]
    if sum(len(s) for s in got) > 20_000:
        raise FlowError("This drawing has too many lines.")
    return got


def drawn(strokes: List[np.ndarray], pen: float = 0.13) -> np.ndarray:
    """A drawing as a picture of 32 by 32 points, brought to the size of the forms: 32 points high and 20 wide.

    The pictures of the data set were made the same way, by a program of the US standards institute (NIST) that fits
    every number into the same box. That is why a plain 1 becomes a thick bar there, and here.
    """
    points = np.concatenate(strokes)
    low, high = points.min(axis=0), points.max(axis=0)
    size = max(float((high - low).max()), 0.02)
    fine = 160
    half = pen * fine / 2
    k = (fine - 2 * half - 2) / size
    grid = np.zeros((fine, fine), dtype=bool)
    yy, xx = np.mgrid[0:fine, 0:fine].astype(np.float32)
    middle = (low + high) / 2
    for s in strokes:
        at = (s - middle) * k + fine / 2
        for a, b in zip(at, at[1:] if len(at) > 1 else at):
            d = b - a
            t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / max(float(d @ d), 1e-9), 0, 1)
            grid |= (xx - a[0] - t * d[0]) ** 2 + (yy - a[1] - t * d[1]) ** 2 <= half * half
    rows, cols = np.flatnonzero(grid.any(axis=1)), np.flatnonzero(grid.any(axis=0))
    box = grid[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1].astype(np.float32)
    out = np.zeros((32, 32), dtype=np.float32)
    out[:, 6:26] = resized(box, 32, 20) >= 0.5
    return out


def resized(x: np.ndarray, rows: int, cols: int) -> np.ndarray:
    """A picture with another number of points, by averaging over the area that each new point covers."""
    def along(n: int, m: int) -> np.ndarray:
        edges = np.linspace(0, n, m + 1)
        cover = np.minimum(edges[1:, None], np.arange(1, n + 1)) - np.maximum(edges[:-1, None], np.arange(n))
        cover = np.maximum(cover, 0)
        return cover / cover.sum(axis=1, keepdims=True)

    return (along(x.shape[0], rows) @ x @ along(x.shape[1], cols).T).astype(np.float32)


@block("pad", "Your drawing", "Data", "Draw something and ask about it",
       {"type": "drawing", "key": "strokes", "label": "Draw here", "value": ""},
       takes=[("in", "pictures", ("examples",), False, True)], gives=[("pictures", "pictures", ("examples",))],
       more="Pictures pass through it, and your drawing goes with them as a question. It is fitted into the same box as the handwritten numbers before the networks see it.")
def pad(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = got["in"][0].value
    if not isinstance(x, Examples) or not x.shape:
        raise FlowError("A drawing goes with pictures, and these examples are not pictures.")
    lines = strokes_of(s["strokes"])
    if not lines:
        return Outcome({"pictures": x}, "Draw a number", [])
    mine = drawn(lines)
    rows, cols = x.shape
    seen = smaller(mine[None], rows)[0] if rows == cols and 32 % rows == 0 else resized(mine, rows, cols)
    out = Examples(x.x, x.y, x.names, x.aside, x.shape, x.columns, x.title, seen.reshape(1, -1), x.mark)
    return Outcome({"pictures": out}, "This is what the networks see", [P.pictures("What the networks see", seen[None])])


# -- picture files ----------------------------------------------------------------------------------------------------------------

def png(data: bytes) -> np.ndarray:
    """A PNG file as grey values from 0 to 1. Transparent points are white, like paper."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    at, parts, palette, clear = 8, [], None, b""
    width = height = depth = kind = way = 0
    while at + 8 <= len(data):
        size, name = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        if name == b"IHDR":
            width, height, depth, kind, _, _, way = struct.unpack(">IIBBBBB", body)
        elif name == b"PLTE":
            palette = np.frombuffer(body, np.uint8).reshape(-1, 3)
        elif name == b"tRNS":
            clear = body
        elif name == b"IDAT":
            parts.append(body)
        elif name == b"IEND":
            break
        at += 12 + size
    if way:
        raise ValueError("it is interlaced")
    if not 0 < width * height <= 40_000_000:
        raise ValueError("it is too large")
    many = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(kind, 0)
    if not many or depth not in (1, 2, 4, 8, 16):
        raise ValueError("it is of a kind I do not know")
    step, row = max(1, many * depth // 8), (width * many * depth + 7) // 8
    raw = zlib.decompressobj().decompress(b"".join(parts), (row + 1) * height)
    if len(raw) < (row + 1) * height:
        raise ValueError("it is cut off")
    lines, before = np.empty((height, row), np.uint8), np.zeros(row, np.uint8)
    for y in range(height):
        how, now = raw[y * (row + 1)], np.frombuffer(raw, np.uint8, row, y * (row + 1) + 1).copy()
        if how == 1:
            for c in range(step):
                now[c::step] = np.cumsum(now[c::step], dtype=np.uint64) & 255
        elif how == 2:
            now += before
        elif how in (3, 4):
            line, up = now.tolist(), before.tolist()
            for i in range(row):
                a, b = line[i - step] if i >= step else 0, up[i]
                if how == 3:
                    line[i] = (line[i] + (a + b) // 2) & 255
                else:
                    c = up[i - step] if i >= step else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
            now = np.array(line, np.uint8)
        lines[y] = before = now
    if depth == 16:
        x = lines[:, ::2].astype(float) / 255
    elif depth == 8:
        x = lines.astype(float) / 255
    else:
        bits = np.unpackbits(lines, axis=1)[:, : width * depth].reshape(height, width, depth)
        x = bits.dot(1 << np.arange(depth)[::-1]).astype(float) / (1 if kind == 3 else (1 << depth) - 1)
    if kind == 3:
        if palette is None:
            raise ValueError("it has no colours")
        index = np.minimum(np.rint(x * (255 if depth == 8 else 1)).astype(int), len(palette) - 1)
        alpha = np.ones(len(palette))
        alpha[: len(clear)] = np.frombuffer(clear, np.uint8)[: len(palette)] / 255
        grey = palette @ np.array([0.299, 0.587, 0.114]) / 255
        return (grey * alpha + 1 - alpha)[index]
    x = x.reshape(height, width, many)
    grey = x[..., 0] if many < 3 else x[..., :3] @ np.array([0.299, 0.587, 0.114])
    return grey * x[..., -1] + 1 - x[..., -1] if many in (2, 4) else grey


def _netpbm(data: bytes) -> np.ndarray:
    words, at = [], 0
    while len(words) < 4 and at < len(data):
        if data[at:at + 1] == b"#":
            at = data.index(b"\n", at)
        elif not data[at:at + 1].isspace():
            end = at
            while end < len(data) and not data[end:end + 1].isspace():
                end += 1
            words.append(data[at:end])
            at = end
        at += 1
    kind, width, height, top = words[0], int(words[1]), int(words[2]), int(words[3])
    many = {b"P5": 1, b"P6": 3}.get(kind, 0)
    if not many or top > 255:
        raise ValueError("it is of a kind I do not know")
    x = np.frombuffer(data, np.uint8, width * height * many, at).reshape(height, width, many) / top
    return x[..., 0] if many == 1 else x @ np.array([0.299, 0.587, 0.114])


def grey_picture(path: Path) -> np.ndarray:
    """Any picture file as grey values. PNG and PGM are read here, the others by Pillow, if it is installed."""
    data = path.read_bytes()
    if data[:4] == b"\x89PNG":
        return png(data)
    if data[:2] in (b"P5", b"P6"):
        return _netpbm(data)
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("only PNG and PGM are read without the package Pillow") from None
    with Image.open(path) as image:
        return np.asarray(image.convert("L"), dtype=float) / 255


def _idx(path: Path) -> np.ndarray:
    """The file format of MNIST and its relatives."""
    raw = path.read_bytes()
    raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    if raw[:3] != b"\0\0\x08":
        raise ValueError("it is not a file of whole numbers")
    n = raw[3]
    shape = struct.unpack(f">{n}I", raw[4:4 + 4 * n])
    return np.frombuffer(raw, np.uint8, int(np.prod(shape)), 4 + 4 * n).reshape(shape)


SUFFIXES = (".png", ".pgm", ".ppm", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")


def _folder_mark(s: Mapping[str, Any], world: World) -> Any:
    try:
        base = _place(s["folder"], world)
        return [[p.name, p.stat().st_mtime_ns, sum(1 for _ in p.iterdir()) if p.is_dir() else p.stat().st_size] for p in sorted(base.iterdir())]
    except (OSError, ValueError):
        return None


@block("pictures", "Your pictures", "Data", "A folder with one folder inside for each kind",
       {"type": "text", "key": "folder", "label": "Folder", "value": "", "hint": "folder"}, choice("side", "Detail", "16", SIDES),
       choice("ink", "What counts", "dark", (("dark", "Dark on light"), ("light", "Light on dark"))), number("part", "Set aside for the exam", 25, 10, 50, "%", least=5, most=80),
       gives=[("pictures", "pictures", ("examples",))], sources=_folder_mark,
       more="Put the pictures of each kind into a folder named after it, such as cats and dogs. They become grey and square. The files of MNIST (…-idx3-ubyte) are read too, and what they call the test set becomes the exam.")
def folder(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    if not s["folder"].strip():
        raise FlowError("Say which folder holds the pictures, one folder inside for each kind.")
    base, side = _place(s["folder"].strip(), world), int(s["side"])
    if not base.is_dir():
        raise FlowError(f"There is no folder at {s['folder']}.")
    sets = sorted([p for p in base.iterdir() if "idx3" in p.name])
    if sets:
        return _mnist(base, sets, side, s)
    kinds = [p for p in sorted(base.iterdir()) if p.is_dir() and not p.name.startswith(".")]
    files = [(k, f) for k, p in enumerate(kinds) for f in sorted(p.rglob("*")) if f.suffix.lower() in SUFFIXES]
    kinds_used = sorted({k for k, _ in files})
    if len(kinds_used) < 2:
        raise FlowError(f"Learning to tell apart needs at least two folders with pictures inside {base.name}, one for each kind.")
    if len(files) > MOST_PICTURES:
        raise FlowError(f"That is {len(files):,} pictures. Take at most {MOST_PICTURES:,}.")
    x, y, bad = [], [], []
    for n, (k, f) in enumerate(files):
        if n % 20 == 0:
            world.tell(n / len(files), f.name)
        try:
            g = grey_picture(f)
        except (ValueError, OSError, struct.error, zlib.error, IndexError) as error:
            bad.append(f"{f.name}: {error}")
            continue
        a = max(g.shape)
        square = np.full((a, a), 1.0 if s["ink"] == "dark" else 0.0)
        top, left = (a - g.shape[0]) // 2, (a - g.shape[1]) // 2
        square[top:top + g.shape[0], left:left + g.shape[1]] = g
        small = resized(square, side, side)
        x.append(1 - small if s["ink"] == "dark" else small)
        y.append(kinds_used.index(k))
    if not x:
        raise FlowError(f"None of these pictures can be read. {bad[0]}")
    names = [kinds[k].name for k in kinds_used]
    out = Examples(np.array(x), np.array(y), names, set_aside(np.array(y), s["part"] / 100, world.seed), (side, side), title="kind")
    notes = [f"{len(bad)} files could not be read. The first: {bad[0]}."] if bad else []
    return Outcome({"pictures": out}, f"{len(x):,} pictures of {len(names)} kinds", [show_examples(out, "Some of them", 60)], notes)


def _mnist(base: Path, sets: List[Path], side: int, s: Mapping[str, Any]) -> Outcome:
    xs, ys, aside = [], [], []
    for p in sets:
        other = [q for q in base.iterdir() if q.name.split("-")[0] == p.name.split("-")[0] and "idx1" in q.name]
        if not other:
            raise FlowError(f"The answers that belong to {p.name} are missing.")
        try:
            a, b = _idx(p), _idx(other[0])
        except (ValueError, struct.error, OSError) as error:
            raise FlowError(f"{p.name}: {error}") from None
        a, b = a[:MOST_PICTURES], b[:MOST_PICTURES]
        if a.shape[1] != side:
            a = np.stack([resized(q.astype(np.float32), side, side) for q in a])
        xs.append(a.astype(np.float32) / 255)
        ys.append(b.astype(int))
        aside.append(np.full(len(a), p.name.startswith(("t10k", "test"))))
    y = np.concatenate(ys)
    away = np.concatenate(aside)
    if not away.any() or away.all():
        away = set_aside(y, s["part"] / 100, 1)
    out = Examples(np.concatenate(xs), y, [str(i) for i in range(int(y.max()) + 1)], away, (side, side), title="kind")
    return Outcome({"pictures": out}, out.said(), [show_examples(out, "Some of them", 60)])


def set_aside(y: np.ndarray, part: float, seed: int) -> np.ndarray:
    """Which examples are for the exam: the same share of every kind, chosen by chance."""
    rng, out = np.random.default_rng(seed), np.zeros(len(y), bool)
    groups = [np.flatnonzero(y == k) for k in np.unique(y)] if y.dtype.kind in "iub" else [np.arange(len(y))]
    for g in groups:
        many = min(len(g) - 1, max(1, int(round(part * len(g))))) if len(g) > 1 else 0
        out[rng.choice(g, many, replace=False)] = True
    return out
