"""One container for every result, whichever simulator produced it.

NeuroLab's own engine, Brian 2, NEURON, Nengo, snnTorch and Neo all describe
activity differently. A :class:`Recording` holds what they share, spike times
and sampled signals, so one report, one set of measurements and one comparison
work for all of them.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

FORMAT = 1


@dataclass
class Trace:
    """Evenly sampled signals: one row per channel."""

    name: str
    data: np.ndarray
    dt: float
    unit: str = ""
    labels: List[str] = field(default_factory=list)
    start: float = 0.0

    def __post_init__(self) -> None:
        self.data = np.atleast_2d(np.asarray(self.data, dtype=float))
        self.dt = float(self.dt)
        if not self.dt > 0:
            raise ValueError(f"trace '{self.name}' needs a positive sampling step, got {self.dt}")
        if self.labels and len(self.labels) != self.data.shape[0]:
            raise ValueError(
                f"trace '{self.name}' has {self.data.shape[0]} channels but {len(self.labels)} labels"
            )

    @property
    def times(self) -> np.ndarray:
        return self.start + np.arange(self.data.shape[1]) * self.dt


@dataclass
class Recording:
    """Spike times (ms), sampled signals, and how they were made."""

    name: str
    duration: float
    spike_times: np.ndarray = field(default_factory=lambda: np.empty(0))
    spike_ids: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=int))
    units: int = 0
    traces: List[Trace] = field(default_factory=list)
    groups: List[Tuple[str, int, int]] = field(default_factory=list)
    unit_labels: List[str] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)
    home: Any = field(default=None, repr=False, compare=False)    # the project it was read from; not saved with it
    arrays: Dict[str, np.ndarray] = field(default_factory=dict, repr=False, compare=False)    # more numbers that belong to it, by name

    def __post_init__(self) -> None:
        times = np.asarray(self.spike_times, dtype=float).ravel()
        ids = np.asarray(self.spike_ids, dtype=int).ravel()
        if times.shape != ids.shape:
            raise ValueError(f"{times.size} spike times but {ids.size} neuron numbers")
        if times.size and not np.isfinite(times).all():
            raise ValueError("spike times must be finite numbers")
        order = np.lexsort((ids, times))
        self.spike_times, self.spike_ids = times[order], ids[order]
        self.duration = float(self.duration)
        highest = int(ids.max()) + 1 if ids.size else 0
        self.units = max(int(self.units), highest)

    def __repr__(self) -> str:
        parts = [f"{self.duration:g} ms"]
        if self.units:
            parts.append(f"{self.units} neuron{'s' * (self.units != 1)}, {len(self.spike_times)} spike{'s' * (len(self.spike_times) != 1)}")
        if self.units and len(self.spike_times) and self.duration > 0:
            parts.append(f"{1000.0 * len(self.spike_times) / self.units / self.duration:.3g} per second each")
        if self.traces:
            parts.append("signals: " + ", ".join(t.name for t in self.traces[:6]) + (" and more" if len(self.traces) > 6 else ""))
        return f"<{self.name or 'recording'}: {'; '.join(parts)}>"

    def __str__(self) -> str:
        """What an analysis found, in words, so that ``print(result)`` says something."""
        said = self.meta.get("summary") if self.meta.get("kind") == "analysis" else None
        return "\n".join([said] if isinstance(said, str) else map(str, said)) if said else repr(self)

    # -- looking inside ----------------------------------------------------

    def trace(self, name: str) -> Optional[Trace]:
        return next((t for t in self.traces if t.name == name), None)

    def train(self, unit: int) -> np.ndarray:
        """Spike times of one neuron."""
        return self.spike_times[self.spike_ids == unit]

    def trains(self) -> List[np.ndarray]:
        order = np.argsort(self.spike_ids, kind="stable")
        cuts = np.searchsorted(self.spike_ids[order], np.arange(1, self.units))
        return np.split(self.spike_times[order], cuts) if self.units else []

    def label(self, unit: int) -> str:
        return self.unit_labels[unit] if unit < len(self.unit_labels) else f"neuron {unit}"

    def single(self, unit: int) -> "Recording":
        """The part of this recording that belongs to one neuron."""
        times = self.train(unit)
        traces = [
            Trace(t.name, t.data[unit], t.dt, t.unit, start=t.start)
            for t in self.traces if t.data.shape[0] == self.units
        ]
        return Recording(self.label(unit), self.duration, times, np.zeros(times.size, dtype=int), 1,
                         traces, meta=dict(self.meta))

    # -- files ---------------------------------------------------------------

    def save(self, path: Path) -> Path:
        """Write a compressed ``.npz`` that numpy alone can read."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        header = {
            "format": FORMAT, "name": self.name, "duration": self.duration, "units": self.units,
            "groups": [list(g) for g in self.groups], "unit_labels": self.unit_labels, "meta": self.meta,
            "traces": [
                {"name": t.name, "dt": t.dt, "unit": t.unit, "labels": t.labels, "start": t.start}
                for t in self.traces
            ],
        }
        arrays: Dict[str, np.ndarray] = {
            "header": np.frombuffer(json.dumps(plain(header)).encode("utf-8"), dtype=np.uint8),
            "spike_times": self.spike_times, "spike_ids": self.spike_ids,
        }
        for i, t in enumerate(self.traces):
            # A current that drove a run is kept in full, so the run can be repeated exactly.
            arrays[f"trace_{i}"] = t.data if t.name == "injected" else t.data.astype(np.float32)
        arrays.update({f"more_{name}": np.asarray(value) for name, value in self.arrays.items()})
        with path.open("wb") as handle:
            np.savez_compressed(handle, **arrays)
        return path

    @classmethod
    def load(cls, path: Path) -> "Recording":
        with np.load(Path(path), allow_pickle=False) as box:
            if "header" not in box:
                raise ValueError(f"{Path(path).name} is not a NeuroLab recording")
            header = json.loads(bytes(box["header"]).decode("utf-8"))
            if header.get("format", 0) > FORMAT:
                raise ValueError(f"{Path(path).name} was made by a newer NeuroLab. Please update.")
            traces = [
                Trace(t["name"], box[f"trace_{i}"], t["dt"], t["unit"], t["labels"], t["start"])
                for i, t in enumerate(header["traces"])
            ]
            return cls(
                header["name"], header["duration"], box["spike_times"], box["spike_ids"], header["units"],
                traces, [tuple(g) for g in header["groups"]], header["unit_labels"], header["meta"],
                arrays={k[5:]: box[k] for k in box.files if k.startswith("more_")},
            )

    # -- adapters: one per simulator -----------------------------------------

    @classmethod
    def from_spikes(cls, times: Iterable[float], ids: Optional[Iterable[int]] = None, *,
                    duration: Optional[float] = None, name: str = "spikes", units: int = 0) -> "Recording":
        """Plain spike times in milliseconds."""
        t = np.asarray(list(times), dtype=float)
        i = np.zeros(t.size, dtype=int) if ids is None else np.asarray(list(ids), dtype=int)
        end = float(duration) if duration is not None else (float(t.max()) if t.size else 0.0)
        return cls(name, end, t, i, units)

    @classmethod
    def from_voltage(cls, times: Sequence[float], voltage: Any, *, threshold: float = 0.0,
                     name: str = "voltage", unit: str = "mV") -> "Recording":
        """A recorded voltage in ms and mV. Spikes are its upward crossings.

        Works for NEURON vectors and for anything exported from a rig.
        """
        t = np.asarray(times, dtype=float).ravel()
        v = np.atleast_2d(np.asarray(voltage, dtype=float))
        if v.shape[1] != t.size and v.shape[0] == t.size:
            v = v.T
        if t.size < 2 or v.shape[1] != t.size:
            raise ValueError(f"voltage {v.shape} does not match {t.size} time points")
        steps = np.diff(t)
        if (steps <= 0).any():
            raise ValueError("times must increase")
        dt = float(np.median(steps))
        if np.abs(steps - dt).max() > 0.01 * dt:  # variable time step: resample evenly
            grid = np.arange(t[0], t[-1] + dt / 2, dt)
            v = np.vstack([np.interp(grid, t, row) for row in v])
            t = grid
        spikes: List[np.ndarray] = []
        ids: List[np.ndarray] = []
        for number, row in enumerate(v):
            up = np.flatnonzero((row[:-1] < threshold) & (row[1:] >= threshold))
            fraction = (threshold - row[up]) / (row[up + 1] - row[up])
            spikes.append(t[up] - t[0] + fraction * dt)
            ids.append(np.full(up.size, number))
        return cls(name, float(t[-1] - t[0] + dt), np.concatenate(spikes), np.concatenate(ids), v.shape[0],
                   [Trace("voltage", v, dt, unit)])

    @classmethod
    def from_brian2(cls, *monitors: Any, name: str = "Brian 2") -> "Recording":
        """Brian 2 ``SpikeMonitor`` and ``StateMonitor`` objects, in any order."""
        times, ids, units, duration = np.empty(0), np.empty(0, dtype=int), 0, 0.0
        traces: List[Trace] = []
        for monitor in monitors:
            kind = type(monitor).__name__
            if kind in ("SpikeMonitor", "EventMonitor"):
                times = np.concatenate([times, np.asarray(monitor.t) * 1e3])
                ids = np.concatenate([ids, np.asarray(monitor.i, dtype=int) + units])
                units += len(monitor.source)
                duration = max(duration, float(np.ravel(monitor.clock.variables["t"].get_value())[0]) * 1e3)
            elif kind == "StateMonitor":
                stamps = np.asarray(monitor.t) * 1e3
                if stamps.size < 2:
                    continue
                dt = float(stamps[1] - stamps[0])
                for variable in monitor.record_variables:
                    values = np.asarray(getattr(monitor, variable))
                    looks_like_volts = np.nanmax(np.abs(values), initial=0.0) < 1.0 and variable.lower() in ("v", "vm")
                    traces.append(Trace(variable, values * 1e3 if looks_like_volts else values, dt,
                                        "mV" if looks_like_volts else "",
                                        [f"neuron {int(i)}" for i in np.atleast_1d(monitor.record)]))
                duration = max(duration, float(stamps[-1]) + dt)
            else:
                raise TypeError(f"expected a Brian 2 monitor, got {kind}")
        return cls(name, duration, times, ids, units, traces)

    @classmethod
    def from_nengo(cls, sim: Any, *probes: Any, name: str = "Nengo") -> "Recording":
        """A Nengo simulator and its probes. Spike probes become spike times."""
        dt = float(sim.dt) * 1e3
        steps = int(sim.n_steps)
        times: List[np.ndarray] = []
        ids: List[np.ndarray] = []
        units, traces = 0, []
        for probe in probes or tuple(sim.model.probes):
            data = np.atleast_2d(np.asarray(sim.data[probe]).T)
            every = dt * max(1, round(steps / max(1, data.shape[1])))
            if str(getattr(probe, "attr", "")) in ("spikes", "output") and "Neurons" in type(probe.target).__name__:
                unit, step = np.nonzero(data)
                times.append((step + 1) * every)
                ids.append(unit + units)
                units += data.shape[0]
            else:
                label = str(getattr(probe, "label", None) or getattr(probe.obj, "label", None) or "decoded")
                traces.append(Trace(label, data, every))
        return cls(name, steps * dt, np.concatenate(times) if times else np.empty(0),
                   np.concatenate(ids) if ids else np.empty(0, dtype=int), units, traces)

    @classmethod
    def from_raster(cls, spikes: Any, dt: float = 1.0, *, name: str = "snnTorch") -> "Recording":
        """A spike tensor shaped ``(time, neurons)`` as snnTorch produces.

        A batch dimension, ``(time, batch, neurons)``, keeps the first example.
        """
        if hasattr(spikes, "detach"):
            spikes = spikes.detach().cpu().numpy()
        grid = np.asarray(spikes)
        if grid.ndim == 1:
            grid = grid[:, None]
        while grid.ndim > 2:
            grid = grid[:, 0]
        step, unit = np.nonzero(grid > 0)
        return cls(name, grid.shape[0] * dt, (step + 0.5) * dt, unit, grid.shape[1])

    @classmethod
    def from_neo(cls, source: Any, *, name: str = "") -> "Recording":
        """A Neo ``Segment`` (or a ``Block``, whose first segment is used)."""
        segment = source.segments[0] if hasattr(source, "segments") and source.segments else source
        times: List[np.ndarray] = []
        ids: List[np.ndarray] = []
        duration, labels = 0.0, []
        for unit, train in enumerate(getattr(segment, "spiketrains", [])):
            begin = float(train.t_start.rescale("ms"))
            stamps = np.asarray(train.rescale("ms").magnitude, dtype=float) - begin
            times.append(stamps)
            ids.append(np.full(stamps.size, unit))
            labels.append(str(train.name or f"unit {unit}"))
            duration = max(duration, float(train.t_stop.rescale("ms")) - begin)
        traces = []
        for signal in getattr(segment, "analogsignals", []):
            step = float(signal.sampling_period.rescale("ms"))
            data = np.asarray(signal.magnitude, dtype=float).T
            traces.append(Trace(str(signal.name or "signal"), data, step, str(signal.dimensionality)))
            duration = max(duration, data.shape[-1] * step)
        return cls(name or str(segment.name or "Neo"), duration,
                   np.concatenate(times) if times else np.empty(0),
                   np.concatenate(ids) if ids else np.empty(0, dtype=int), len(labels), traces,
                   unit_labels=labels)


def plain(value: Any) -> Any:
    """Turn numpy values into plain JSON-safe Python ones."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return plain(value.tolist())
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)
