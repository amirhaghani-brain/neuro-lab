"""What a script shows: a neuron with its shape, a network in space, or the whole brain, moment by moment.

A picture that moves is called a track. It has a head (what there is to draw, as
JSON) and frames (one number for each thing that is drawn, as 16-bit numbers).
While a script runs inside NeuroLab Studio, its tracks go to a folder that the
Studio reads as they grow, so you watch the simulation while it runs. Anywhere
else, :func:`show` writes one page and opens it.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .recording import Recording, plain

FOLDER = "NEUROLAB_STAGE"
MOST_FRAMES = 60_000
MOST_TRACKS = 40


def folder() -> Optional[Path]:
    where = os.environ.get(FOLDER)
    return Path(where) if where and Path(where).is_dir() else None


def _text(head: Mapping[str, Any]) -> str:
    return json.dumps(plain(dict(head)), separators=(",", ":"), ensure_ascii=False)


def squeeze(values: Any, low: float, high: float) -> bytes:
    """Numbers as 16 bits each, with ``low`` as 0 and ``high`` as 65535."""
    x = (np.asarray(values, dtype=np.float64) - low) * (65535.0 / (high - low))
    return np.clip(np.nan_to_num(x) + 0.5, 0, 65535).astype("<u2").tobytes()


class Track:
    """One moving picture that is being written."""

    def __init__(self, where: Path, head: Mapping[str, Any]):
        number = len(list(where.glob("*.json"))) + 1
        self.path = where / f"{number:03d}"
        self.low, self.high = float(head["low"]), float(head["high"])
        self.frames, self._late, self._held = 0, 0.0, b""
        self._out = open(self.path.with_suffix(".bin"), "wb")
        fresh = self.path.with_suffix(".part")
        fresh.write_text(_text(head), encoding="utf-8")
        fresh.replace(self.path.with_suffix(".json"))      # it appears whole or not at all

    def frame(self, values: Any, _: Any = None) -> None:
        self._held += squeeze(values, self.low, self.high)
        self.frames += 1
        now = time.monotonic()
        if now - self._late > 0.05:
            self._out.write(self._held)
            self._out.flush()
            self._held, self._late = b"", now

    def close(self, **more: Any) -> None:
        self._out.write(self._held)
        self._out.close()
        fresh = self.path.with_suffix(".tail")
        fresh.write_text(_text({"frames": self.frames, **more}), encoding="utf-8")
        fresh.replace(self.path.with_suffix(".end"))


def open_track(head: Mapping[str, Any]) -> Optional[Track]:
    """Start a track if somebody is watching. Without a Studio this does nothing."""
    where = folder()
    if where is None or len(list(where.glob("*.json"))) >= MOST_TRACKS:
        return None
    return Track(where, head)


# -- a finished recording as a picture ---------------------------------------------------------------------

def can_show(rec: Recording) -> bool:
    return rec.meta.get("kind") in ("shape", "brain", "circuit", "network")


def cell_head(meta: Mapping[str, Any], duration: float, step: float, items: int) -> Dict[str, Any]:
    keep = ("shape", "channels", "note", "inputs", "ears", "blocked", "watched", "membrane")
    return {"kind": "cell", "title": meta.get("model", "neuron"), "duration": duration, "step": step, "items": items, "low": -100.0, "high": 60.0,
            **{k: meta[k] for k in keep if k in meta}}


def network_head(meta: Mapping[str, Any], duration: float, groups: Sequence[Sequence[Any]]) -> Dict[str, Any]:
    spec = meta.get("circuit") or {}
    kinds = {k: g.get("neuron", "") for k, g in (spec.get("groups") or {}).items()}
    paths = []
    for name, row in (spec.get("synapses") or {}).items():
        for a in row["from"]:
            for b in row["to"]:
                calm = row.get("kind") == "conductance" and float(row.get("reversal", 0)) < -60 or row.get("kind") != "conductance" and float(row.get("weight", 0)) < 0
                paths.append({"name": name, "from": a, "to": b, "holds": bool(calm), "chance": float(row.get("chance", 1.0) or 1.0), "each": row.get("each"),
                              "near": row.get("near"), "pattern": row.get("pattern", "random"), "delay": float(row.get("delay", 1.0)), "weight": float(row.get("weight", 1.0))})
    if not spec:
        paths = [{"name": "EI", "from": "E", "to": "I", "holds": False, "chance": 0.2, "each": None, "near": None, "pattern": "random", "delay": 1.5, "weight": 1.0},
                 {"name": "IE", "from": "I", "to": "E", "holds": True, "chance": 0.2, "each": None, "near": None, "pattern": "random", "delay": 1.5, "weight": 1.0}]
    return {"kind": "network", "title": meta.get("title") or meta.get("model", "network"), "duration": duration, "step": 1.0, "items": 0, "low": 0.0, "high": 1.0,
            "groups": [[g[0], int(g[1]), int(g[2]), kinds.get(g[0], "")] for g in groups], "paths": paths,
            "inputs": [k for k in (spec.get("inputs") or {})], "seed": int(meta.get("seed", 1))}


def scene(rec: Recording) -> Tuple[Dict[str, Any], bytes, Dict[str, Any]]:
    """The head, the frames and the tail of a finished recording."""
    kind = rec.meta.get("kind")
    if kind == "shape":
        every, volts = rec.trace("everywhere"), rec.trace("voltage")
        if every is None:
            raise ValueError("This run did not keep the voltage of the whole neuron")
        head = cell_head(rec.meta, rec.duration, every.dt, every.data.shape[0])
        return head, squeeze(every.data.T, head["low"], head["high"]), {"frames": every.data.shape[1], **cell_tail(rec)}
    if kind == "brain":
        from . import brain as B

        activity = rec.trace("activity")
        matrix = B.unpack(rec.meta["matrix"]) if rec.meta.get("matrix") else B.sketch_connectome()
        ids = {r.id: r.index for r in B.regions()}
        low, high = float(min(-12.0, activity.data.min())), float(max(20.0, activity.data.max()))
        head = {"kind": "brain", "title": f"Brain, {rec.meta.get('preset') or 'your settings'}", "duration": rec.duration, "step": activity.dt, "items": activity.data.shape[0],
                "low": low, "high": high, "off": [ids[x] for x in rec.meta.get("lesions") or [] if x in ids], "params": rec.meta.get("params") or {},
                "scale": 1.0 / max(float(matrix.sum(axis=1).mean()), 1e-12),
                "wires": [[int(j), int(i), round(float(matrix[i, j]), 4)] for i, j in np.argwhere(matrix > 0.05 * matrix.max())], "rules": rec.meta.get("rules") or []}
        return head, squeeze(activity.data.T, low, high), {"frames": activity.data.shape[1], "notes": rec.meta.get("said") or []}
    if kind in ("circuit", "network"):
        groups = [g for g in rec.groups] or [("neurons", 0, rec.units)]
        head = network_head(rec.meta, rec.duration, groups)
        tail = {"frames": 0, "spikes": [np.round(rec.spike_times, 2).tolist(), rec.spike_ids.tolist()]}
        return head, b"", tail
    raise ValueError(f"'{rec.name}' has no picture in space. Its charts are in its report.")


def cell_tail(rec: Recording) -> Dict[str, Any]:
    volts, outside = rec.trace("voltage"), rec.trace("outside")
    thin = max(1, int(np.ceil(volts.data.shape[1] / 6000)))
    out = {"spikes": np.round(rec.spike_times, 3).tolist(),
           "curves": {"dt": volts.dt * thin, "names": volts.labels, "values": [np.round(row[::thin], 2).tolist() for row in volts.data]}}
    if outside is not None:
        out["outside"] = {"dt": outside.dt * thin, "names": outside.labels, "values": [np.round(row[::thin], 3).tolist() for row in outside.data]}
    return out


def send(rec: Recording) -> bool:
    """Give a finished recording to the Studio, if one is watching."""
    if folder() is None or not can_show(rec):
        return False
    head, frames, tail = scene(rec)
    track = open_track(head)
    if track is None:
        return False
    track._held, track.frames = frames, tail.pop("frames")
    track.close(**tail)
    return True


# -- charts from a script ----------------------------------------------------------------------------------

def plot(*series: Any, title: str = "", x: str = "", y: str = "", names: Sequence[str] = (), note: str = "") -> Dict[str, Any]:
    """Draw curves from your script: ``plot(times, volts, title="Voltage")`` or ``plot((x, a), (x, b), names=["one", "two"])``.

    In the Studio the chart appears beside your code. Anywhere else it opens as a page with :func:`neurolab.show`.
    """
    from . import panels

    if len(series) in (1, 2) and not isinstance(series[0], (tuple, dict)):
        values = np.asarray(series[-1], dtype=float)
        series = ((np.arange(len(values)) if len(series) == 1 else series[0], values),)
    rows = [panels.line(names[k] if k < len(names) else "", s[0], s[1]) if not isinstance(s, dict) else s for k, s in enumerate(series)]
    return add_panel(panels.xy(title or "Chart", rows, x, y, note=note))


PANELS: List[Dict[str, Any]] = []


def add_panel(panel: Mapping[str, Any]) -> Dict[str, Any]:
    panel = dict(panel)
    where = folder()
    if where is not None:
        with open(where / "charts.jsonl", "a", encoding="utf-8") as out:
            out.write(_text(panel) + "\n")
    else:
        PANELS.append(panel)
    return panel
