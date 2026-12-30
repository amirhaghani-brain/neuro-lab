"""Can this result be trusted?

Four questions, each answered by running something rather than by opinion:

* :func:`verify`        Does the engine agree with known theory?
* :func:`check_run`     Does this simulation survive a finer time step and a new seed?
* :func:`check_data`    Is this recording clean enough to draw conclusions from?
* :func:`check_fit`     Which values of a fitted neuron does the recording really pin down?
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, Iterator, List, Optional

import numpy as np

from ..neurons.cells import get_model
from .measure import dominant_frequency, intervals, measure, measure_train, population
from ..recording import Recording, Trace
from ..neurons.simulate import Stimulus, simulate


@dataclass(frozen=True)
class Check:
    """One question, its answer, and what the answer rests on."""

    name: str
    ok: bool
    detail: str
    basis: str = ""
    level: str = ""  # "warn" softens a failed check

    @property
    def mark(self) -> str:
        return "pass" if self.ok else (self.level or "fail")

    @property
    def row(self) -> Dict[str, str]:
        """The way a check is saved and printed as JSON."""
        return {"name": self.name, "result": self.mark, "detail": self.detail}


# -- the engine against theory ---------------------------------------------------


def _close(name: str, got: float, want: float, within: float, unit: str, basis: str) -> Check:
    off = abs(got / want - 1.0)
    return Check(name, off <= within, f"{got:.4g} {unit}, expected {want:.4g} {unit} (off by {off:.2%})", basis)


def lif_interval(current: float, tau: float = 10.0, resistance: float = 0.1, rest: float = -70.0,
                 reset: float = -65.0, threshold: float = -50.0, pause: float = 0.0) -> float:
    """Exact time between spikes of a leaky integrate-and-fire neuron, in ms."""
    goal = rest + resistance * current
    if goal <= threshold:
        return math.inf
    return pause + tau * math.log((goal - reset) / (goal - threshold))


def lif_noisy_rate(mean: float, sigma: float, tau: float, threshold: float, reset: float, pause: float) -> float:
    """Siegert's formula: mean rate in Hz of an integrate-and-fire neuron in white noise."""
    x = np.linspace((reset - mean) / sigma, (threshold - mean) / sigma, 20001)
    y = np.array([math.exp(u * u) * math.erfc(-u) for u in x])
    area = float(((y[1:] + y[:-1]) / 2).sum() * (x[1] - x[0]))
    return 1000.0 / (pause + tau * math.sqrt(math.pi) * area)


def _lif_curve() -> Check:
    amps = [210.0, 250.0, 300.0, 400.0, 600.0]
    rec = simulate("lif", 3000, params={"I": amps}, traces=False)
    worst = max(abs(float(np.diff(t).mean()) / lif_interval(i) - 1.0) for t, i in zip(rec.trains(), amps))
    return Check("Firing rate against input", worst < 1e-3,
                 f"largest error {worst:.1e} over {len(amps)} currents", "Exact solution of the equation")


def _lif_charging() -> Check:
    rec = simulate("lif", 60, params={"I": 100.0})
    v = rec.trace("voltage")
    worst = float(np.abs(v.data[0] - (-60.0 - 10.0 * np.exp(-v.times / 10.0))).max())
    return Check("Membrane charging curve", worst < 1e-6, f"largest error {worst:.1e} mV", "Exact solution of the equation")


def _lif_noise() -> Check:
    count, noise = 500, 100.0
    dt = 0.05
    rec = simulate("lif", 1200, params={"I": np.full(count, 180.0), "t_ref": 2.0}, dt=dt, seed=3, traces=False,
                   stimulus=Stimulus("noise", noise=noise))
    got = 1000.0 * float((rec.spike_times > 200).sum()) / count / 1000.0
    sigma = 0.1 * noise / math.sqrt(10.0) * 1.0
    # A simulation looks for the threshold only once per step, which acts like a
    # slightly higher threshold (Broadie, Glasserman & Kou 1997).
    shift = 0.5826 * sigma * math.sqrt(dt / 10.0)
    want = lif_noisy_rate(-52.0, sigma, 10.0, -50.0 + shift, -65.0 + shift, 2.0)
    return _close("Firing rate in noise", got, want, 0.03, "Hz", "Siegert 1951, first-passage theory")


def _hh_rate() -> Check:
    rec = simulate("hh", 250, params={"I": 10.0}, traces=False)
    gap = float(np.diff(rec.spike_times)[-3:].mean())
    return _close("Hodgkin-Huxley rhythm", gap, 14.638, 0.005, "ms between spikes",
                  "NEURON 9 with a 0.005 ms step, same input")


