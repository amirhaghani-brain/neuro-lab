"""Read tables in Apache Arrow's file format (Feather, version 2) without Arrow.

Large open data sets come this way, such as the wiring of the fly brain. They are
read here directly, a batch of rows at a time, so a table of a gigabyte needs
little memory. Zstandard, which packs most of them, is part of Python since 3.14
and a small package before that. Anything rarer is left to ``pyarrow``.

The format: https://arrow.apache.org/docs/format/Columnar.html. Its descriptions
are FlatBuffers: tables whose first number points back to a list of offsets.
"""

from __future__ import annotations

import mmap
import struct
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

MOST = 1 << 30                      # bytes of one column in one batch
SCHEMA, DICTIONARY, BATCH = 1, 2, 3
INT, FLOAT, TEXT, BOOL = 2, 3, 5, 6
BUFFERS = {INT: 2, FLOAT: 2, TEXT: 3, BOOL: 2}


class _Table:
    """One FlatBuffers table inside the bytes of a message."""

    def __init__(self, raw: bytes, at: int):
        self.raw, self.at = raw, at
        back = at - self._int("<i", at)
        self.rows = [self._int("<H", back + 4 + 2 * k) for k in range((self._int("<H", back) - 4) // 2)]

    def _int(self, kind: str, at: int) -> int:
        size = struct.calcsize(kind)
        if not 0 <= at <= len(self.raw) - size:
            raise ValueError("a description points outside of the file")
        return int(struct.unpack_from(kind, self.raw, at)[0])

    def number(self, field: int, kind: str, other: int = 0) -> int:
        off = self.rows[field] if field < len(self.rows) else 0
        return self._int(kind, self.at + off) if off else other

    def table(self, field: int) -> Optional["_Table"]:
        at = self._to(field)
        return None if at is None else _Table(self.raw, at)

    def _to(self, field: int) -> Optional[int]:
        off = self.rows[field] if field < len(self.rows) else 0
        return self.at + off + self._int("<I", self.at + off) if off else None

    def vector(self, field: int) -> Tuple[int, int]:
        """Where a list begins, and how many entries it has."""
        at = self._to(field)
        return (0, 0) if at is None else (at + 4, self._int("<I", at))

    def text(self, field: int) -> str:
        at, n = self.vector(field)
        return self.raw[at:at + n].decode("utf-8", "replace")

    def tables(self, field: int) -> List["_Table"]:
        at, n = self.vector(field)
        if n > 10_000:
            raise ValueError("a description is too long")
        return [_Table(self.raw, at + 4 * k + self._int("<I", at + 4 * k)) for k in range(n)]


def batches(path: Path, wanted: Sequence[str]) -> Iterator[Dict[str, Any]]:
    """The columns ``wanted``, a batch of rows at a time. Missing numbers become NaN."""
    try:
        yield from _read(Path(path), list(wanted))
    except _Packed:
        yield from _with_arrow(Path(path), list(wanted))


class _Packed(Exception):
    """The file uses something that is left to Arrow."""


def _unpacker() -> Any:
    """Zstandard, from Python itself or from the package that brings it to older ones."""
    try:
        from compression import zstd                        # type: ignore[import-not-found]
    except ImportError:
        try:
            from backports import zstd                      # type: ignore[import-not-found]
        except ImportError:
            return None
    return zstd.decompress


def _read(path: Path, wanted: List[str]) -> Iterator[Dict[str, Any]]:
    with open(path, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        if raw[:6] != b"ARROW1":
            raise ValueError(f"{path.name} is not a Feather file (version 2)")
        at, columns = 8, []                                 # type: ignore[var-annotated]
        while at + 8 <= len(raw):
            mark, size = struct.unpack_from("<iI", raw, at)
            if mark != -1 or size == 0:
                break                                       # the summary at the end
            if at + 8 + size > len(raw):
                raise ValueError(f"{path.name} is not complete")
            message = bytes(raw[at + 8:at + 8 + size])
            top = _Table(message, struct.unpack_from("<I", message)[0])
            kind, inner, length = top.number(1, "<B"), top.table(2), top.number(3, "<q")
            body = at + 8 + size
            if length < 0 or body + length > len(raw) or inner is None:
                raise ValueError(f"{path.name} is not complete")
            if kind == SCHEMA:
                columns = [_column(f) for f in inner.tables(1)]
                missing = [w for w in wanted if w not in [c[0] for c in columns]]
                if missing:
                    raise ValueError(f"{path.name} has no column '{missing[0]}'. It has: {', '.join(c[0] for c in columns)}")
            elif kind == BATCH:
                yield _batch(inner, raw, body, length, columns, wanted, path)
            elif kind == DICTIONARY:
                raise _Packed
            at = body + length


def _column(field: _Table) -> Tuple[str, int, str]:
    kind, sort = field.number(2, "<B"), field.table(3)
    name = field.text(0)
    if field.table(4) is not None or kind not in BUFFERS or field.vector(5)[1]:
        raise _Packed                                       # lists, dates and shared words are Arrow's own business
    if kind == INT and sort is not None:
        return name, kind, ("i" if sort.number(1, "<B") else "u") + str(sort.number(0, "<i") // 8)
    if kind == FLOAT and sort is not None:
        return name, kind, "f" + {0: "2", 1: "4", 2: "8"}[sort.number(0, "<h")]
    return name, kind, ""


def _batch(inner: _Table, raw: Any, body: int, length: int, columns: List[Tuple[str, int, str]], wanted: List[str], path: Path) -> Dict[str, Any]:
    packed, unpack = inner.table(3), None
    if packed is not None:
        unpack = _unpacker()
        if packed.number(0, "<b") != 1 or unpack is None:   # 1 is Zstandard, 0 is LZ4
            raise _Packed
    rows = inner.number(0, "<q")
    nodes, _ = inner.vector(1)
    slots, many = inner.vector(2)
    out: Dict[str, Any] = {}
    slot = 0
    for k, (name, kind, dtype) in enumerate(columns):
        mine = []
        for q in range(BUFFERS[kind]):
            if slot + q >= many:
                raise ValueError(f"{path.name} is not complete")
            begin, size = struct.unpack_from("<qq", inner.raw, slots + 16 * (slot + q))
            if begin < 0 or size < 0 or begin + size > length:
                raise ValueError(f"{path.name} points outside of itself")
            mine.append((body + begin, size))
        slot += BUFFERS[kind]
        if name not in wanted:
            continue
        parts = [_unpacked(raw[begin:begin + size], unpack) for begin, size in mine]
        empty = struct.unpack_from("<q", inner.raw, nodes + 16 * k + 8)[0]
        there = np.unpackbits(np.frombuffer(parts[0], np.uint8), bitorder="little")[:rows].astype(bool) if empty else None
        if kind == TEXT:
            ends = np.frombuffer(parts[1], "<i4", rows + 1)
            out[name] = [parts[2][a:b].decode("utf-8", "replace") for a, b in zip(ends[:-1], ends[1:])]
            continue
        if kind == BOOL:
            values = np.unpackbits(np.frombuffer(parts[1], np.uint8), bitorder="little")[:rows].astype(bool)
        else:
            values = np.frombuffer(parts[1], "<" + dtype, rows)
        out[name] = values if there is None else np.where(there, values, np.nan)
    return out


def _unpacked(part: bytes, unpack: Any) -> bytes:
    if unpack is None or not part:
        return part
    size = struct.unpack_from("<q", part)[0]                # how long it was, or -1 where packing was not worth it
    if size < 0:
        return part[8:]
    if size > MOST:
        raise ValueError("a part of the file is far too long")
    whole = unpack(part[8:])
    if len(whole) != size:
        raise ValueError("a part of the file is damaged")
    return whole


def _with_arrow(path: Path, wanted: List[str]) -> Iterator[Dict[str, Any]]:
    from ...core.package import pip

    try:
        import pyarrow.ipc
    except ImportError:
        raise ValueError(f"{path.name} is compressed. To read it, add a small package: {pip('backports.zstd')}. If that is not enough: {pip('pyarrow')}") from None
    with pyarrow.ipc.open_file(str(path)) as table:
        for k in range(table.num_record_batches):
            batch = table.get_batch(k)
            batch.validate(full=True)
            yield {w: batch.column(batch.schema.get_field_index(w)).to_numpy(zero_copy_only=False) for w in wanted}


__all__ = ["batches"]
