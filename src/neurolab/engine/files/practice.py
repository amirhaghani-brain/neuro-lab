"""Recordings to practise on, made here, with the true answer known.

A tool that is right about these may still be wrong about a real one. A tool that is wrong
about these needs no further test.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Tuple

import numpy as np

from ..language.formula import closest
from ..recording import Recording, Trace


def tetrode(neurons: int = 6, seconds: float = 60.0, channels: int = 4, *, noise: float = 12.0, rate: float = 24_000.0, seed: int = 1) -> Recording:
    """A tetrode in simulated tissue. Which neuron fired when is kept in ``meta["truth"]``, to test a sorter with."""
    if not 1 <= neurons <= 40 or not 1 <= channels <= 64 or not 1 <= seconds <= 1800:
        raise ValueError("Use 1 to 40 neurons, 1 to 64 channels and up to 1800 seconds")
    rng = np.random.default_rng(seed)
    dt, count = 1000.0 / rate, int(seconds * rate)
    side = math.ceil(math.sqrt(channels))
    wires = np.array([[(k % side) * 25.0, (k // side) * 25.0, 0.0] for k in range(channels)])
    wires -= wires.mean(axis=0)
    # Noise: the hum of far neurons, partly shared between the wires, with more power at low frequencies.
    f = np.fft.rfftfreq(count, dt / 1000.0)
    color = 1.0 / np.sqrt(1.0 + (f / 1500.0) ** 2) + 3.0 * np.exp(-f / 60.0)
    hum = np.array([np.fft.irfft(np.fft.rfft(rng.standard_normal(count)) * color, count) for _ in range(channels + 1)])
    signal = 0.85 * hum[:channels] + 0.5 * hum[channels]
    band = (f > 300) & (f < 6000)
    signal *= noise / math.sqrt(float((np.abs(np.fft.rfft(signal[0])[band]) ** 2).sum() * 2) / count ** 2)
    clock = np.arange(-int(1.0 / dt), int(2.0 / dt) + 1) * dt
    times: List[np.ndarray] = []
    ids: List[np.ndarray] = []
    for k in range(neurons):
        thin = rng.random() < 0.3  # inhibiting cells often have narrow spikes
        dip, hump, late = (rng.uniform(0.07, 0.10), rng.uniform(0.12, 0.18), rng.uniform(0.28, 0.38)) if thin else (rng.uniform(0.11, 0.17), rng.uniform(0.22, 0.38), rng.uniform(0.50, 0.80))
        far = rng.uniform(20.0, 55.0)
        angle, tilt = rng.uniform(0, 2 * math.pi), rng.uniform(-0.6, 0.6)
        place = far * np.array([math.cos(angle) * math.cos(tilt), math.sin(angle) * math.cos(tilt), abs(math.sin(tilt)) + 0.2])
        size = rng.uniform(5000, 9000) / (np.linalg.norm(wires - place, axis=1) + 12.0) ** rng.uniform(1.0, 1.15)
        mean_rate = rng.uniform(8, 25) if thin else rng.uniform(1.5, 10)
        gaps = 2.0 + rng.gamma(rng.uniform(0.8, 2.0), 1.0, int(seconds * mean_rate * 2 + 50))
        gaps = 2.0 + (gaps - 2.0) * max(1.0, 1000.0 / mean_rate - 2.0) / (gaps - 2.0).mean()
        t = np.cumsum(gaps)
        t = t[(t > 5) & (t < seconds * 1000.0 - 5)]
        gap = np.diff(t, prepend=-1e9)
        tired = 1.0 - 0.25 * np.exp(-gap / 15.0)  # a spike right after another one is smaller
        amps = tired * rng.normal(1.0, 0.04, t.size)
        for c in range(channels):
            lag = 0.02 * np.linalg.norm(wires[c] - place) / 25.0
            for a, when in zip(amps, t):
                at = int(when / dt)
                q = clock + (at * dt - when) - lag
                shape = -np.exp(-0.5 * (q / dip) ** 2) + 0.38 * np.exp(-0.5 * ((q - late) / hump) ** 2) + 0.10 * np.exp(-0.5 * ((q + 0.28) / 0.12) ** 2)
                lo = at + int(round(clock[0] / dt))
                if lo >= 0 and lo + clock.size <= count:
                    signal[c, lo:lo + clock.size] += a * size[c] * shape
        times.append(t)
        ids.append(np.full(t.size, k))
    all_t, all_i = np.concatenate(times), np.concatenate(ids)
    order = np.argsort(all_t)
    rec = Recording(f"practice tetrode, {neurons} neurons" if channels == 4 else f"practice probe, {neurons} neurons", seconds * 1000.0, np.empty(0), np.empty(0, dtype=int), 0,
                    [Trace("extracellular", signal.astype(np.float32).astype(float), dt, "uV", [f"wire {c + 1}" for c in range(channels)])])
    rec.meta.update(kind="file", seed=seed, truth={"times": all_t[order].round(3).tolist(), "ids": all_i[order].tolist()}, notes=["Simulated. The true spikes are stored beside the signal."])
    return rec


def arm(neurons: int = 40, reaches: int = 120, *, seed: int = 1) -> Recording:
    """A simulated piece of motor cortex while a hand reaches to eight targets.

    Each neuron likes one direction and fires most when the hand goes there (Georgopoulos et al. 1982), about 100 ms ahead of it.
    """
    rng = np.random.default_rng(seed)
    dt = 10.0
    names = ["right", "up right", "up", "up left", "left", "down left", "down", "down right"]
    each, pause = 800.0, 600.0
    total = reaches * (each + pause) + 1000.0
    clock = np.arange(0, total, dt)
    speed = np.zeros((2, clock.size))
    events = []
    order = np.concatenate([rng.permutation(8) for _ in range(math.ceil(reaches / 8))])[:reaches]
    for k, target in enumerate(order):
        start = 500.0 + k * (each + pause) + rng.uniform(0, 200)
        angle = target * math.pi / 4 + rng.normal(0, 0.12)
        last = each * rng.uniform(0.75, 1.0)
        phase = (clock - start) / last
        bell = np.where((phase > 0) & (phase < 1), 30 * phase ** 2 * (1 - phase) ** 2, 0.0) * 10.0 * rng.uniform(0.8, 1.2) / (last / 1000.0)  # minimum jerk, 10 cm
        bend = rng.normal(0, 0.25) * np.sin(np.pi * np.clip(phase, 0, 1))
        speed += bell * np.stack([np.cos(angle + bend), np.sin(angle + bend)])  # cm/s
        events.append([start - 100.0, last, names[target]])
    base, depth = rng.uniform(4, 25, neurons), rng.uniform(0.15, 1.1, neurons)
    likes = rng.uniform(0, 2 * math.pi, neurons)
    lead = rng.normal(100, 30, neurons)
    times, ids = [], []
    drift = np.exp(np.cumsum(rng.normal(0, 0.0012, (neurons, clock.size)), axis=1))
    for k in range(neurons):
        early = np.roll(speed, -int(round(lead[k] / dt)), axis=1)
        toward = early[0] * math.cos(likes[k]) + early[1] * math.sin(likes[k])
        rate = np.maximum(0.0, base[k] * drift[k] + depth[k] * toward + 0.12 * depth[k] * np.hypot(*early))
        count = rng.poisson(rate * dt / 1000.0)
        t = np.sort(np.repeat(clock, count) + rng.uniform(0, dt, int(count.sum())))
        t = t[np.diff(t, prepend=-np.inf) > 2.0]  # nothing fires twice within 2 ms
        times.append(t)
        ids.append(np.full(t.size, k))
    t, i = np.concatenate(times), np.concatenate(ids)
    by = np.argsort(t, kind="stable")
    rec = Recording("practice arm", total, t[by], i[by], neurons, [Trace("movement", speed, dt, "cm/s", ["hand, sideways", "hand, forward"])],
                    [("motor cortex", 0, neurons)])
    rec.meta.update(kind="file", seed=seed, events=events, notes=["Simulated: 40 neurons that each like one direction, with changing rates. Real motor cortex is messier."
                                                                   if neurons == 40 else "Simulated neurons that each like one direction."])
    return rec


def links(neurons: int = 12, seconds: float = 300.0, *, seed: int = 3) -> Recording:
    """Neurons that swing up and down together, and only two true links: 0 excites 1, and 2 silences 3."""
    if neurons < 4:
        raise ValueError("Use at least 4 neurons")
    rng = np.random.default_rng(seed)
    t = np.arange(0, seconds * 1000.0, 0.5)
    swing = 1 + 0.6 * np.sin(2 * np.pi * t / 700 + 0.3)
    trains = [t[rng.random(t.size) < 0.006 * swing] + rng.uniform(0, 0.5) for _ in range(neurons)]
    first, second, third = trains[0], trains[2], trains[3]
    caused = first[rng.random(first.size) < 0.08]
    trains[1] = np.sort(np.concatenate([trains[1], caused + 2.5 + rng.normal(0, 0.3, caused.size)]))
    before = np.searchsorted(second, third) - 1
    since = np.where(before >= 0, third - second[np.maximum(before, 0)], np.inf)
    trains[3] = third[~((since > 0.8) & (since < 5) & (rng.random(third.size) < 0.7))]
    times, ids = np.concatenate(trains), np.concatenate([np.full(q.size, k) for k, q in enumerate(trains)])
    by = np.argsort(times, kind="stable")
    rec = Recording("practice links", seconds * 1000.0, times[by], ids[by], neurons)
    rec.meta.update(kind="file", seed=seed, notes=["Simulated. Neuron 0 excites neuron 1 after 2.5 ms, and neuron 2 silences neuron 3. All others only share a slow swing."])
    return rec


PRACTICE: Dict[str, Tuple[str, str, Callable[..., Recording]]] = {
    "tetrode": ("Four wires near six neurons, with noise", "lab sort practice/tetrode", tetrode),
    "links": ("Twelve neurons, two true links between them", "lab analyze pairs practice/links", links),
    "arm": ("Forty motor neurons while a hand reaches to eight targets", "lab decode practice/arm", arm),
}


def is_practice(text: Any) -> bool:
    return str(text).lower().startswith("practice/")


def practice(text: str) -> Recording:
    """``practice/tetrode``, or ``practice/tetrode:10`` for ten neurons, or ``practice/tetrode:10:2`` for another random seed."""
    name, *numbers = text.lower().partition("/")[2].split(":")
    if name not in PRACTICE:
        raise ValueError(f"There is no practice recording called '{name}'.{closest(name, list(PRACTICE))} There is: {', '.join(f'practice/{n}' for n in PRACTICE)}")
    try:
        neurons, seed = [*[int(n) for n in numbers], *[0, 0][len(numbers):]]
    except ValueError:
        raise ValueError(f"'{text}' should look like practice/{name} or practice/{name}:10 for ten neurons") from None
    more: Dict[str, Any] = {**({"neurons": neurons} if neurons else {}), **({"seed": seed} if seed else {})}
    rec = PRACTICE[name][2](**more)
    rec.name = text
    return rec
