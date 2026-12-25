"""Closed-loop stimulation: a device that listens to a network and answers at the right moment.

The device follows the phase of the rhythm while it happens, as an implant has to: with the past
only. It turns the signal against a clock of its own that runs at the frequency of the rhythm, and
forgets slowly. When the phase passes the target, it gives one pulse. Which phase calms the
rhythm and which one feeds it is found by trying them all.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..analysis import panels
from ..recording import Recording


class PhaseStimulator:
    """Gives a pulse whenever the rhythm of what it hears reaches ``phase`` (radians, 0 is a crest).

    Without a phase, it gives the pulses at the times in ``fixed``: the same device, but deaf.
    """

    def __init__(self, reads: Sequence[str], into: Sequence[str], frequency: float, *, phase: Optional[float] = None, current: float = 300.0, width: float = 2.0,
                 start: float = 300.0, memory: float = 2.5, fixed: Sequence[float] = ()) -> None:
        self.reads, self.into = set(reads), set(into)
        self.frequency, self.phase, self.current, self.width, self.start, self.memory = float(frequency), phase, float(current), float(width), float(start), float(memory)
        self.fixed = sorted(float(t) for t in fixed)
        self.pulses: List[float] = []

    def begin(self, dt: float, steps: int) -> None:
        self.dt, self.pulses = dt, []
        self.turn = np.exp((2j * math.pi * self.frequency / 1000.0 - self.frequency / 1000.0 / self.memory) * dt)
        self.slow = math.exp(-dt * self.frequency / 1000.0 / 4.0)
        self.z, self.level, self.weight, self.usual = 0j, 0.0, 0.0, 0.0
        self.last, self.until, self.before, self.next = -math.inf, -math.inf, 0.0, 0
        self.signal = np.empty(steps)

    def step(self, k: int, heard: float) -> float:
        now = (k + 1) * self.dt
        self.signal[k] = heard
        # The average is told apart from the rhythm by a slower memory, which starts out empty.
        self.level = self.level * self.slow + heard * (1 - self.slow)
        self.weight = self.weight * self.slow + (1 - self.slow)
        self.z = self.z * self.turn + (heard - self.level / self.weight) * self.dt
        size = abs(self.z)
        self.usual += (size - self.usual) * self.dt / 500.0
        fire = False
        if self.phase is None:
            while self.next < len(self.fixed) and self.fixed[self.next] <= now:
                fire, self.next = True, self.next + 1
        elif now >= self.start:
            gap = (np.angle(self.z) - self.phase + math.pi) % (2 * math.pi) - math.pi
            crossed = self.before < 0 <= gap and gap - self.before < math.pi
            self.before = float(gap)
            fire = crossed and now - self.last > 500.0 / self.frequency and size > 0.3 * self.usual
        if fire:
            self.last, self.until = now, now + self.width
            self.pulses.append(now)
        return self.current if now < self.until else 0.0


def rhythm_of(signal: np.ndarray, dt: float, low: float = 4.0, high: float = 120.0) -> Tuple[np.ndarray, np.ndarray, float]:
    """Frequencies, power, and the peak between ``low`` and ``high``."""
    from ..analysis.analyze import windows

    skip = max(1, int(0.5 / dt))
    x = signal[: signal.size // skip * skip].reshape(-1, skip).mean(axis=1)
    freqs, parts = windows(x, dt * skip, min(500.0, x.size * dt * skip / 2))
    power = parts.mean(axis=0)
    band = (freqs >= low) & (freqs <= high)
    return freqs, power, float(freqs[band][int(np.argmax(power[band]))])


def strength(freqs: np.ndarray, power: np.ndarray, frequency: float) -> Tuple[float, float]:
    """The strongest rhythm near a frequency, and where it is now.

    It looks from half to 1.8 times the frequency, because strong pulses do not always calm a rhythm: they can
    replace it by a faster one that follows the pulses, and that must not count as a success.
    """
    best, where = 0.0, frequency
    for f in freqs[(freqs >= 0.5 * frequency) & (freqs <= 1.8 * frequency)]:
        size = float(power[np.abs(freqs - f) <= max(2.0, 0.2 * frequency)].sum() * (freqs[1] - freqs[0]))
        if size > best:
            best, where = size, float(f)
    return best, where


def _try(job: Dict[str, Any]) -> Dict[str, Any]:
    from .circuit import simulate_circuit

    device = PhaseStimulator(**job["device"])
    rec = simulate_circuit(job["spec"], params=job["params"], duration=job["duration"], seed=job["seed"], stimulator=device)
    begin = int(job["device"]["start"] / device.dt)
    freqs, power, _ = rhythm_of(device.signal[begin:], device.dt)
    size = rec.duration - job["device"]["start"]
    rates = {}
    for name, lo, hi in rec.groups:
        mine = (rec.spike_ids >= lo) & (rec.spike_ids < hi) & (rec.spike_times >= job["device"]["start"])
        rates[name] = float(mine.sum() / (hi - lo) / size * 1000.0)
    skip = max(1, int(1.0 / device.dt))
    tail = device.signal[-int(400 / device.dt):]
    return {"power": power, "freqs": freqs, "pulses": device.pulses, "rates": rates, "tail": tail[: tail.size // skip * skip].reshape(-1, skip).mean(axis=1)}


def closed_loop(spec: Mapping[str, Any], *, params: Optional[Mapping[str, float]] = None, reads: Sequence[str] = (), into: Sequence[str] = (), current: float = 0.0, width: float = 2.0,
                phases: int = 8, duration: float = 3000.0, repeats: int = 3, seed: int = 1, progress: Optional[Callable[[float], None]] = None) -> Recording:
    """Try a pulse at every phase of the rhythm, and compare with no pulses and with the same number of deaf ones."""
    from ..language.library import find_model
    from ..together import run_all

    groups = list(spec["groups"])
    for name in [*reads, *into]:
        if name not in groups:
            raise ValueError(f"There is no group called '{name}'. The network has: {', '.join(groups)}")
    reads, into = list(reads) or groups[:1], list(into) or groups[:1]
    if not current:
        rows = spec["groups"][into[0]]
        try:
            top = find_model(rows["neuron"]).param("I").high
        except KeyError:
            top = 500.0
        current = 0.15 * top
    base = {"reads": reads, "into": into, "current": 0.0, "width": width, "start": 400.0, "frequency": 20.0}

    def job(k: int, **device: Any) -> Dict[str, Any]:
        return {"spec": spec, "params": dict(params or {}), "duration": duration + base["start"], "seed": seed + k, "device": {**base, **device}}

    quiet = run_all(_try, [job(k) for k in range(repeats)], (lambda x: progress(0.15 * x)) if progress else None)
    freqs = quiet[0]["freqs"]
    power = np.mean([q["power"] for q in quiet], axis=0)
    band = (freqs >= 4) & (freqs <= 120)
    peak = float(freqs[band][int(np.argmax(power[band]))])
    around = power[(np.abs(freqs - peak) > 0.35 * peak) & band]
    if power[freqs == peak][0] < 3 * np.median(around):
        raise ValueError("This network has no clear rhythm to work on. Try the example 'gamma', or change it until it swings")
    angles = np.arange(phases) * 2 * math.pi / phases - math.pi
    jobs = [job(k, frequency=peak, current=current, phase=float(a)) for a in angles for k in range(repeats)]
    done = run_all(_try, jobs, (lambda x: progress(0.15 + 0.7 * x)) if progress else None)
    by_phase = [done[i * repeats:(i + 1) * repeats] for i in range(phases)]
    before = np.array([strength(freqs, q["power"], peak)[0] for q in quiet])
    after = np.array([[strength(freqs, q["power"], peak)[0] for q in row] for row in by_phase])
    change = 10 * np.log10(after / before.mean())
    mean, error = change.mean(axis=1), change.std(axis=1, ddof=1) / math.sqrt(repeats) if repeats > 1 else np.zeros(phases)
    calm, feed = int(np.argmin(mean)), int(np.argmax(mean))
    count = int(round(np.mean([len(q["pulses"]) for q in by_phase[calm]])))
    rng = np.random.default_rng(seed)
    deaf_jobs = [job(k, frequency=peak, current=current, fixed=np.sort(rng.uniform(base["start"], base["start"] + duration, count)).tolist()) for k in range(max(repeats, 3))]
    deaf = run_all(_try, deaf_jobs, (lambda x: progress(0.85 + 0.15 * x)) if progress else None)
    deaf_change = 10 * np.log10(np.array([strength(freqs, q["power"], peak)[0] for q in deaf]) / before.mean())
    unit = find_model(spec["groups"][into[0]]["neuron"]).param("I").unit if _known(spec["groups"][into[0]]["neuron"]) else ""
    degree = np.degrees(angles)
    sure = mean[calm] + 2 * error[calm] < 0
    said = [f"The network swings at {peak:.0f} Hz. Pulses at {degree[calm]:+.0f} degrees from the crest change that rhythm by {mean[calm]:+.1f} dB, at {degree[feed]:+.0f} degrees by {mean[feed]:+.1f} dB.",
            f"The same number of pulses at random moments changes it by {deaf_change.mean():+.1f} dB." + (" So listening is what makes the difference." if mean[calm] < deaf_change.mean() - 2 * error[calm] - 0.5 else
                                                                                                       " Listening does not help here.")]
    if not sure:
        said.append("No phase calms the rhythm for certain. Try a stronger --current, or more --repeats.")
    pick = [("no stimulation", quiet), (f"closed loop, {degree[calm]:+.0f} degrees", by_phase[calm]), ("random moments", deaf)]
    shown_band = (freqs >= 4) & (freqs <= min(120, 3 * peak))
    loops = np.append(degree, degree[0] + 360)
    shown = [panels.xy("What a pulse does at each phase of the rhythm", [panels.line("closed loop", loops, np.append(mean, mean[0]), style="both", low=np.append(mean - error, (mean - error)[0]), high=np.append(mean + error, (mean + error)[0])),
                                                                         panels.line("random moments", [loops[0], loops[-1]], [deaf_change.mean()] * 2, style="dash", color="soft")],
                       "Phase of the pulse (degrees, 0 is the crest)", "Change of the rhythm (dB)", marks=[{"y": 0.0, "label": "no stimulation"}], note=f"{repeats} networks for each point. The band is one standard error."),
             panels.xy("The rhythm with and without", [panels.line(name, freqs[shown_band], np.mean([q["power"] for q in rows], axis=0)[shown_band]) for name, rows in pick], "Frequency (Hz)", "power", log_y=True),
             panels.xy("What the device hears", [panels.line(name, np.arange(rows[0]["tail"].size), rows[0]["tail"]) for name, rows in pick[:2]], "Time (ms)", "synaptic current",
                       note="The last 400 ms of the first network."),
             panels.table("What it costs", ["", "Pulses per second", *[f"{g} (Hz)" for g in quiet[0]["rates"]]],
                          [[name, float(np.mean([len(q["pulses"]) for q in rows]) / duration * 1000.0), *[float(np.mean([q["rates"][g] for q in rows])) for g in quiet[0]["rates"]]] for name, rows in pick],
                          note="Firing rates show whether the pulses calm the rhythm or simply silence the cells.")]
    return panels.analysis(f"Closed-loop stimulation of {spec.get('name', 'the network')}", said, shown,
                           key=[["Rhythm", peak, "Hz"], ["Best phase", float(degree[calm]), "degrees"], ["Change there", float(mean[calm]), "dB"], ["Random moments", float(deaf_change.mean()), "dB"], ["Pulse", current, unit]],
                           notes=["The device hears the mean synaptic current of the group, which is close to a local field potential. It hears no artefact of its own pulses, which a real one would have to remove."],
                           reference="Cagnan et al. 2017, Brain 140:132-145 (phase-specific stimulation); Rosenblum et al. 2021, Scientific Reports 11:18037 (phase in real time)", tool="stim loop", duration=duration, seed=seed,
                           data={"frequency": peak, "phases": degree, "change": mean, "error": error, "random": deaf_change, "current": current, "best": float(degree[calm])})


def _known(name: str) -> bool:
    from ..language.library import find_model

    try:
        find_model(name)
        return True
    except (KeyError, ValueError):
        return False