def _hh_block() -> Check:
    on = simulate("hh", 60, params={"I": 20.0}, traces=False).spike_times.size
    off = simulate("hh", 60, params={"I": 20.0, "g_Na": 0.0}, traces=False).spike_times.size
    return Check("Blocking sodium stops spikes", on > 2 and off == 0, f"{on} spikes before, {off} after",
                 "Hodgkin & Huxley 1952")


def _patterns() -> Check:
    want = {("izhikevich", "regular"): "adapting", ("izhikevich", "chattering"): "bursting",
            ("izhikevich", "intrinsic-burst"): "initial burst", ("adex", "tonic"): "tonic",
            ("adex", "adapting"): "adapting", ("adex", "initial-burst"): "initial burst",
            ("adex", "bursting"): "bursting", ("adex", "accelerating"): "accelerating",
            ("adex", "irregular"): "irregular"}
    wrong = []
    for (model, preset), pattern in want.items():
        rec = simulate(model, 1000, preset=preset, traces=False)
        got = measure_train(rec.spike_times, 1000)["pattern"]
        if got != pattern:
            wrong.append(f"{model} {preset} was {got}")
    return Check("Named firing patterns", not wrong, "; ".join(wrong) or f"all {len(want)} appear as published",
                 "Izhikevich 2003; Naud et al. 2008")


def _network() -> Check:
    from ..networks.network import simulate_network
    awake = population(simulate_network(350, preset="awake", params={"neurons": 1500}))
    locked = population(simulate_network(200, preset="locked", params={"neurons": 2000}))
    ok = awake["isi_cv"] > 0.7 and locked["isi_cv"] < 0.15
    return Check("Network states", ok,
                 f"irregularity {awake['isi_cv']:.2f} when awake, {locked['isi_cv']:.2f} when locked", "Brunel 2000")


