"""A recording for the desk: what is in it, and any piece of it with all of its channels.

A recording can be much larger than a picture of it. So a piece is sent as it will be drawn: every sample where there
are few, and the lowest and the highest value of every stretch where there are many. No peak gets lost on the way.
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..engine.recording import Recording, Trace

MOST_KEPT = 1_500_000_000        # bytes of samples that stay in memory. The newest one always stays
MOST_SENT = 640_000              # numbers in one answer
OPEN_DATA = ("human-neuron", "eeg-rest", "eeg-hands", "eeg-imagine")            # the open data sets that are recordings


class Recordings:
    def __init__(self, workspace: Path):
        self.workspace = Path(workspace)
        self.kept: "OrderedDict[Tuple[Any, ...], Tuple[Recording, Dict[str, Any]]]" = OrderedDict()
        self.lock = threading.Lock()

    # -- finding it ------------------------------------------------------------------------------------------

    def _place(self, name: str) -> Path:
        """A file of the workspace. A path may not lead out of it, but a link that somebody put into the folder may
        point to another disk."""
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or name.startswith("~") or any(p.startswith(".") for p in path.parts):
            raise PermissionError("That is outside the workspace.")
        return self.workspace / path

    def _of_result(self, name: str) -> Optional[Path]:
        folder, _, id = name.partition("/")
        file = self.workspace / "results" / id / "recording.npz"
        return file if folder == "results" and id and "/" not in id and file.is_file() else None

    def _stamp(self, files: List[Path]) -> Tuple[Any, ...]:
        return tuple((str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in files)

    def _source(self, name: str) -> Tuple[Tuple[Any, ...], Any]:
        """What it was at this moment, and how to read it."""
        from ..engine.files import opendata
        from ..engine.files.importer import open_recording
        from ..engine.files.practice import is_practice, practice

        if is_practice(name):
            return (name.lower(),), lambda: practice(name)
        word, _, part = name.strip("/").partition("/")
        data = opendata.DATASETS.get(word.lower())
        if data is not None and word in OPEN_DATA:
            opendata.need(word)
            if data.one:
                return self._stamp([data.path(f.name) for f in data.files]), lambda: opendata.joined(word)
            if data.parts:
                sweeps = dict(data.parts)
                if part and part not in sweeps:
                    raise ValueError(f"'{word}' has no part called '{part}'. It has: {', '.join(sweeps)}")
                sweep = sweeps[part or data.parts[0][0]]
                return (*self._stamp([data.path()]), sweep), lambda: open_recording(data.path(), sweep=sweep)
            file = next((data.path(f.name) for f in data.files if f.name.startswith(part)), None)
            if file is None:
                raise ValueError(f"'{word}' has no part called '{part}'. It has: {', '.join(Path(f.name).stem for f in data.files)}")
            return self._stamp([file]), lambda: open_recording(file)
        kept = self._of_result(name)
        if kept is not None:
            return self._stamp([kept]), lambda: Recording.load(kept)
        path = self._place(name)
        if not path.is_file():
            raise ValueError(f"There is no file at {name}. It was moved or removed.")
        return self._stamp([path]), lambda: open_recording(path)

    def read(self, name: str) -> Tuple[Recording, Dict[str, Any]]:
        """The recording and what it holds. While it does not change it is read once."""
        stamp, load = self._source(name)
        with self.lock:
            if stamp not in self.kept:
                try:
                    rec = load()
                except SystemExit as error:                       # a reader of somebody's own may do anything
                    raise ValueError(f"It could not be read: {error}") from None
                self.kept[stamp] = (rec, self._told(name, rec))
            self.kept.move_to_end(stamp)
            while len(self.kept) > 1 and sum(t.data.nbytes for r, _ in self.kept.values() for t in r.traces) > MOST_KEPT:
                self.kept.popitem(last=False)
            return self.kept[stamp]

    # -- what is in it ------------------------------------------------------------------------------------------

    def _told(self, name: str, rec: Recording) -> Dict[str, Any]:
        signals = []
        for t in rec.traces:
            factor, unit = _scale(t)
            signals.append({"name": t.name, "unit": unit, "factor": factor, "channels": t.data.shape[0], "rate": 1000.0 / t.dt, "samples": t.data.shape[1],
                            "labels": [_plain(q) for q in t.labels] if t.labels else []})
        # A signal without a single spike says nothing about how many neurons there are: it may be a brain wave.
        neurons = rec.units if rec.spike_times.size or not rec.traces else 0
        notes = [n.replace("uV", "µV") for n in rec.meta.get("notes") or [] if isinstance(n, str)]
        out = {"path": name, "name": rec.name, "seconds": rec.duration / 1000.0, "notes": notes, "signals": signals, "neurons": neurons, "spikes": int(rec.spike_times.size),
               "names": [_plain(rec.label(i)) for i in range(min(neurons, 200))], "events": len(rec.meta.get("events") or []), "parts": parts_of(name),
               # Sweeps are the same cell several times, side by side. They are no channels and no neurons.
               "sweeps": bool(rec.traces) and rec.traces[0].data.shape[0] > 1 and all(re.fullmatch(r"sweep \d+", q or "") for q in rec.traces[0].labels or [""])}
        out["overview"] = self._overview(rec, signals)
        return out

    def _overview(self, rec: Recording, signals: List[Dict[str, Any]]) -> Dict[str, Any]:
        """One line for the whole recording: its first signal, or, where there are only spikes, how often they come."""
        at = next((k for k, s in enumerate(signals) if s["name"] not in ("current", "injected")), None)
        if at is not None:
            t = rec.traces[at]
            return {"name": signals[at]["labels"][0] if signals[at]["labels"] else t.name, "unit": signals[at]["unit"], **_drawn(t, 0, t.data.shape[1], 1200, signals[at]["factor"], rows=slice(0, 1))}
        bins = int(np.clip(rec.duration / 50.0, 1, 600))
        count, edges = np.histogram(rec.spike_times, bins=bins, range=(0.0, max(rec.duration, 1e-9)))
        width = (edges[1] - edges[0]) / 1000.0
        return {"name": "", "unit": "Hz", "from": width / 2, "step": width, "y": [np.round(count / width / max(rec.units, 1), 3).tolist()]}

    def piece(self, name: str, begin: Optional[float] = None, end: Optional[float] = None, points: int = 1600) -> Dict[str, Any]:
        """Every channel between two moments, in seconds. Without them, the whole recording and what is in it."""
        rec, told = self.read(name)
        total = rec.duration / 1000.0
        a = min(max(0.0, begin or 0.0), total)
        b = min(max(a, end if end is not None else total), total)
        out: Dict[str, Any] = {} if begin is not None or end is not None else dict(told)
        rows = sum(t.data.shape[0] for t in rec.traces)
        points = max(200, min(int(points), 6000, MOST_SENT // max(rows, 1)))
        out.update({"from": a, "till": b, "lanes": []})
        for t, s in zip(rec.traces, told["signals"]):
            size = t.data.shape[1]
            first = int(np.clip(np.floor((a * 1000.0 - t.start) / t.dt), 0, size - 1))
            last = int(np.clip(np.ceil((b * 1000.0 - t.start) / t.dt) + 1, first + 1, size))
            out["lanes"].append({"signal": t.name, **_drawn(t, first, last, points, s["factor"])})
        if told["neurons"]:
            inside = (rec.spike_times >= a * 1000.0) & (rec.spike_times <= b * 1000.0)
            times, ids = rec.spike_times[inside] / 1000.0, rec.spike_ids[inside]
            fine = max((b - a) / max(points, 1), 1e-6)
            trains = []
            for k in range(rec.units):
                own = times[ids == k]
                if own.size > points:                              # two spikes on the same dot of the screen are one line
                    own = own[np.unique(np.floor((own - a) / fine), return_index=True)[1]]
                trains.append(np.round(own, 6).tolist())
            out["trains"] = trains
        return out


# -- open data ----------------------------------------------------------------------------------------------------


def parts_of(name: str) -> List[str]:
    """The names of the pieces of an open data set, such as ``human-neuron/noise``."""
    from ..engine.files.opendata import DATASETS

    word = name.strip("/").partition("/")[0].lower()
    if word not in OPEN_DATA or DATASETS[word].one:
        return []
    data = DATASETS[word]
    return [f"{word}/{p}" for p in (dict(data.parts) if data.parts else [Path(f.name).stem for f in data.files])]


def shelf() -> List[Dict[str, Any]]:
    """The open recordings, and whether they are on this computer already. Nothing is fetched here."""
    from ..engine.files.opendata import DATASETS, size_text

    return [{"path": n, "name": d.title, "about": d.about, "licence": d.licence, "cite": d.cite, "home": d.home, "size": size_text(d.size), "here": bool(d.here), "parts": parts_of(n)}
            for n, d in ((n, DATASETS[n]) for n in OPEN_DATA)]


# -- numbers for a picture ------------------------------------------------------------------------------------------


def _plain(text: str) -> str:
    return re.sub(r"\bu(V|A|s)\b", r"µ\1", text)


def _scale(t: Trace) -> Tuple[float, str]:
    """The unit in which a signal is easy to read: what stays under one millivolt is shown in microvolts. Most channels
    decide, so that a single bad one does not make the others small."""
    if t.unit == "mV" and t.data.size and float(np.median(np.nanmax(np.abs(t.data), axis=1, initial=0.0))) < 1.0:
        return 1000.0, "µV"
    return 1.0, _plain(t.unit)


def _drawn(t: Trace, first: int, last: int, points: int, factor: float, rows: slice = slice(None)) -> Dict[str, Any]:
    """Samples FIRST to LAST as at most POINTS numbers for each channel, in seconds from the beginning."""
    data = t.data[rows, first:last]
    size = data.shape[1]
    begin, step = (t.start + first * t.dt) / 1000.0, t.dt / 1000.0
    if size > points:
        each = int(np.ceil(size / (points // 2)))
        whole = size // each * each
        blocks = data[:, :whole].reshape(data.shape[0], -1, each)
        gaps = np.isnan(blocks)
        low, high = np.where(gaps, np.inf, blocks).argmin(axis=2), np.where(gaps, -np.inf, blocks).argmax(axis=2)
        # The two values stand in the order in which they came, so that a slow rise is drawn as a rise.
        two = np.sort(np.stack([low, high], axis=2), axis=2)
        out = np.take_along_axis(blocks, two, axis=2).reshape(data.shape[0], -1)
        if whole < size:
            rest = data[:, whole:]
            out = np.concatenate([out, np.fmin.reduce(rest, axis=1, keepdims=True), np.fmax.reduce(rest, axis=1, keepdims=True)], axis=1)
        begin, step, data = begin + step * each / 4, step * each / 2, out
    data = data * factor
    reach = float(np.nanmax(np.abs(data), initial=0.0)) or 1.0
    digits = int(np.clip(4 - np.floor(np.log10(reach)), 0, 12)) if np.isfinite(reach) else 6
    y = np.round(data, digits).tolist()
    if not np.isfinite(data).all():                                  # a gap in the recording stays a gap in the picture
        y = [[v if np.isfinite(v) else None for v in row] for row in y]
    return {"from": begin, "step": step, "y": y}


__all__ = ["OPEN_DATA", "Recordings", "parts_of", "shelf"]
