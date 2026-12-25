"""A sparse network of excitatory and inhibitory neurons (Brunel 2000).

Four neurons in five excite, one in five inhibits, and each listens to a random
tenth of the others. Two knobs, the strength of inhibition ``g`` and the drive
from outside ``eta``, are enough to move the network between the states that
real cortex shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..neurons.cells import Param, Preset
from ..recording import Recording, Trace

REFERENCE = "Brunel 2000, J. Computational Neuroscience 8:183-208"

PARAMS: Tuple[Param, ...] = (
    Param("neurons", 2500, 200, 20000, "", "number of neurons"),
    Param("g", 6.0, 0.0, 10.0, "", "inhibition relative to excitation (above 4, inhibition wins)"),
    Param("eta", 2.0, 0.0, 6.0, "", "outside drive relative to what is needed to fire"),
    Param("J", 0.5, 0.05, 2.0, "mV", "kick from one excitatory spike"),
    Param("delay", 1.5, 0.1, 5.0, "ms", "travel time between neurons"),
    Param("tau_m", 20.0, 5.0, 50.0, "ms", "how slowly the membrane leaks"),
    Param("connect", 0.1, 0.01, 0.3, "", "chance that one neuron listens to another"),
)

PRESETS: Tuple[Preset, ...] = (
    Preset("awake", "Asynchronous irregular", "Every neuron fires at random moments, like a waking cortex.",
           {"g": 6.0, "eta": 2.0}),
    Preset("locked", "Synchronous regular", "Too little inhibition: the whole network fires like a metronome.",
           {"g": 3.0, "eta": 2.0}),
    Preset("fast-waves", "Fast oscillation", "Strong drive against strong inhibition: the group hums, each neuron does not.",
           {"g": 6.0, "eta": 4.0, "J": 0.3}),
    Preset("slow-waves", "Slow oscillation", "Weak drive: the network wakes up in waves.",
           {"g": 4.5, "eta": 0.9}),
)


@dataclass(frozen=True)
class Light:
    """Drive one group harder or softer for a while, as optogenetics does.

    ``gain`` multiplies the outside drive: 0 switches it off, 2 doubles it.
    """

    group: str
    start: float
    stop: float
    gain: float


def param(name: str) -> Param:
    for p in PARAMS:
        if p.name == name:
            return p
    raise KeyError(f"The network has no parameter '{name}'. It has: {', '.join(p.name for p in PARAMS)}")


def preset(name: str) -> Preset:
    for p in PRESETS:
        if p.name == name:
            return p
    raise KeyError(f"The network has no preset '{name}'. It has: {', '.join(p.name for p in PRESETS)}")


def resolve(name: str = "", overrides: Optional[Mapping[str, Any]] = None) -> Dict[str, float]:
    values = {p.name: p.default for p in PARAMS}
    if name:
        values.update(preset(name).params)
    for key, value in (overrides or {}).items():
        param(key)
        values[key] = float(value)
    return values


def wire(rng: np.random.Generator, senders: int, listeners: int, each: int):
    """Give every listener ``each`` random inputs. Returns targets sorted by sender."""
    source = rng.integers(0, senders, size=listeners * each)
    target = np.repeat(np.arange(listeners), each)
    order = np.argsort(source, kind="stable")
    start = np.searchsorted(source[order], np.arange(senders + 1))
    return target[order], start


def simulate_network(
    duration: float = 500.0,
    *,
    preset: str = "",
    params: Optional[Mapping[str, Any]] = None,
    seed: int = 1,
    dt: float = 0.1,
    lights: Sequence[Light] = (),
    watch: int = 4,
    progress: Optional[Callable[[float], None]] = None,
) -> Recording:
    """Run the network and return its spikes plus a few membrane voltages."""
    p = resolve(preset, params)
    n = int(p["neurons"])
    if not 50 <= n <= 50_000:
        raise ValueError("the network needs between 50 and 50,000 neurons")
    if not (np.isfinite(duration) and 0 < duration <= 60_000):
        raise ValueError("duration must be between 0 and 60,000 ms")
    if not 0 < p["connect"] <= 1 or p["tau_m"] <= 0 or p["delay"] < 0 or p["g"] < 0 or p["eta"] < 0:
        raise ValueError("connect must be between 0 and 1; tau_m positive; delay, g and eta not negative")
    exc = int(round(0.8 * n))
    inh = n - exc
    in_e, in_i = max(1, round(p["connect"] * exc)), max(1, round(p["connect"] * inh))
    if n * (in_e + in_i) > 60_000_000:
        raise ValueError("that is over 60 million connections. Use fewer neurons or a lower 'connect'")
    theta, reset, t_ref = 20.0, 10.0, 2.0
    rng = np.random.default_rng(seed)
    j = p["J"]
    needed = theta / (j * in_e * p["tau_m"])           # rate per input that just reaches threshold (1/ms)
    expected = p["eta"] * needed * in_e * dt            # outside spikes per neuron per step
    decay = np.exp(-dt / p["tau_m"])
    steps = int(round(duration / dt))
    lag = max(1, int(round(p["delay"] / dt)))
    to_e, at_e = wire(rng, exc, n, in_e)
    to_i, at_i = wire(rng, inh, n, in_i)
    rest_steps = int(round(t_ref / dt))
    pending = np.zeros((lag, n))
    v = rng.uniform(0.0, theta, n)
    pause = np.zeros(n, dtype=int)
    groups = [("excitatory", 0, exc), ("inhibitory", exc, n)]
    bounds = {name: slice(lo, hi) for name, lo, hi in groups}
    bounds["all"] = slice(0, n)
    for light in lights:
        if light.group not in bounds:
            raise ValueError(f"unknown group '{light.group}'. Choose one of: {', '.join(bounds)}")

    watch = min(watch, exc)
    every = max(1, int(round(0.2 / dt)))
    volts = np.empty((watch, (steps + every - 1) // every)) if watch else None
    out_t: List[np.ndarray] = []
    out_i: List[np.ndarray] = []
    for k in range(steps):
        now = k * dt
        gain: Any = 1.0
        for light in lights:
            if light.start <= now < light.stop:
                if np.ndim(gain) == 0:
                    gain = np.ones(n)
                gain[bounds[light.group]] *= light.gain
        slot = k % lag
        arriving = pending[slot].copy()
        pending[slot] = 0.0
        v = v * decay + arriving + j * rng.poisson(expected * gain, n)
        resting = pause > 0
        v[resting] = reset
        pause[resting] -= 1
        fired = np.flatnonzero(v >= theta)
        if volts is not None and k % every == 0:
            volts[:, k // every] = np.where(v[:watch] >= theta, 50.0, v[:watch])
        if fired.size:
            v[fired] = reset
            pause[fired] = rest_steps
            out_t.append(np.full(fired.size, (k + 1) * dt))
            out_i.append(fired)
            split = np.searchsorted(fired, exc)
            for who, targets, at, weight in ((fired[:split], to_e, at_e, j), (fired[split:] - exc, to_i, at_i, -p["g"] * j)):
                if who.size:
                    lengths = at[who + 1] - at[who]
                    offsets = np.repeat(at[who] - np.concatenate([[0], np.cumsum(lengths)[:-1]]), lengths)
                    hit = targets[offsets + np.arange(lengths.sum())]
                    # The slot just emptied comes round again after exactly one delay.
                    pending[slot] += weight * np.bincount(hit, minlength=n)
        if progress is not None and k % 250 == 0:
            progress(k / steps)
    traces = []
    if volts is not None:
        traces.append(Trace("voltage", volts, every * dt, "mV above rest", [f"neuron {i}" for i in range(watch)]))
    return Recording(
        "Cortical network", duration,
        np.concatenate(out_t) if out_t else np.empty(0),
        np.concatenate(out_i) if out_i else np.empty(0, dtype=int), n, traces, groups,
        meta={"kind": "network", "model": "network", "preset": preset, "seed": seed, "dt": dt, "params": p,
              "lights": [vars(light) for light in lights], "reference": REFERENCE},
    )