def _brain() -> Check:
    from ..brains.brain import regions, simulate_brain
    rec = simulate_brain(3000, preset="rest", params={"coupling": 0.0, "noise": 0.0, "drive": 220.0, "back": 0.0})
    hertz, _ = dominant_frequency(rec.trace("activity").data[len(regions()) // 2], 4.0)
    return Check("Alpha rhythm of one region", 8.0 <= hertz <= 13.0, f"{hertz:.1f} Hz, expected 8 to 13 Hz",
                 "Jansen & Rit 1995")


ENGINE_CHECKS: List[Callable[[], Check]] = [
    _lif_charging, _lif_curve, _lif_noise, _hh_rate, _hh_block, _patterns, _network, _brain,
]


def verify() -> Iterator[Check]:
    """Run every engine check. Yields each result as soon as it is ready."""
    for run in ENGINE_CHECKS:
        try:
            yield run()
        except Exception as error:  # noqa: BLE001 - a crash is a failed check, not the end of the report
            yield Check(run.__name__.strip("_").replace("_", " "), False, f"crashed: {error}")


# -- one simulation ------------------------------------------------------------------


def identical(a: Recording, b: Recording) -> bool:
    """Every spike and every sample the same. Saved signals hold 32-bit numbers."""
    return np.array_equal(a.spike_times, b.spike_times) and np.array_equal(a.spike_ids, b.spike_ids) and all(
        np.array_equal(x.data.astype(np.float32), y.data.astype(np.float32)) for x, y in zip(a.traces, b.traces))


def check_run(rec: Recording, rerun: Callable[..., Recording]) -> List[Check]:
    """Repeat a simulation in ways that should not matter, and see if it does."""
    kind = rec.meta.get("kind")
    out: List[Check] = []
    dt = float(rec.meta.get("dt", 0.1))
    stim = rec.meta.get("stimulus") or {}
    random = kind in ("network", "brain", "circuit") or bool(stim.get("noise")) or (kind == "connectome" and rec.meta["how"] == "spikes")

    same = identical(rerun(rec), rec)
    out.append(Check("Repeats exactly", same,
                     "the same settings gave the same result, down to the last digit" if same else
                     "running it again with the same settings gave something different"))

    finer = rerun(rec, dt=dt / 2)
    if kind == "cell" and not random:
        out.append(_same_cells(rec, finer, dt))
    else:
        out.append(_same_numbers("Finer time step", rec, [finer], f"with a step of {dt / 2:g} ms instead of {dt:g} ms", 0.15))
    if random:
        others = [rerun(rec, seed=int(rec.meta.get("seed", 1)) + k) for k in (1, 2)]
        out.append(_same_numbers("Other random seeds", rec, others, "with two other seeds", 0.2))
    return out


def _same_cells(rec: Recording, finer: Recording, dt: float) -> Check:
    drift, lost, renamed = 0.0, 0, []
    for unit in range(rec.units):
        a, b = rec.train(unit), finer.train(unit)
        lost = max(lost, abs(a.size - b.size))
        both = min(a.size, b.size)
        if both:
            drift = max(drift, float(np.abs(a[:both] - b[:both]).max()) / max(float(a[both - 1]), 1.0))
        before, after = (measure_train(t, rec.duration)["pattern"] for t in (a, b))
        if before != after:
            renamed.append(f"{rec.label(unit)}: {before} became {after}")
    how = f"with a step of {dt / 2:g} ms instead of {dt:g} ms"
    if renamed:
        return Check("Finer time step", False, f"the firing pattern changed {how}: {renamed[0]}. "
                     f"Use a smaller --dt, or treat it as sensitive.")
    if lost > 1 or drift > 0.02:
        return Check("Finer time step", False, f"spike times moved by up to {drift:.1%} {how}. The pattern holds, "
                     f"but do not rely on exact times.", level="warn")
    return Check("Finer time step", True, f"spike times moved by at most {drift:.2%} {how}")


def _headline(rec: Recording) -> Dict[str, float]:
    m = measure(rec)
    if rec.meta.get("kind") == "connectome":
        best = [abs(r["rate"]) for r in rec.meta["answers"][:20]]
        return {"neurons that answer": float(m["key"][0][1]), "the strongest 20": float(np.mean(best)) if best else 0.0}
    if "regions" in m:
        return {"rhythm": m["rhythm_hz"] or 0.0, "wave size": m["amplitude_mv"]}
    if "population" in m:
        p = m["population"]
        rates = {f"rate of {k}": v for k, v in p["groups"].items()} if 1 < len(p.get("groups") or {}) <= 4 else {"firing rate": p["rate_hz"]}
        return {**rates, "irregularity": p["isi_cv"] or 0.0}
    rows = m.get("neurons", [])
    return {"firing rate": float(np.mean([r["rate_hz"] for r in rows])) if rows else 0.0}


def _same_numbers(name: str, rec: Recording, others: List[Recording], how: str, within: float) -> Check:
    base = _headline(rec)
    parts, worst = [], 0.0
    for key, value in base.items():
        found = [_headline(o)[key] for o in others]
        spread = max(abs(f - value) for f in found) / max(abs(value), 1e-9)
        worst = max(worst, spread)
        parts.append(f"{key} {value:.3g}, then {', '.join(f'{f:.3g}' for f in found)}")
    ok = worst <= within
    return Check(name, ok, f"{'; '.join(parts)} {how}" + ("" if ok else ". Average several runs before you conclude anything."),
                 level="warn")


# -- one recording ---------------------------------------------------------------------


def check_data(rec: Recording) -> List[Check]:
    """Common problems that quietly spoil conclusions drawn from a recording."""
    out: List[Check] = []
    volts = rec.trace("voltage")
    if volts is not None:
        rate = 1000.0 / volts.dt
        out.append(Check("Sampling rate", rate >= 5000,
                         f"{rate:,.0f} samples per second" + ("" if rate >= 5000 else
                         ". Spikes last about 1 ms, so 10,000 or more is recommended"), level="warn"))
        for row, label in list(zip(volts.data, volts.labels or [""] * len(volts.data)))[:8]:
            # One sample at the top is a peak. Several in a row is an amplifier at its limit.
            flat = max(float((at[1:] & at[:-1]).mean()) for at in (row == row.max(), row == row.min())) if row.size > 1 else 0.0
            if flat > 0.002 and np.ptp(row) > 0:
                out.append(Check("Clipping", False, f"{label or 'the signal'} sits at its limit for {flat:.1%} of the time. "
                                 f"The amplifier may have been saturated", level="warn"))
                break
        else:
            out.append(Check("Clipping", True, "the signal never gets stuck at its limits"))
    trains = rec.trains()
    if not trains or rec.spike_times.size == 0:
        out.append(Check("Spikes", False, "no spikes found. Try --threshold if you can see spikes in the plot", level="warn"))
        return out
    few = [rec.label(i) for i, t in enumerate(trains) if t.size < 20]
    out.append(Check("Enough spikes", not few, "every neuron has 20 spikes or more" if not few else
                     f"{len(few)} of {len(trains)} neurons have fewer than 20 spikes, so their rates and intervals are rough",
                     level="warn"))
    bad, total = 0, 0
    for t in trains:
        isi = intervals(t)
        bad, total = bad + int((isi < 1.0).sum()), total + isi.size
    if total:
        share = bad / total
        out.append(Check("One neuron per unit", share <= 0.01,
                         f"{share:.1%} of intervals are shorter than 1 ms" + ("" if share <= 0.01 else
                         ", which one neuron cannot do. The unit may mix several neurons, or spikes were counted twice"),
                         "Refractory period", level="warn"))
    drifting = []
    for i, t in enumerate(trains):
        half = rec.duration / 2
        first, second = int((t < half).sum()), int((t >= half).sum())
        if first + second >= 40:
            z = abs(first - second) / math.sqrt(first + second)
            if z > 4 and abs(first - second) > 0.3 * (first + second):
                drifting.append(rec.label(i))
    if max(t.size for t in trains) >= 40:
        out.append(Check("Steady over time", not drifting, "the firing rate is similar in both halves" if not drifting else
                         f"the rate of {drifting[0]} changes a lot between the first and second half. "
                         f"One average may not describe it", level="warn"))
    return out


# -- one fit ---------------------------------------------------------------------------

COPIES = 3


def check_fit(rec: Recording, progress: Optional[Callable[..., None]] = None) -> List[Check]:
    """Does the fitted neuron fire on time, and could this recording have told us its values at all?

    Spike times can be right while the values behind them are not, because one
    value can make up for another. So take a neuron whose true values are known,
    namely the fitted one, record it under the same current and the same noise,
    and fit it again. Values that do not come back cannot be read from this
    recording, however good the fit looks. This is a parameter recovery test
    (Wilson & Collins 2019, eLife 8:e49547).
    """
    from .fit import DRIVEN, FREE_SPIKES, CannotFit, coincidence, fit

    cell, true = get_model(rec.meta["model"]), dict(rec.meta["params"])
    volts, amps = rec.trace("voltage"), rec.trace("current")
    real, model = rec.train(0), rec.train(1)
    if volts is None or amps is None or cell.id not in DRIVEN:
        return [Check("Values not pinned down", False, f"{', '.join(FREE_SPIKES.get(cell.id, ()))}: only spike times were known, "
                      f"and many different neurons fire like this one. To measure these values, record the voltage and the "
                      f"current", level="warn")]
    cut = float(rec.meta.get("split") or 0.0)
    score = coincidence(model[model >= cut] - cut, real[real >= cut] - cut, rec.duration - cut)
    out = [Check("Spikes on time", score >= 0.8, f"{max(score, 0):.2f} out of 1 on the part " +
                 ("it had never seen" if cut else "it was fitted to"), "Coincidence factor, Kistler et al. 1997",
                 level="warn" if score >= 0.5 else "fail")]

    copy = simulate(cell, rec.duration, params=true, waveform=amps)
    clean, noise = copy.trace("voltage"), _amplifier_noise(volts.data[0])
    off: Dict[str, List[float]] = {p.name: [] for p in cell.params if p.name != "I"}
    for k in range(COPIES):
        hiss = noise * np.random.default_rng(k + 1).standard_normal(clean.data[0].size)
        again = Recording("copy", rec.duration, copy.spike_times, np.zeros(copy.spike_times.size, int), 1,
                          [Trace("voltage", clean.data[0] + hiss, clean.dt, "mV"), amps])
        try:
            found = fit(again, cell.id, seed=k + 2,
                        progress=(lambda done, *_, k=k: progress((k + done) / COPIES)) if progress else None).params
        except CannotFit as error:
            return [*out, Check("Values not pinned down", False, f"a copy of this neuron could not be fitted again. {error}",
                                level="warn")]
        for name, misses in off.items():
            misses.append(abs(found[name] - true[name]))

    firm, rough, open_ = [], [], []  # type: List[str], List[str], List[str]
    for name, misses in off.items():
        worst, unit = max(misses), cell.param(name).unit
        if name == "t_ref" or unit == "mV" and name != "D_T":  # these have no natural zero to compare with
            said, size = f"{worst:.1f} {unit}", worst / (2.0 if unit == "mV" else 1.0)
        else:
            scale = max(abs(true[name]), 0.2 * true["g_L"] if name == "a" else 0.0, 1e-9)
            said, size = f"{worst / scale:.0%}", worst / scale / 0.1
        (firm if size <= 1 else rough if size <= 3 else open_).append(f"{name} ({said})")
    how = (f". In brackets: the furthest that {COPIES} noisy copies of the fitted neuron strayed from it when they were "
           f"fitted again. That is the least to allow for, not an error bar, because no real neuron is exactly the model")
    for name, values, tail in (("Values pinned down", firm, ""), ("Values to treat as rough", rough, ""),
                               ("Values not pinned down", open_, ". Other values explain this recording as well, so do not "
                                                                 "report these as measurements")):
        if values:
            out.append(Check(name, values is firm, ", ".join(values) + tail + how,
                             "Parameter recovery, Wilson & Collins 2019", level="warn"))
            how = ""
    return out


def _amplifier_noise(v: np.ndarray) -> float:
    """The size of the sample-to-sample noise, from how much each sample leaves the line between its neighbours."""
    bend = v[2:] - 2.0 * v[1:-1] + v[:-2]
    return float(np.median(np.abs(bend - np.median(bend))) / 0.6745 / math.sqrt(6.0)) if v.size > 2 else 0.0
