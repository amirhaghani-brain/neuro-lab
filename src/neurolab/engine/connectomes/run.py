"""Let a wiring diagram run: drive some of its neurons and see who answers.

Two published ways, because brains differ:

``spikes``  Every neuron adds up its input and fires, all with the same few numbers.
            Shiu et al. 2024, Nature 634:210-219, doi:10.1038/s41586-024-07763-9, for the whole brain of the fly.

                dv/dt = (g - v) / 20 ms        dg/dt = -g / 5 ms
                a spike when v is 7 mV above rest, then v = g = 0 for 2.2 ms
                1.8 ms after a spike, g of each listener changes by 0.275 mV for every synapse

            What arrives while a neuron rests is lost. Driven neurons get random kicks of 250 synapses each.

``graded``  Neurons without spikes, as in the worm: a neuron sends the more, the higher its voltage.
            Kunert, Shlizerman and Kutz 2014, Phys. Rev. E 89:052805, doi:10.1103/PhysRevE.89.052805.

                C dV/dt = -Gleak (V - rest) - sum of Ggap (V - Vj) - sum of Gsyn sj (V - Ej) + I
                ds/dt = rise * (1 - s) / (1 + exp(-slope (V - Vhalf))) - fall * s

            Vhalf is the voltage at which each neuron would settle if all synapses stayed half as open as they can be.
            The authors work it out with the current switched on, and their network swings only because of that
            (``follow``). With Vhalf held where it is at rest, the same network settles down and never swings.

Both leave out most of what is known about single neurons. They ask what the wiring alone can explain.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Deque, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from ..recording import Recording, Trace
from .diagram import Connectome, Who, _some

SPIKES, GRADED = "spikes", "graded"
SECTIONS = 0.3            # synapses for each section of the electron microscope


@dataclass(frozen=True)
class Spiking:
    """The numbers of Shiu et al. 2024. Times in ms, voltages in mV above rest."""

    membrane: float = 20.0
    fade: float = 5.0
    level: float = 7.0
    pause: float = 2.2
    delay: float = 1.8
    synapse: float = 0.275
    kick: float = 250.0            # synapses that one random kick is worth
    step: float = 0.1


@dataclass(frozen=True)
class Graded:
    """The numbers of Kunert et al. 2014, for a diagram that counts synapses. pS, pF, mV and ms."""

    leak: float = 10.0
    capacity: float = 1.0
    rest: float = -35.0
    junction: float = 100.0        # of one gap junction
    synapse: float = 100.0         # of one synapse, wide open
    exciting: float = 0.0
    calming: float = -45.0
    rise: float = 0.001            # per ms: how fast a synapse opens and closes
    fall: float = 0.005
    slope: float = 0.125           # per mV
    follow: bool = True            # the half-way voltage moves with the current, as published
    step: float = 0.1


@dataclass
class Answer:
    """What a wiring diagram did."""

    connectome: Connectome
    how: str
    ms: float
    drive: List[Tuple[str, np.ndarray, float]]
    silent: np.ndarray
    rate: np.ndarray                               # spikes per second (spikes), or the largest change of the voltage in mV (graded)
    spread: np.ndarray                             # between the trials (spikes), or how much the voltage swings in the second half (graded)
    trials: int
    numbers: Any
    spikes: List[Tuple[np.ndarray, np.ndarray]] = field(default_factory=list)      # for each trial: when, and which neuron
    volts: Optional[np.ndarray] = None
    seed: int = 1
    silenced: str = ""                             # the silent neurons as somebody named them
    until: Optional[float] = None

    @property
    def unit(self) -> str:
        return "Hz" if self.how == SPIKES else "mV"

    @property
    def driven(self) -> np.ndarray:
        return np.unique(np.concatenate([w for _, w, _ in self.drive])) if self.drive else np.zeros(0, dtype=np.int64)

    def responders(self, most: int = 0, driven: bool = False) -> np.ndarray:
        """Who answers, the strongest first. The neurons that were driven are left out."""
        size = np.abs(self.rate)
        those = np.flatnonzero(size > (0 if self.how == SPIKES else 0.5))
        if not driven:
            those = np.setdiff1d(those, self.driven)
        those = those[np.argsort(-size[those], kind="stable")]
        return those[:most] if most else those

    def table(self, who: Optional[Who] = None, most: int = 30) -> List[Dict[str, Any]]:
        those = self.responders(most) if who is None else self.connectome.find(who)
        rows = self.connectome.told(those)
        for row in rows:
            row.update(rate=float(self.rate[row["at"]]), spread=float(self.spread[row["at"]]))
        return rows

    def recording(self) -> Recording:
        """The first trial as a recording of the neurons that took part, for all other tools."""
        c = self.connectome
        told = {"kind": "connectome", "how": self.how, "connectome": c.name, "neurons": len(c), "connections": int(c.chemical.size + c.electrical.size), "source": c.source,
                "drive": [{"who": name, "neurons": int(w.size), "at": float(x), "unit": self.unit if self.how == SPIKES else "pA"} for name, w, x in self.drive],
                "silent": self.silenced, "until": self.until, "dt": self.numbers.step, "trials": self.trials, "seed": self.seed, "numbers": dict(vars(self.numbers)), "changes": list(c.notes),
                "answers": [{k: r[k] for k in ("id", "name", "type", "class", "rate", "spread") if k in r} for r in self.table(most=100)], "active": int(self.responders(driven=True).size)}
        more = {"rate": self.rate.astype(np.float32), "spread": self.spread.astype(np.float32), "driven": self.driven.astype(np.int32), "silent": self.silent.astype(np.int32)}
        if self.how == SPIKES:
            when, which = self.spikes[0]
            took = np.unique(which)
            names, groups = _lined(c, took)
            at = np.searchsorted(took, which)
            return Recording(f"{c.name}: {self.title}", self.ms, when, at, int(took.size), [], groups, names, meta={**told, "cells": [str(i) for i in c.ids[took[:5000]]]},
                             arrays={**more, "cells": took.astype(np.int32)})
        shown = np.unique(np.r_[self.driven[:6], self.responders(24)])
        assert self.volts is not None
        trace = Trace("voltage", self.volts[shown], self.ms / self.volts.shape[1], "mV", c.names(shown))
        every = max(1, int(np.ceil(self.volts.shape[1] / (1000 if len(c) <= 600 else 300))))
        return Recording(f"{c.name}: {self.title}", self.ms, np.empty(0), np.empty(0, dtype=int), 0, [trace], meta=told, arrays={**more, "volts": self.volts[:, ::every].astype(np.float32)})

    @property
    def title(self) -> str:
        said = " and ".join(called(self.connectome, name, w) for name, w, _ in self.drive[:3]) or "nothing driven"
        return said + (f", without {_some(self.connectome, self.silent)}" if self.silent.size else "")


def _words(c: Connectome, given: Any, who: np.ndarray) -> str:
    """A selection as a text that finds the same neurons again."""
    if isinstance(given, str):
        return given
    short = _some(c, who)
    return short if short in c.sets or who.size == len(c) else ", ".join(str(i) for i in c.ids[who]) if who.size <= 3000 else short


def called(c: Connectome, text: str, who: np.ndarray) -> str:
    """The same for people: short."""
    return text if len(text) <= 40 and not text.replace(",", "").replace(" ", "").isdigit() else _some(c, who)


def _lined(c: Connectome, took: np.ndarray) -> Tuple[List[str], List[Tuple[str, int, int]]]:
    """Names, and stretches of neurons of one class. The neurons are in the order of the diagram, so classes stay together."""
    names = c.names(took)
    sort = c.labels[c.groups][took] if c.groups != "name" else [""] * took.size
    groups: List[Tuple[str, int, int]] = []
    for k, word in enumerate(sort):
        word = word or "other"
        if groups and groups[-1][0] == word:
            groups[-1] = (word, groups[-1][1], k + 1)
        else:
            groups.append((word, k, k + 1))
    if len({g[0] for g in groups}) != len(groups) or len(groups) > 24:
        groups = [("neurons", 0, len(names))] if names else []
    return names, groups


Drive = Union[Mapping[Any, float], Sequence[Tuple[Any, float]]]


def let_run(c: Connectome, drive: Drive, *, silent: Who = "", ms: float = 1000.0, trials: int = 5, seed: int = 1, how: str = "", until: Optional[float] = None,
            numbers: Any = None, progress: Optional[Callable[[float], None]] = None) -> Answer:
    """Drive neurons and see who answers.

    ``drive`` says who and how strongly, such as ``{"sugar-shiu": 100}``: random spikes per second for ``spikes``,
    a steady current in pA for ``graded``. ``silent`` neurons send nothing. ``until`` ends the drive early.
    """
    how = how or best_way(c)
    if how not in (SPIKES, GRADED):
        raise ValueError("a wiring diagram runs with spikes or graded")
    if not (np.isfinite(ms) and 0 < ms <= 60_000):
        raise ValueError("the time has to be between 0 and 60 seconds")
    rows = [(_words(c, k, c.find(k)), c.find(k), float(x)) for k, x in (drive.items() if isinstance(drive, Mapping) else drive)]
    if any(not np.isfinite(x) or (how == SPIKES and not 0 <= x <= 10_000) for _, _, x in rows):
        raise ValueError("a rate goes from 0 to 10,000 Hz" if how == SPIKES else "the current has to be a number")
    quiet = np.zeros(0, dtype=np.int64) if isinstance(silent, str) and not silent.strip() else c.find(silent)
    silenced = _words(c, silent, quiet) if quiet.size else ""
    if how == GRADED:
        if numbers is None:
            numbers = Graded(synapse=100.0 * SECTIONS, junction=100.0 * SECTIONS) if c.counted == "sections" else Graded()
        volts, top, swing = _graded(c, rows, quiet, float(ms), numbers, until, progress)
        return Answer(c, how, float(ms), rows, quiet, top, swing, 1, numbers, volts=volts, seed=seed, silenced=silenced, until=until)
    if not 1 <= trials <= 200:
        raise ValueError("choose 1 to 200 trials")
    numbers = numbers or Spiking()
    ready = _ready(c, quiet)
    counts, spikes = np.zeros((trials, len(c)), dtype=np.int32), []
    for k in range(trials):
        when, which = _spiking(c, ready, rows, float(ms), numbers, until, np.random.default_rng([seed, k]),
                               progress and (lambda part, k=k: progress((k + part) / trials)))
        counts[k] = np.bincount(which, minlength=len(c))
        spikes.append((when, which) if k < 3 else (np.zeros(0), np.zeros(0, dtype=int)))
    rate = counts * 1000.0 / ms
    return Answer(c, how, float(ms), rows, quiet, rate.mean(0), rate.std(0, ddof=1) if trials > 1 else np.zeros(len(c)), trials, numbers, spikes, seed=seed, silenced=silenced, until=until)


def best_way(c: Connectome) -> str:
    """Graded for diagrams with gap junctions, such as those of the worm, and spikes for all others."""
    return GRADED if c.electrical.size and len(c) <= 3000 else SPIKES


def _ready(c: Connectome, quiet: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Where the connections of every sender begin, and what one of its synapses does."""
    first = np.searchsorted(c.chemical.pre, np.arange(len(c) + 1))
    sign = np.where(c.sign == 0, 1, c.sign).astype(float)   # nobody knows: counted as exciting, as Shiu et al. do
    sign[quiet] = 0.0
    return first, sign


