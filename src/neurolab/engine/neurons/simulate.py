"""Run single-neuron models: one neuron, or a whole sweep at once."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Union

import numpy as np

from .cells import CellModel, get_model
from ..language.custom import CustomModel
from ..recording import Recording, Trace

SHAPES = ("step", "ramp", "pulses", "sine", "noise")


@dataclass(frozen=True)
class Stimulus:
    """How the injected current changes over time.

    ``shape`` scales the model's own current ``I``:

    * ``step``   on between ``start`` and ``stop``
    * ``ramp``   rises evenly from zero to ``I``
    * ``pulses`` ``width`` ms on, repeated ``frequency`` times a second
    * ``sine``   swings between zero and ``I`` at ``frequency`` Hz
    * ``noise``  a step plus white noise of strength ``noise``

    ``noise`` can be added to any shape. It is given as the standard deviation
    of the current over one millisecond, so results do not depend on ``dt``.
    """

    shape: str = "step"
    start: float = 0.0
    stop: Optional[float] = None
    frequency: float = 8.0
    width: float = 5.0
    noise: float = 0.0

    def __post_init__(self) -> None:
        if self.shape not in SHAPES:
            raise ValueError(f"unknown stimulus '{self.shape}'. Choose one of: {', '.join(SHAPES)}")
        if self.noise < 0 or self.frequency < 0 or self.width < 0:
            raise ValueError("stimulus noise, frequency and width cannot be negative")

    def envelope(self, t: np.ndarray, duration: float) -> np.ndarray:
        """Multiplier for ``I`` at every time in ``t`` (ms)."""
        stop = duration if self.stop is None else self.stop
        on = (t >= self.start) & (t < stop)
        since = t - self.start
        if self.shape == "ramp":
            level = since / max(stop - self.start, 1e-9)
        elif self.shape == "pulses":
            period = 1000.0 / max(self.frequency, 1e-9)
            level = (np.mod(since, period) < self.width).astype(float)
        elif self.shape == "sine":
            level = 0.5 - 0.5 * np.cos(2 * np.pi * self.frequency * since / 1000.0)
        else:
            level = np.ones_like(t)
        return np.where(on, level, 0.0)


Number = Union[int, float]


def broadcast(values: Mapping[str, Any]) -> tuple[Dict[str, np.ndarray], int]:
    """Give every parameter the same length and report that length."""
    arrays = {k: np.atleast_1d(np.asarray(v, dtype=float)) for k, v in values.items()}
    for key, value in arrays.items():
        if value.ndim > 1 or not np.isfinite(value).all():
            raise ValueError(f"parameter '{key}' must be a finite number or a flat list of them")
    sizes = {a.size for a in arrays.values()} - {1}
    if len(sizes) > 1:
        raise ValueError(f"parameter lists have different lengths: {sorted(sizes)}")
    n = sizes.pop() if sizes else 1
    return {k: np.broadcast_to(a, (n,)).copy() for k, a in arrays.items()}, n


def simulate(
    model: Union[str, CellModel],
    duration: float = 500.0,
    *,
    preset: str = "",
    params: Optional[Mapping[str, Any]] = None,
    stimulus: Optional[Stimulus] = None,
    seed: int = 1,
    dt: Optional[float] = None,
    sample: Optional[float] = None,
    traces: bool = True,
    waveform: Optional[Trace] = None,
    labels: Optional[List[str]] = None,
    strict: bool = True,
    progress: Optional[Callable[[float], None]] = None,
) -> Recording:
    """Simulate a neuron, or one neuron per value when a parameter is a list.

    >>> simulate("izhikevich", 500, preset="chattering")
    >>> simulate("lif", 1000, params={"I": [200, 300, 400]})   # three at once

    ``waveform`` injects a recorded current. ``I`` then adds a constant to it,
    and starts at zero unless you set it. ``strict`` refuses a result in which any
    neuron ran off to infinity; without it, their numbers are in ``meta["lost"]``.
    """
    cell = get_model(model) if isinstance(model, str) else model
    if not (np.isfinite(duration) and 0 < duration <= 600_000):
        raise ValueError("duration must be between 0 and 600,000 ms")
    dt = float(dt or cell.dt)
    if not 0 < dt <= 1.0:
        raise ValueError("dt must be between 0 and 1 ms")
    stim = stimulus or Stimulus()
    values = cell.resolve(preset, params)
    if waveform is not None and "I" not in (params or {}):
        values["I"] = 0.0
    p, n = broadcast(values)
    steps = int(round(duration / dt))
    every = max(1, int(round((sample or max(dt, 0.1)) / dt)))
    rng = np.random.default_rng(seed)

    state = cell.init(p, n)
    clock = np.arange(steps) * dt
    drive = stim.envelope(clock, duration)
    injected = np.zeros(steps) if waveform is None else np.interp(clock, waveform.times, waveform.data[0], 0.0, 0.0)
    jitter = stim.noise / np.sqrt(dt) if stim.noise else 0.0
    volts = np.empty((n, (steps + every - 1) // every), dtype=float) if traces else None
    amps = np.empty_like(volts) if traces else None
    times: List[np.ndarray] = []
    ids: List[np.ndarray] = []
    peak = cell.v_range[1] - 5.0
    just_fired = np.zeros(n, dtype=bool)
    resets = cell.resets

    for k in range(steps):
        current = p["I"] * drive[k] + injected[k]
        if jitter:
            current = current + jitter * rng.standard_normal(n)
        if volts is not None and k % every == 0:
            v = cell.voltage(state)
            # Reset models jump straight past the spike's peak. Draw it, but only
            # in the picture: the state itself must never see this value.
            volts[:, k // every] = np.where(just_fired, peak, v) if resets else v
            amps[:, k // every] = current
            just_fired[:] = False
        when = cell.advance(state, p, current, dt)
        fired = ~np.isnan(when)
        if fired.any():
            who = np.flatnonzero(fired)
            times.append((k + when[who]) * dt)
            ids.append(who)
            just_fired |= fired
        if progress is not None and k % 2000 == 0:
            progress(k / steps)
    lost = np.zeros(n, dtype=bool)
    for x in state.values():
        if x.dtype.kind == "f":
            lost |= ~np.isfinite(x.reshape(-1, n)).all(axis=0)
    if strict and lost.any():
        raise FloatingPointError(
            f"The {cell.name} model blew up with these values. Try a smaller current or a smaller dt."
        )

    out: List[Trace] = []
    if volts is not None:
        names = labels or ([f"variant {i + 1}" for i in range(n)] if n > 1 else [])
        out = [Trace("voltage", volts, every * dt, "mV", list(names)),
               Trace("current", amps, every * dt, cell.current_unit, list(names))]
    return Recording(
        cell.name, duration,
        np.concatenate(times) if times else np.empty(0),
        np.concatenate(ids) if ids else np.empty(0, dtype=int),
        n, out, unit_labels=list(labels or []),
        meta={
            "kind": "cell", "model": cell.id, "preset": preset, "seed": seed, "dt": dt,
            "params": {k: (v if np.ndim(v) else float(v)) for k, v in values.items()},
            "stimulus": {k: getattr(stim, k) for k in ("shape", "start", "stop", "frequency", "width", "noise")},
            "waveform": waveform.name if waveform is not None else None,
            "reference": cell.reference, **({"lost": np.flatnonzero(lost).tolist()} if lost.any() else {}),
            **({"definition": cell.definition.text} if isinstance(cell, CustomModel) else {}),
        },
    )


class LiveCell:
    """A neuron you can keep poking while it runs. Drives the live dashboard."""

    def __init__(self, model: Union[str, CellModel], preset: str = "", seed: int = 1) -> None:
        self.rng = np.random.default_rng(seed)
        self.load(model, preset)

    def load(self, model: Union[str, CellModel], preset: str = "") -> None:
        self.cell = get_model(model) if isinstance(model, str) else model
        self.preset = preset
        self.values: Dict[str, float] = {k: float(v) for k, v in self.cell.resolve(preset).items()}
        self.noise = 0.0
        self.time = 0.0
        self.reset()

    def reset(self) -> None:
        self.orbit: List[tuple[float, float]] = []
        self._p, _ = broadcast(self.values)
        self._state = self.cell.init(self._p, 1)
        self._kick = 0.0
        self._kick_left = 0.0

    def turn(self, name: str, value: float) -> float:
        """Set a knob, kept inside its sensible range. Takes effect at once."""
        spec = self.cell.param(name)
        self.values[name] = float(min(max(value, spec.low), spec.high))
        self._p[name][:] = self.values[name]
        return self.values[name]

    def poke(self, strength: Optional[float] = None, width: float = 3.0) -> None:
        """A brief extra pulse of current, like touching the cell with a probe."""
        spec = self.cell.param("I")
        self._kick = 0.6 * spec.high if strength is None else strength
        self._kick_left = width

    def run(self, ms: float, sample: float = 0.5) -> tuple[np.ndarray, List[float]]:
        """Advance ``ms`` and return sampled voltage plus absolute spike times."""
        dt = self.cell.dt
        steps = max(1, int(round(ms / dt)))
        every = max(1, int(round(sample / dt)))
        out, spikes, peak = [], [], self.cell.v_range[1] - 5.0
        orbit: List[tuple[float, float]] = []
        highest = -np.inf
        for k in range(steps):
            current = self._p["I"].copy()
            if self._kick_left > 0:
                current += self._kick
                self._kick_left -= dt
            if self.noise:
                current += self.noise / np.sqrt(dt) * self.rng.standard_normal(1)
            when = self.cell.advance(self._state, self._p, current, dt)
            if not np.isnan(when[0]):
                spikes.append(self.time + (k + float(when[0])) * dt)
                if self.cell.resets:
                    highest = peak
            highest = max(highest, float(self.cell.voltage(self._state)[0]))
            if (k + 1) % every == 0:
                out.append(highest)
                highest = -np.inf
                slow = self.cell.slow(self._state)
                if slow is not None:
                    orbit.append((float(self.cell.voltage(self._state)[0]), float(slow[0])))
        self.orbit = orbit  # voltage against the slow variable, for a phase portrait
        self.time += steps * dt
        if not np.isfinite(self.cell.voltage(self._state)).all():
            self.reset()
        return np.asarray(out), spikes
