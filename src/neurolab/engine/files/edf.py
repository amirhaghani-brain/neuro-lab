"""Read EDF and BDF files, the usual format for EEG, sleep and other long recordings of the body.

Format: Kemp et al. 1992, Electroencephalogr. Clin. Neurophysiol. 82:391-393; EDF+ in Kemp & Olivan 2003,
Clin. Neurophysiol. 114:1755-1761.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List

import numpy as np

from ..recording import Recording, Trace

TO_MICROVOLT = {"uv": 1.0, "µv": 1.0, "\u03bcv": 1.0, "mv": 1000.0, "v": 1e6, "nv": 0.001}


def read_edf(path: Path) -> Recording:
    """Signals in microvolts, one trace for each sampling rate, and the marked events in ``meta["events"]``."""
    path = Path(path)
    raw = path.read_bytes()
    wide = 3 if path.suffix.lower() == ".bdf" else 2  # BDF holds 24-bit samples
    try:
        head = raw[:256]
        begin, records, length, count = int(head[184:192]), int(head[236:244]), float(head[244:252]), int(head[252:256])
        fields: List[List[str]] = []
        at = 256
        for width in (16, 80, 8, 8, 8, 8, 8, 80, 8):
            fields.append([raw[at + k * width:at + (k + 1) * width].decode("latin-1").strip() for k in range(count)])
            at += width * count
        labels, _, units, plo, phi, dlo, dhi, _, sizes = fields
        size = np.array(sizes, dtype=int)
        per = int(size.sum())
        have = (len(raw) - begin) // (per * wide)
        records = have if records < 0 else min(records, have)  # -1 while a recording is still running
        if count < 1 or records < 1 or length < 0 or (size < 1).any():
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError(f"{path.name} does not follow the EDF format, or is cut off") from None
    if wide == 2:
        table = np.frombuffer(raw, "<i2", records * per, begin).reshape(records, per)
    else:
        parts = np.frombuffer(raw, np.uint8, records * per * 3, begin).reshape(records, per, 3).astype(np.int32)
        table = parts[..., 0] | parts[..., 1] << 8 | parts[..., 2] << 16
        table = np.where(table >= 1 << 23, table - (1 << 24), table)
    edge = np.concatenate([[0], np.cumsum(size)])
    events: List[List[Any]] = []
    rows = []
    notes: List[str] = []
    for k in range(count):
        part = table[:, edge[k]:edge[k + 1]]
        if labels[k] in ("EDF Annotations", "BDF Annotations"):
            events += _events(raw, begin, per * wide, records, int(edge[k]) * wide, int(size[k]) * wide)
            continue
        lo, hi, d0, d1 = (float(v[k]) for v in (plo, phi, dlo, dhi))
        scale = (hi - lo) / (d1 - d0) if d1 != d0 else 1.0
        signal = (part.ravel() - d0) * scale + lo
        unit = units[k].lower()
        rows.append((labels[k].strip(".").strip(), signal * TO_MICROVOLT.get(unit, 1.0), size[k], "uV" if unit in TO_MICROVOLT else units[k]))
    if not rows:
        raise ValueError(f"{path.name} holds no signals")
    traces = []
    for kind in dict.fromkeys((r[2], r[3]) for r in rows):
        same = [r for r in rows if (r[2], r[3]) == kind]
        step = (length or 1.0) * 1000.0 / float(kind[0])
        traces.append(Trace("eeg" if kind[1] == "uV" else "signal", np.vstack([r[1] for r in same]), step, kind[1], [r[0] for r in same]))
    traces.sort(key=lambda t: -t.data.shape[0])
    if len(traces) > 1:
        notes.append(f"The channels were sampled at {len(traces)} different rates.")
    kinds = sorted({e[2] for e in events})
    if kinds:
        notes.append(f"{len(events)} marks in the file: {', '.join(kinds[:8])}.")
    return Recording(path.stem, records * (length or 1.0) * 1000.0, traces=traces,
                     meta={"kind": "file", "notes": notes, "events": sorted(events, key=lambda e: e[0])})


def _events(raw: bytes, begin: int, step: int, records: int, at: int, size: int) -> List[List[Any]]:
    """Marks such as ``+4.2 \\x15 4.1 \\x14 T2 \\x14``: onset, length, text."""
    out: List[List[Any]] = []
    for r in range(records):
        first = begin + r * step + at
        for mark in raw[first:first + size].split(b"\x00"):
            parts = mark.split(b"\x14")
            if len(parts) < 2 or mark[:1] not in (b"+", b"-"):
                continue
            when, _, lasts = parts[0].partition(b"\x15")
            for text in parts[1:]:
                if text:  # an empty text only says when this piece of the file starts
                    out.append([float(when) * 1000.0, float(lasts or 0) * 1000.0, text.decode("utf-8", "replace").strip()])
    return out