def _spiking(c: Connectome, ready: Tuple[np.ndarray, np.ndarray], drive: List[Tuple[str, np.ndarray, float]], ms: float, p: Spiking, until: Optional[float],
             rng: np.random.Generator, progress: Any, given: Optional[Sequence[Tuple[int, float]]] = None) -> Tuple[np.ndarray, np.ndarray]:
    """One trial. Only neurons that something ever reached are worked on, which makes a whole brain fit into a second or two.

    The order within a step is that of the published program: equations, level, arriving spikes, random kicks, reset.
    ``given`` replaces the random kicks by a list of (neuron, time), for comparisons.
    """
    n = len(c)
    first, sign = ready
    post, count = c.chemical.post, c.chemical.count
    steps, dt = int(round(ms / p.step)), p.step
    late, rest = max(1, int(round(p.delay / dt))), int(round(p.pause / dt))
    fade, slow = np.exp(-dt / p.membrane), np.exp(-dt / p.fade)
    gain = p.fade / (p.membrane - p.fade) * (fade - slow) if p.membrane != p.fade else dt / p.membrane * fade
    end = steps if until is None else int(round(until / dt))

    slot = np.full(n, -1, dtype=np.int32)                   # neuron -> its place among those that are awake
    who = np.empty(n, dtype=np.int64)
    v, g, some = np.zeros(n), np.zeros(n), np.empty(n)
    awake = 0

    def wake(new: np.ndarray) -> None:
        nonlocal awake
        slot[new] = np.arange(awake, awake + new.size)
        who[awake:awake + new.size] = new
        awake += new.size

    chance: Dict[int, float] = {}
    for _, those, hz in drive:
        for i in those:
            chance[int(i)] = 1 - (1 - chance.get(int(i), 0.0)) * np.exp(-hz * dt / 1000.0)
    driven = np.array(sorted(chance), dtype=np.int64)
    share = np.array([chance[int(i)] for i in driven])
    wake(driven)
    # Every kick of the whole trial at once: when, and which of the driven neurons.
    if given is None:
        hits = rng.random((min(end, steps), driven.size)) < share if driven.size * steps < 50_000_000 else None
    else:
        hits = np.zeros((steps, driven.size), dtype=bool)
        for i, t in given:
            hits[int(round(t / dt)), int(np.searchsorted(driven, i))] = True
    tireless = driven.size                                  # the driven neurons have no pause, and take the first places
    sent: Deque[np.ndarray] = deque([np.zeros(0, dtype=np.int64)] * late, maxlen=late)
    pausing: Deque[np.ndarray] = deque([np.zeros(0, dtype=np.int64)] * max(rest - 1, 1), maxlen=max(rest - 1, 1))
    resting = 0
    times, cells = [], []
    for t in range(steps):
        a, b = v[:awake], g[:awake]
        np.multiply(b, gain, out=some[:awake])
        a *= fade
        a += some[:awake]
        b *= slow
        fired = np.flatnonzero(a > p.level)
        for cell in sent[0]:
            s, e = first[cell], first[cell + 1]
            if s == e or not sign[cell]:
                continue
            to = slot[post[s:e]]
            new = to < 0
            if new.any():
                wake(post[s:e][new].astype(np.int64))
                to = slot[post[s:e]]
            g[to] += count[s:e] * (sign[cell] * p.synapse)
        if resting and rest > 1:
            for still in pausing:                           # whatever reached a neuron in its pause is lost
                if still.size:
                    v[still] = g[still] = 0.0
        if t < end:
            hit = np.flatnonzero(hits[t]) if hits is not None and t < len(hits) else np.flatnonzero(rng.random(driven.size) < share)
            if hit.size:
                v[hit] += p.kick * p.synapse
        resting -= pausing[0].size
        pausing.append(fired[fired >= tireless])
        resting += pausing[-1].size
        if fired.size:
            v[fired] = g[fired] = 0.0
            cell = who[fired]
            sent.append(cell)
            times.append(np.full(cell.size, t * dt))
            cells.append(cell)
        else:
            sent.append(fired)
        if progress and t % 500 == 0:
            progress(t / steps)
    return (np.concatenate(times), np.concatenate(cells)) if times else (np.zeros(0), np.zeros(0, dtype=np.int64))


def _graded(c: Connectome, drive: List[Tuple[str, np.ndarray, float]], quiet: np.ndarray, ms: float, p: Graded, until: Optional[float],
            progress: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Voltages above rest over time, the largest change of every neuron, and how much it swings in the second half.

    Each step looks at where every voltage is heading and goes there at its own speed, twice: a neuron with
    thousands of synapses is far too fast for ordinary steps.
    """
    n = len(c)
    if n > 3000:
        raise ValueError(f"the graded way is made for up to 3,000 neurons, and {c.name} has {n:,}. Cut out a circuit first, or let it run with spikes")
    x, y = c.chemical, c.electrical
    synapse, junction = np.zeros((n, n)), np.zeros((n, n))      # [listener, sender], in nS
    synapse[x.post, x.pre] = x.count * p.synapse / 1000.0
    junction[y.pre, y.post] = y.count * p.junction / 1000.0
    junction += junction.T
    synapse[:, quiet] = junction[:, quiet] = 0.0
    junction[quiet] = 0.0
    pull = synapse * np.where(c.sign < 0, p.calming, p.exciting)
    leak, capacity = p.leak / 1000.0, p.capacity                # nS and pF: nS / pF is per ms
    fixed = leak + junction.sum(1)
    half = p.rise / 2 / (p.rise / 2 + p.fall)                    # how open synapses are at rest
    push = np.zeros(n)
    for _, who, amount in drive:
        push[who] += amount                                     # pA; pA / nS is mV
    whole, base = np.diag(fixed + synapse.sum(1) * half) - junction, leak * p.rest + pull.sum(1) * half
    rest = np.linalg.solve(whole, base)
    middle = np.linalg.solve(whole, base + push) if p.follow else rest
    steps, dt = int(round(ms / p.step)), p.step
    every = max(1, int(round(ms / 1000 / dt)))
    end = steps if until is None else int(round(until / dt))
    v, s = rest.copy(), np.full(n, half)
    volts = np.empty((n, (steps + every - 1) // every))

    def ahead(v0: np.ndarray, s0: np.ndarray, v1: np.ndarray, s1: np.ndarray, now: np.ndarray, mid: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """One step from (v0, s0), with the surroundings as they are at (v1, s1)."""
        whole = fixed + synapse @ s1
        goal = (leak * p.rest + junction @ v1 + pull @ s1 + now) / whole
        opening = p.rise / (1.0 + np.exp(np.clip(-p.slope * (v1 - mid), -60, 60)))
        speed = opening + p.fall
        return goal + (v0 - goal) * np.exp(-whole * dt / capacity), opening / speed + (s0 - opening / speed) * np.exp(-speed * dt)

    none = np.zeros(n)
    for k in range(steps):
        if k % every == 0:
            volts[:, k // every] = v - rest
        now, mid = (push, middle) if k < end else (none, rest)
        v1, s1 = ahead(v, s, v, s, now, mid)
        v, s = ahead(v, s, (v + v1) / 2, (s + s1) / 2, now, mid)
        if progress and k % 500 == 0:
            progress(k / steps)
    if not np.isfinite(v).all():
        raise FloatingPointError("The voltages ran off to infinity. Try a weaker current.")
    top = volts[np.arange(n), np.abs(volts).argmax(1)]
    return volts, top, volts[:, volts.shape[1] // 2:].std(1)


__all__ = ["Answer", "GRADED", "Graded", "SPIKES", "Spiking", "best_way", "let_run", "replace"]
