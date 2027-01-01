"""Look deeper into a recording: one cell, spike trains, pairs, rhythms, events, whole populations.

Every function takes a :class:`Recording` and returns an analysis: a few
sentences, the numbers behind them, and charts.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import panels
from .measure import find_bursts, intervals
from ..recording import Recording, Trace

Pair = Tuple[float, float]


def _named(rec: Recording, what: str) -> str:
    return f"{rec.name}: {what}"


def _voltage(rec: Recording) -> Trace:
    trace = rec.trace("voltage")
    if trace is None:
        raise ValueError("This needs a recording of the membrane voltage")
    return trace


def _signal(rec: Recording) -> Trace:
    """What to look for rhythms in: brain waves, a model brain's activity, a voltage, or the summed spikes."""
    for name in ("eeg", "lfp", "activity", "signal"):
        if rec.trace(name) is not None:
            return rec.trace(name)  # type: ignore[return-value]
    if rec.spike_times.size and (rec.units > 1 or rec.trace("voltage") is None):
        width = max(8, int(rec.duration))
        counts, _ = np.histogram(rec.spike_times, bins=width, range=(0, width))
        return Trace("rate", counts * 1000.0 / rec.units, 1.0, "Hz", ["the firing rate of all neurons together" if rec.units > 1 else "the firing rate"])
    if rec.trace("voltage") is not None:
        return _voltage(rec)
    if rec.traces:
        return rec.traces[0]
    raise ValueError("There is no signal in this recording")


def _rows(rec: Recording, trace: Trace, channels: Sequence[str]) -> List[int]:
    """The channels a person named, by label or by number."""
    out = []
    for text in channels:
        low = text.strip().lower()
        bare = re.sub(r"\s*[(\[][^)\]]*[)\]]$", "", low)                       # the column "Fz (uV)" is the channel Fz
        labels = [label.lower().strip(" .") for label in trace.labels]
        hits = [i for i, label in enumerate(labels) if label == low] or [i for i, label in enumerate(labels) if low in label] or [i for i, label in enumerate(labels) if label == bare]
        if hits:
            out.append(hits[0])
        elif text.isdigit() and int(text) < trace.data.shape[0]:
            out.append(int(text))
        else:
            some = ", ".join(trace.labels[:12]) + (" …" if len(trace.labels) > 12 else "")
            raise ValueError(f"There is no channel called '{text}'. It has: {some or f'numbers 0 to {trace.data.shape[0] - 1}'}")
    return out


# -- one cell ----------------------------------------------------------------------------------------------


NO_STEPS = ("This needs steps of current: it jumps to a value, stays there, and goes back. In this recording the current does something else, "
            "so the answers would be wrong. 'lab fit' works with any current")


def _flat(data: np.ndarray, dt: float, first: int, last: int, base: np.ndarray, amounts: np.ndarray) -> bool:
    """Whether the current of every sweep rests at its base, and at its step between FIRST and LAST.

    Fast noise is averaged away over 5 ms. A tenth of the time may be off, for a short test pulse or the edges of the step.
    """
    width = max(1, int(round(5.0 / dt)))
    near = 0.25 * float(np.abs(amounts).max())

    def rests(part: np.ndarray, level: np.ndarray) -> bool:
        size = min(width, max(1, part.shape[1] // 10))
        count = part.shape[1] // size
        if not count:
            return True
        means = part[:, : count * size].reshape(part.shape[0], count, size).mean(axis=2)
        return bool(((np.abs(means - level[:, None]) <= near).mean(axis=1) >= 0.9).all())

    return near > 0 and rests(data[:, first:last + 1], base + amounts) and rests(np.hstack([data[:, :first], data[:, last + 1:]]), base)


def has_steps(rec: Recording) -> bool:
    """Whether :func:`cell` can work with the current in this recording."""
    try:
        _known_steps(rec, _voltage(rec))
    except ValueError:
        return False
    return True


def _steps(rec: Recording, volts: Trace) -> Tuple[np.ndarray, float, float, str]:
    """The current step of every sweep: amplitudes, when it starts and stops (ms), and its unit."""
    count = volts.data.shape[0]
    amps = rec.trace("current") or rec.trace("injected")
    sweep = rec.meta.get("sweep") or {}
    if amps is None:
        if sweep.get("name") == "I" and len(sweep["values"]) == count:
            stim = rec.meta.get("stimulus") or {}
            if stim.get("shape", "step") != "step" or rec.meta.get("waveform"):
                raise ValueError(NO_STEPS)
            return np.array(sweep["values"], dtype=float), float(stim.get("start") or 0.0), float(stim.get("stop") or rec.duration), str(sweep.get("unit", ""))
        raise ValueError("The recording does not say which current was injected, so its properties cannot be worked out")
    data = np.broadcast_to(amps.data, (count, amps.data.shape[1])) if amps.data.shape[0] == 1 else amps.data
    base = np.median(data[:, : max(1, min(data.shape[1] // 50, int(5.0 / amps.dt)))], axis=1)
    moved = np.abs(data - base[:, None])
    top = float(moved.max())
    if top <= 0:  # the current never changes, so the whole recording is the step
        return base.astype(float), 0.0, rec.duration, amps.unit
    short = False
    for width in (1, max(1, int(round(5.0 / amps.dt)))):  # as it is, and if that fails with fast noise averaged away
        if width > 1:
            window = np.ones(min(width, data.shape[1]))
            moved = np.abs(np.array([np.convolve(row, window, "same") for row in data - base[:, None]])) / window.size
        k = int(np.argmax(moved.max(axis=1)))
        on = np.flatnonzero(moved[k] > 0.5 * moved[k].max())
        first, last = int(on[0]), int(on[-1])
        if last - first < 5:
            short = True
            continue
        amounts = np.median(data[:, first:last + 1], axis=1) - base
        if _flat(data, amps.dt, first, last, base, amounts):
            return amounts, amps.start + first * amps.dt, amps.start + (last + 1) * amps.dt, amps.unit
    raise ValueError("I expected steps of current that last a while, and found only short pulses" if short else NO_STEPS)


def _known_steps(rec: Recording, volts: Trace) -> Tuple[np.ndarray, float, float, str]:
    """The same steps, if the recording also shows the neuron at rest: before the step, or in a sweep without current."""
    amounts, on, off, unit = _steps(rec, volts)
    if (volts.times < on).sum() <= 3 and np.abs(amounts).min() > 0.01 * np.abs(amounts).max():
        raise ValueError("The current flows from the start, so the resting voltage cannot be seen. Let the steps begin later, or add a sweep without current")
    return amounts, on, off, unit


def spike_shape(v: np.ndarray, dt: float, at: float) -> Optional[Dict[str, float]]:
    """Threshold, height, width and dip of the spike near ``at`` (ms from the start of ``v``)."""
    k = int(round(at / dt))
    lo, hi = max(1, k - int(4.0 / dt)), min(v.size - 2, k + int(6.0 / dt))
    if hi - lo < 6:
        return None
    peak = k + int(np.argmax(v[k:min(v.size, k + int(2.5 / dt) + 1)])) if k < v.size else k
    slope = np.gradient(v[lo:hi], dt)
    rise = slope[: max(2, peak - lo)]
    fastest = float(rise.max())
    if fastest <= 0:
        return None
    limit = 20.0 if fastest > 60 else 0.1 * fastest  # mV/ms: the usual definition, or a tenth of the steepest rise
    late = int(np.argmax(rise))
    below = np.flatnonzero(rise[: late + 1] < limit)
    start = lo + (int(below[-1]) + 1 if below.size else 0)
    threshold, height = float(v[start]), float(v[peak] - v[start])
    if height < 5:
        return None
    half = threshold + height / 2

    def crossing(i: int, j: int) -> float:
        part = v[i:j]
        hits = np.flatnonzero((part[:-1] - half) * (part[1:] - half) <= 0)
        if not hits.size:
            return np.nan
        q = i + int(hits[0])
        return q + (half - v[q]) / (v[q + 1] - v[q]) if v[q + 1] != v[q] else float(q)

    width = (crossing(peak, min(v.size, peak + int(8.0 / dt))) - crossing(start, peak + 1)) * dt
    after = v[peak:min(v.size, peak + int(30.0 / dt))]
    return {"threshold": threshold, "height": height, "peak": float(v[peak]), "width": float(width), "dip": float(threshold - after.min()),
            "rise": fastest, "fall": float(slope.min())}


def cell(rec: Recording) -> Recording:
    """The properties of one neuron from steps of current, the way a patch-clamp lab reports them."""
    volts = _voltage(rec)
    amounts, on, off, unit = _known_steps(rec, volts)
    t = volts.times
    before = (t >= max(volts.start, on - 200)) & (t < on)
    late = (t >= on + 0.8 * (off - on)) & (t < off)
    during = (t >= on) & (t < off)
    data, dt = volts.data, volts.dt
    trains = [s[(s >= on) & (s < off)] for s in rec.trains()] if rec.units == data.shape[0] else [np.empty(0)] * data.shape[0]
    counts = np.array([s.size for s in trains])
    rest = float(np.median(data[:, before])) if before.sum() > 3 else float(np.median(data[np.argmin(np.abs(amounts))]))
    steady = np.array([np.median(row[late]) for row in data])
    quiet = counts == 0
    key: List[List[Any]] = [["Resting voltage", rest, "mV"]]
    found: Dict[str, Any] = {"rest": rest, "steps": amounts, "rates": counts / (off - on) * 1000.0}
    said: List[str] = []
    shown: List[Dict[str, Any]] = []
    table: List[List[Any]] = [["Resting voltage", rest, "mV", "before the step"]]
    # 1. Without spikes: resistance, time constant, sag.
    small = quiet & (amounts != 0)
    use = small & (amounts < 0) if (small & (amounts < 0)).sum() >= 1 else small
    if use.any():
        a, dv = amounts[use], steady[use] - rest
        slope = float((a * dv).sum() / (a * a).sum())
        size, word = (slope * 1000.0, "MOhm") if unit == "pA" else (slope, f"mV per {unit}" if unit else "mV per unit")
        found["resistance"] = size
        key.append(["Input resistance", size, word])
        table.append(["Input resistance", size, word, "how far the voltage moves for each unit of current"])
        taus = [q for k in np.flatnonzero(use) if (q := _time_constant(data[k], t, on, off, float(np.median(data[k][before])) if before.sum() > 3 else rest)) is not None]
        if taus:
            tau = float(np.median(taus))
            found["tau"] = tau
            key.append(["Time constant", tau, "ms"])
            table.append(["Membrane time constant", tau, "ms", "how fast it follows a step"])
            if unit == "pA" and size > 0:
                found["capacitance"] = tau / size * 1000.0
                table.append(["Capacitance", tau / size * 1000.0, "pF", "time constant divided by resistance"])
        down = np.flatnonzero(use & (amounts < 0))
        if down.size:
            deep = down[int(np.argmin(amounts[down]))]
            first = data[deep][during][: max(3, int(0.5 * during.sum()))]
            whole = float(first.min() - rest)
            if whole < -2:
                sag = 1.0 - (steady[deep] - rest) / whole
                found["sag"] = float(sag)
                table.append(["Sag", float(sag), "", "part of the first dip that is taken back, a sign of h-current"])
        shown.append(panels.xy("Voltage for each step without a spike", [panels.line("steady voltage", amounts[quiet], steady[quiet], style="both")],
                               f"Step ({unit})" if unit else "Step", "mV"))
    # 2. Spikes.
    fires = np.flatnonzero(counts > 0)
    reset_model = _is_reset_model(rec)
    if fires.size:
        order = np.argsort(amounts)
        rheobase = float(amounts[fires].min())
        found["rheobase"] = rheobase
        key.append(["Current needed to fire", rheobase, unit])
        table.append(["Rheobase", rheobase, unit, "the smallest step that made it fire"])
        rates = found["rates"]
        above = fires[np.argsort(amounts[fires])]
        if above.size >= 3:
            rising = above[: max(3, int(np.argmax(rates[above])) + 1)]
            gain = float(np.polyfit(amounts[rising], rates[rising], 1)[0])
            found["gain"] = gain
            key.append(["Gain", gain, f"Hz per {unit}" if unit else "Hz per unit"])
            table.append(["Gain", gain, f"Hz per {unit}" if unit else "Hz per unit", "extra spikes per second for each extra unit of current"])
        shown.insert(0, panels.xy("Firing rate for each step", [panels.line("rate", amounts[order], rates[order], style="both")],
                                  f"Step ({unit})" if unit else "Step", "Spikes per second", marks=[{"x": rheobase, "label": "rheobase"}] if len(amounts) > 1 else []))
        busy = int(fires[np.argmax(counts[fires])])
        gaps = intervals(trains[busy])
        if gaps.size >= 3:
            adapt = float(np.mean((gaps[1:] - gaps[:-1]) / (gaps[1:] + gaps[:-1])))
            found["adaptation"] = adapt
            table.append(["Adaptation index", adapt, "", "0 is a steady beat, positive slows down"])
        first = int(fires[np.argmin(amounts[fires])])
        table.append(["Delay to the first spike", float(trains[first][0] - on), "ms", "at the rheobase"])
        shape = None if reset_model else spike_shape(data[first], dt, float(trains[first][0] - volts.start))
        if shape:
            found["spike"] = shape
            key += [["Spike threshold", shape["threshold"], "mV"], ["Spike width", shape["width"], "ms"]]
            table += [["Spike threshold", shape["threshold"], "mV", "where the voltage takes off"], ["Spike height", shape["height"], "mV", "from threshold to peak"],
                      ["Spike width", shape["width"], "ms", "at half its height"], ["Dip after the spike", shape["dip"], "mV", "below threshold"],
                      ["Fastest rise", shape["rise"], "mV/ms", "sodium current"], ["Fastest fall", shape["fall"], "mV/ms", "potassium current"]]
            c = int(round((trains[first][0] - volts.start) / dt))
            lo, hi = max(0, c - int(3.0 / dt)), min(data.shape[1], c + int(7.0 / dt))
            piece = data[first][lo:hi]
            shown.append(panels.xy("The first spike", [panels.line("voltage", (np.arange(piece.size) + lo - c) * dt, piece)], "Time (ms)", "mV"))
            shown.append(panels.xy("The same spike as a loop", [panels.line("spike", piece, np.gradient(piece, dt))], "Voltage (mV)", "Speed (mV/ms)",
                                   note="A sharp corner at the bottom left means the spike starts abruptly."))
        said.append(f"It rests at {rest:.1f} mV and fires from {rheobase:g} {unit}".rstrip() + (f", with spikes {shape['width']:.2g} ms wide." if shape else "."))
    else:
        said.append(f"It rests at {rest:.1f} mV and none of the {len(amounts)} steps made it fire.")
    if "resistance" in found and "tau" in found:
        said.append(f"Its input resistance is {found['resistance']:.3g} {key[1][2]} and its time constant {found['tau']:.3g} ms.")
    if "adaptation" in found:
        said.append("It slows down while the current flows." if found["adaptation"] > 0.01 else "It keeps its pace while the current flows.")
    some = [int(np.argmin(amounts))] + ([int(fires[np.argmin(amounts[fires])]), int(np.argmax(amounts))] if fires.size else [int(np.argmax(amounts))])
    some = list(dict.fromkeys(some))
    shown.insert(0, panels.xy("Sweeps", [panels.line(f"{amounts[k]:g} {unit}".rstrip(), t, data[k]) for k in some], "Time (ms)", "mV",
                              note="The lowest step, the first one that made it fire, and the highest."))
    shown.append(panels.table("All properties", ["Property", "Value", "Unit", "What it is"], table))
    notes = ["This model resets its voltage instead of making a real spike, so the shape of the spike says nothing."] if reset_model and fires.size else []
    if not (small & (amounts < 0)).any():
        notes.append("There is no step that pulls the voltage down. A few negative steps give a better resistance and time constant.")
    return panels.analysis(_named(rec, "properties of the cell"), said, shown, key=key[:6], notes=notes, tool="analyze cell", data=found, duration=rec.duration)


def _is_reset_model(rec: Recording) -> bool:
    if not rec.meta.get("model"):
        return False
    from ..language.library import model_of

    try:
        return bool(model_of(rec.meta).resets)
    except (KeyError, ValueError):
        return False


def _time_constant(v: np.ndarray, t: np.ndarray, on: float, off: float, rest: float) -> Optional[float]:
    """Fit an exponential to the way from a tenth to nine tenths of the largest change, before any sag begins."""
    part = (t >= on) & (t < on + 0.7 * (off - on))
    clock, x = t[part] - on, v[part]
    side = x.size // 1000
    soft = np.convolve(np.pad(x, side, mode="edge"), np.full(2 * side + 1, 1.0 / (2 * side + 1)), mode="valid")
    far = int(np.argmax(np.abs(soft - rest)))
    way = (soft[: far + 1] - rest) / ((soft[far] - rest) or 1.0)
    first, last = np.flatnonzero(way > 0.1), np.flatnonzero(way > 0.9)
    if not first.size or not last.size or last[0] - first[0] < 5:
        return None
    clock, x = clock[first[0]:last[0]], x[first[0]:last[0]]
    clock = clock - clock[0]

    def miss(tau: float) -> float:
        g = np.exp(-clock / tau)
        g0, x0 = g - g.mean(), x - x.mean()
        return float((x0 ** 2).sum() - (g0 @ x0) ** 2 / max((g0 ** 2).sum(), 1e-30))

    low, high = math.log(max(0.05, clock[1])), math.log(max(20.0, 20 * clock[-1]))
    for _ in range(5):
        grid = np.linspace(low, high, 25)
        k = int(np.argmin([miss(math.exp(g)) for g in grid]))
        low, high = grid[max(0, k - 1)], grid[min(24, k + 1)]
    tau = math.exp((low + high) / 2)
    return tau if tau < 5 * clock[-1] else None


# -- spike trains ---------------------------------------------------------------------------------------------


def local_variation(gaps: np.ndarray) -> Optional[float]:
    """Irregularity from one interval to the next, blind to slow changes of the rate (Shinomoto et al. 2003). Chance gives 1."""
    if gaps.size < 3:
        return None
    a, b = gaps[:-1], gaps[1:]
    return float(3.0 * np.mean(((a - b) / (a + b)) ** 2))


def fano(train: np.ndarray, duration: float, window: float) -> Optional[float]:
    bins = int(duration // window)
    if bins < 5:
        return None
    counts = np.histogram(train, bins=bins, range=(0, bins * window))[0]
    return float(counts.var(ddof=1) / counts.mean()) if counts.mean() > 0 else None


def autocorrelogram(train: np.ndarray, reach: float = 100.0, width: float = 1.0) -> Tuple[np.ndarray, np.ndarray]:
    counts, edges = cross_counts(train, train, reach, width)
    counts[counts.size // 2] -= train.size  # every spike coincides with itself
    return (edges[:-1] + edges[1:]) / 2, counts


def cross_counts(a: np.ndarray, b: np.ndarray, reach: float, width: float) -> Tuple[np.ndarray, np.ndarray]:
    """How often ``b`` fires at each delay after ``a``."""
    half = int(round(reach / width))
    edges = (np.arange(-half, half + 2) - 0.5) * width
    out = np.zeros(2 * half + 1, dtype=np.int64)
    lo, hi = np.searchsorted(b, a + edges[0]), np.searchsorted(b, a + edges[-1])
    many = hi - lo
    if many.sum():
        which = np.repeat(np.arange(a.size), many)
        inside = np.arange(many.sum()) - np.repeat(np.cumsum(many) - many, many) + np.repeat(lo, many)
        out = np.histogram(b[inside] - a[which], bins=edges)[0].astype(np.int64)
    return out, edges


def trains(rec: Recording, neurons: Sequence[int] = ()) -> Recording:
    """How each neuron fires: rate, regularity, bursts, refractory period."""
    if not rec.spike_times.size:
        raise ValueError("There are no spikes in this recording")
    every = rec.trains()
    order = [int(k) for k in neurons] or sorted(range(rec.units), key=lambda k: -every[k].size)[:12]
    if max(order) >= rec.units:
        raise ValueError(f"There are only {rec.units} neurons, numbered from 0")
    rows, short, all_gaps = [], 0, []
    for k in range(rec.units):
        gaps = intervals(every[k])
        all_gaps.append(gaps)
        short += int((gaps < 1.0).sum())
    cvs = np.array([g.std() / g.mean() if g.size >= 5 else np.nan for g in all_gaps])
    lvs = np.array([q if (q := local_variation(g)) is not None and g.size >= 5 else np.nan for g in all_gaps])
    window = 100.0 if rec.duration >= 2000 else max(10.0, rec.duration / 20)
    fanos = np.array([f if (f := fano(t, rec.duration, window)) is not None else np.nan for t in every])
    for k in order:
        gaps = all_gaps[k]
        bursts = find_bursts(every[k])
        rows.append([rec.label(k), every[k].size, every[k].size / rec.duration * 1000.0, _maybe(cvs[k]), _maybe(lvs[k]), _maybe(fanos[k]), len(bursts),
                     float(gaps.min()) if gaps.size else None])
    pooled = np.concatenate(all_gaps) if all_gaps else np.empty(0)
    rate = np.array([t.size for t in every]) / rec.duration * 1000.0
    lv, ff = _median(lvs), _median(fanos)
    said = [f"{rec.units:,} neuron{'s' if rec.units != 1 else ''} fire{'s' if rec.units == 1 else ''} {rate.mean():.3g} times a second" + (f" on average, from {rate.min():.3g} to {rate.max():.3g}." if rec.units > 1 else ".")]
    if lv is not None:
        said.append(f"From one interval to the next the timing is {'regular' if lv < 0.5 else 'about as irregular as chance' if lv < 1.5 else 'more irregular than chance, as in bursts'} (LV {lv:.2f}, where chance gives 1).")
    if ff is not None:
        said.append(f"Counts in {window:g} ms windows vary {'less than' if ff < 0.8 else 'about as much as' if ff < 1.25 else 'more than'} chance would make them (Fano factor {ff:.2f}).")
    notes = []
    if short:
        part = short / max(1, pooled.size)
        notes.append(f"{short} intervals ({part:.1%}) are shorter than 1 ms. A single neuron cannot do that, so some units may hold spikes of two neurons, or noise.")
    shown = []
    if pooled.size >= 5:
        top = float(np.percentile(pooled, 99))
        counts, edges = np.histogram(pooled, bins=60, range=(0, top))
        middle = (edges[:-1] + edges[1:]) / 2
        chance = pooled.size * (np.exp(-edges[:-1] / pooled.mean()) - np.exp(-edges[1:] / pooled.mean()))
        shown.append(panels.xy("Time between two spikes", [panels.line("measured", middle, counts, style="area"), panels.line("chance, at the same rate", middle, chance, style="dash", color="soft")],
                               "Interval (ms)", "How often", note=f"{pooled.size:,} intervals. Chance means a Poisson process."))
    head = every[order[0]]
    if head.size >= 20:
        lag, counts = autocorrelogram(head)
        shown.append(panels.xy(f"When {rec.label(order[0])} fires again after a spike", [panels.line("rate", lag, counts / head.size * 1000.0, style="steps")], "Delay (ms)",
                               "Spikes per second", marks=[{"y": head.size / rec.duration * 1000.0, "label": "average rate"}],
                               note="A dip around zero is the refractory period. Evenly spaced peaks are a rhythm."))
    if rec.units > 4:
        shown.append(panels.xy("Every neuron", [panels.line("neurons", rate, lvs, style="dots", labels=[rec.label(k) for k in range(rec.units)] if rec.units <= 400 else None)],
                               "Spikes per second", "Irregularity (LV)", marks=[{"y": 1.0, "label": "chance"}]))
    shown.append(panels.table("The busiest neurons" if rec.units > len(order) else "Neurons", ["Neuron", "Spikes", "Rate (Hz)", "CV", "LV", "Fano", "Bursts", "Shortest interval (ms)"], rows))
    return panels.analysis(_named(rec, "how each neuron fires"), said, shown, key=[["Average rate", float(rate.mean()), "Hz"], ["Irregularity (LV)", lv, ""],
                           ["Fano factor", ff, ""], ["Intervals under 1 ms", short, ""]], notes=notes, tool="analyze trains", duration=rec.duration,
                           reference="Shinomoto, Shima & Tanji 2003, Neural Computation 15:2823-2842 (LV)",
                           data={"rate": rate, "cv": cvs, "lv": lvs, "fano": fanos, "window": window, "short": short})


def _maybe(x: float) -> Optional[float]:
    return float(x) if np.isfinite(x) else None


def _median(x: np.ndarray) -> Optional[float]:
    return float(np.median(x[np.isfinite(x)])) if np.isfinite(x).any() else None


# -- pairs ------------------------------------------------------------------------------------------------------


def poisson_tail(k: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """The chance of ``k`` or more events when ``mean`` are expected."""
    k, mean = np.asarray(k, dtype=int), np.maximum(np.asarray(mean, dtype=float), 1e-12)
    top = int(k.max(initial=0))
    out = np.ones(k.shape)
    below = np.zeros(k.shape)
    log_term = -mean
    for i in range(top):
        below += np.where(i < k, np.exp(log_term), 0.0)
        log_term = log_term + np.log(mean) - math.log(i + 1)
    out = np.clip(1.0 - below, 0.0, 1.0)
    # Far out in the tail 1 minus nearly 1 loses all its digits, so use the first terms of the tail itself.
    far = below > 1 - 1e-9
    if far.any():
        kk, m = k[far], mean[far]
        first = np.exp(kk * np.log(m) - m - np.array([math.lgamma(q + 1) for q in kk]))
        out[far] = first / np.maximum(1.0 - m / (kk + 1), 0.05)
    return out


def pairs(rec: Recording, neurons: Sequence[int] = (), reach: float = 50.0, most: int = 40) -> Recording:
    """Which neurons fire together, and which seem to drive which."""
    if rec.units < 2 or not rec.spike_times.size:
        raise ValueError("This needs the spikes of at least two neurons")
    every = rec.trains()
    order = sorted({int(k) for k in neurons}) or sorted(sorted(range(rec.units), key=lambda k: -every[k].size)[:most])
    if max(order) >= rec.units:
        raise ValueError(f"There are only {rec.units} neurons, numbered from 0")
    order = [k for k in order if every[k].size >= 20]
    if len(order) < 2:
        raise ValueError("Fewer than two neurons have the 20 spikes that this needs")
    width, n = 1.0, len(order)
    half = int(reach / width)
    lag = np.arange(-half, half + 1) * width
    # What slow changes of the rate alone would give: the correlogram, smoothed with a hollow bell curve.
    bell = np.exp(-0.5 * (np.arange(-30, 31) / 10.0) ** 2)
    bell[30] *= 0.4
    bell /= bell.sum()
    near = (np.abs(lag) >= 1) & (np.abs(lag) <= 5)
    tests = n * (n - 1) / 2 * near.sum()
    links, best = [], None
    for a in range(n):
        for b in range(a + 1, n):
            counts, _ = cross_counts(every[order[a]], every[order[b]], reach, width)
            wide = np.pad(counts.astype(float), 30, mode="reflect")
            usual = np.maximum(np.convolve(wide, bell, mode="valid"), 0.05)
            p = poisson_tail(counts, usual)
            low = 1.0 - poisson_tail(counts + 1, usual)
            for side, sender, listener in ((lag > 0, a, b), (lag < 0, b, a)):
                zone = near & side
                for chance, sign in ((p, 1), (low, -1)):
                    k = int(np.flatnonzero(zone)[np.argmin(chance[zone])])
                    if chance[k] * tests < 0.01 and usual[k] >= (1.0 if sign > 0 else 5.0):
                        extra = float((counts[zone] - usual[zone]).sum() / every[order[sender]].size)
                        links.append({"from": order[sender], "to": order[listener], "lag": float(abs(lag[k])), "change": float(counts[k] / usual[k]), "sign": sign,
                                      "chance": float(chance[k] * tests), "extra": extra})
                        if best is None or chance[k] < best[0]:
                            best = (chance[k], order[a], order[b], counts, usual)
    links.sort(key=lambda q: q["chance"])
    # Slower: do their rates go up and down together?
    size = 20.0 if rec.duration >= 1000 else 5.0
    bins = max(10, int(rec.duration // size))
    table = np.array([np.histogram(every[k], bins=bins, range=(0, bins * size))[0] for k in order], dtype=float)
    with np.errstate(all="ignore"):
        together = np.corrcoef(table)
    np.fill_diagonal(together, np.nan)
    middle = float(np.nanmean(together))
    names = [rec.label(k) for k in order]
    ups, downs = sum(q["sign"] > 0 for q in links), sum(q["sign"] < 0 for q in links)
    said = [f"{n} neurons were compared, {n * (n - 1) // 2:,} pairs. In {size:g} ms windows their counts correlate at {round(middle, 2) + 0.0:.2f} on average."]
    said.append(f"{ups} {'pair fires' if ups == 1 else 'pairs fire'} within 5 ms of each other more often than slow changes of the rate explain, and {downs} less often." if links else
                "No pair fires within 5 ms of each other more often than slow changes of the rate explain.")
    shown = [panels.heat("Who goes up and down with whom", together, "", "", "correlation", x_names=names, y_names=names, diverging=True,
                         note=f"Correlation of spike counts in {size:g} ms windows.")]
    if best:
        _, a, b, counts, usual = best
        shown.append(panels.xy(f"The clearest pair: {rec.label(a)} and {rec.label(b)}", [panels.line("measured", lag, counts, style="steps"),
                     panels.line("explained by slow changes", lag, usual, style="dash", color="soft")], f"Delay of {rec.label(b)} after {rec.label(a)} (ms)", "How often"))
        shown.append(panels.table("Quick links", ["From", "To", "", "Delay (ms)", "Compared with chance", "Extra spikes per spike"],
                                  [[rec.label(q["from"]), rec.label(q["to"]), "excites" if q["sign"] > 0 else "inhibits", q["lag"], f"{q['change']:.1f} times", q["extra"]] for q in links[:40]]))
    return panels.analysis(_named(rec, "which neurons fire together"), said, shown,
                           key=[["Average correlation", middle, ""], ["Quick links that excite", ups, ""], ["Quick links that inhibit", downs, ""]],
                           notes=["A quick link does not prove a synapse. A third neuron that drives both can look the same.",
                                  "The test compares each delay with a smoothed version of the correlogram and corrects for the number of tests (chance below 0.01)."],
                           reference="Stark & Abeles 2009, J. Neurosci. Methods 179:90-100", tool="analyze pairs", duration=rec.duration,
                           data={"neurons": order, "correlation": together, "links": links})


# -- rhythms -----------------------------------------------------------------------------------------------------

BANDS = (("delta", 1.0, 4.0), ("theta", 4.0, 8.0), ("alpha", 8.0, 13.0), ("beta", 13.0, 30.0), ("gamma", 30.0, 80.0))


def windows(x: np.ndarray, dt: float, length: float) -> Tuple[np.ndarray, np.ndarray]:
    """The spectrum of every stretch of ``length`` ms, half overlapping: (frequencies, stretches by frequencies)."""
    n = min(x.size, max(16, int(round(length / dt))))
    step = max(1, n // 2)
    starts = np.arange(0, x.size - n + 1, step)
    shape = np.hanning(n)
    parts = x[starts[:, None] + np.arange(n)]
    parts = parts - parts.mean(axis=1, keepdims=True)
    fs = 1000.0 / dt
    power = np.abs(np.fft.rfft(parts * shape, axis=1)) ** 2 / (fs * (shape ** 2).sum())
    power[:, 1:] *= 2
    return np.fft.rfftfreq(n, 1.0 / fs), power


def background(freqs: np.ndarray, power: np.ndarray) -> Tuple[float, float]:
    """The smooth 1/f part under the peaks: (height, slope) of a straight line between logarithms.

    Peaks only ever add power, so points above the line are dropped and the line is drawn again.
    """
    x, y = np.log10(freqs), np.log10(np.maximum(power, 1e-30))
    use = np.ones(x.size, dtype=bool)
    slope = height = 0.0
    for _ in range(6):
        slope, height = np.polyfit(x[use], y[use], 1)
        off = y - (height + slope * x)
        spread = 1.4826 * float(np.median(np.abs(off[use] - np.median(off[use])))) or 1e-9
        again = off < np.median(off[use]) + 1.5 * spread
        if again.sum() < 8 or (again == use).all():
            break
        use = again
    return float(height), float(slope)


def rhythm(rec: Recording, channels: Sequence[str] = (), against: Optional[Recording] = None, low: float = 1.0, high: float = 0.0) -> Recording:
    """Which rhythms are in a signal, how strong they are, and where on the head."""
    from ..brains import scanner

    trace = _signal(rec)
    top = min(high or (45.0 if trace.name == "eeg" else 100.0), 450.0 / trace.dt)
    if trace.data.shape[1] * trace.dt < 1000:
        raise ValueError("The signal is shorter than a second, which is too short to look for rhythms")
    data = trace.data
    places = [scanner.place_of(label) for label in trace.labels] if trace.name == "eeg" else []
    on_head = [i for i, p in enumerate(places) if p]
    if len(on_head) > 8:
        data = data - data[on_head].mean(axis=0)
    length = 2000.0 if trace.data.shape[1] * trace.dt >= 8000 else trace.data.shape[1] * trace.dt / 4
    freqs, first = windows(data[0], trace.dt, length)
    keep = (freqs >= low) & (freqs <= top)
    whole = np.array([windows(row, trace.dt, length)[1].mean(axis=0) for row in data])
    chosen = _rows(rec, trace, channels)
    if not chosen:  # the channel with the clearest peak
        lift = []
        for row in whole:
            h, s = background(freqs[keep], row[keep])
            lift.append(float((np.log10(np.maximum(row[keep], 1e-30)) - h - s * np.log10(freqs[keep])).max()))
        chosen = [int(np.argmax(lift))]
    one = chosen[0]
    name = trace.labels[one] if trace.labels else "the signal"
    _, parts = windows(data[one], trace.dt, length)
    mean = parts.mean(axis=0)
    rng = np.random.default_rng(1)
    again = np.array([parts[rng.integers(0, len(parts), len(parts))].mean(axis=0) for _ in range(200)])
    lo, hi = np.percentile(again, [2.5, 97.5], axis=0)
    h, s = background(freqs[keep], mean[keep])
    line = 10 ** (h + s * np.log10(freqs[keep]))
    over = 10 * np.log10(np.maximum(mean[keep], 1e-30) / line)
    solid = 10 * np.log10(np.maximum(lo[keep], 1e-30) / line)
    f = freqs[keep]
    peaks = [k for k in range(1, f.size - 1) if over[k] >= max(over[k - 1], over[k + 1]) and over[k] > 3 and solid[k] > 1]
    peaks = sorted(peaks, key=lambda k: -over[k])
    kept: List[int] = []
    for k in peaks:
        if all(abs(f[k] - f[j]) > max(2.0, 0.2 * f[j]) for j in kept):
            kept.append(k)
    kept = kept[:4]
    unit = f"{trace.unit}²/Hz" if trace.unit else "power"
    lines = [panels.line(name, f, mean[keep], low=lo[keep], high=hi[keep])]
    said, key = [], []
    if kept:
        band = next((b for b, a, z in BANDS if a <= f[kept[0]] < z), "")
        said.append(f"{name[0].upper() + name[1:]} has a rhythm at {f[kept[0]]:.1f} Hz" + (f", in the {band} band," if band else "") + f" that stands {over[kept[0]]:.0f} dB above the background.")
        key += [["Main rhythm", float(f[kept[0]]), "Hz"], ["Above the background", float(over[kept[0]]), "dB"]]
        if len(kept) > 1:
            said.append("It also has weaker ones at " + " and ".join(f"{f[k]:.1f}" for k in kept[1:3]) + " Hz.")
    else:
        said.append(f"{name[0].upper() + name[1:]} has no rhythm that stands out from the background.")
    key.append(["Slope of the background", s, "per decade"])
    shares = {b: float(mean[(freqs >= a) & (freqs < z)].sum() / max(mean[keep].sum(), 1e-30)) for b, a, z in BANDS if a < top}
    found: Dict[str, Any] = {"channel": name, "peaks": [[float(f[k]), float(over[k])] for k in kept], "slope": s, "bands": shares, "freqs": f, "power": mean[keep]}
    if against is not None:
        other = _signal(against)
        ob = other.data - other.data[on_head].mean(axis=0) if len(on_head) > 8 and other.data.shape == trace.data.shape else other.data
        idx = next((i for i, label in enumerate(other.labels) if label == name), min(one, ob.shape[0] - 1))
        of, op = windows(ob[idx], other.dt, length)
        ok = (of >= low) & (of <= top)
        lines.append(panels.line(f"{against.name}", of[ok], op.mean(axis=0)[ok]))
        lines[0]["name"] = rec.name
        target = kept[0] if kept else int(np.argmax(over))
        a, z = max(low, f[target] - 1.5), f[target] + 1.5
        mine, theirs = (float(p[:, (q >= a) & (q <= z)].sum(axis=1).mean()) for q, p in ((freqs, parts), (of, op)))
        p_value = _shuffle(parts[:, (freqs >= a) & (freqs <= z)].sum(axis=1), op[:, (of >= a) & (of <= z)].sum(axis=1))
        said.append(f"Around {f[target]:.1f} Hz it is {mine / max(theirs, 1e-30):.1f} times as strong as in {against.name}" +
                    (f" (a difference that chance makes with p = {p_value:.3g})." if p_value > 0.0005 else " (chance does that less than once in 2,000 tries)."))
        key.append([f"Compared with {against.name}", mine / max(theirs, 1e-30), "times"])
        found["against"] = {"name": against.name, "ratio": mine / max(theirs, 1e-30), "p": p_value}
    shown = [panels.xy("Power at each frequency", [*lines, panels.line("background", f, line, style="dash", color="soft")], "Frequency (Hz)", unit, log_y=True, log_x=False,
                       note=f"Average over {len(parts)} stretches of {length / 1000:g} s. The band holds 95% of what other draws of these stretches give.")]
    steps = max(1, len(parts) // 300)
    grid = 10 * np.log10(np.maximum(parts[::steps][:, keep], 1e-30) / line)
    shown.append(panels.heat("The same over time", grid.T, "Time (s)", "Frequency (Hz)", "dB above the background", xs=(np.arange(grid.shape[0]) * steps * length / 2 + length / 2) / 1000.0, ys=f,
                             limits=(0, float(np.percentile(grid, 99.5)))))
    shown.append(panels.bars("Share of the power in each band", [f"{b} {a:g}-{z:g} Hz" for b, a, z in BANDS if a < top], [100 * v for v in shares.values()], "%"))
    if len(on_head) > 8:
        a, z = (max(low, f[kept[0]] - 1.5), f[kept[0]] + 1.5) if kept else (8.0, 13.0)
        power = whole[:, (freqs >= a) & (freqs <= z)].sum(axis=1) * (freqs[1] - freqs[0])
        shown.insert(1, scalp_map(f"Where the {(a + z) / 2:.0f} Hz rhythm is", [places[i] for i in on_head], power[on_head], f"{trace.unit}²",
                                  note="Seen from above, with the nose at the top. Between the electrodes the value is interpolated."))
        far = [places[i] for i in np.array(on_head)[np.argsort(-power[on_head])[:3]]]
        said.append(f"It is strongest at {', '.join(far)}.")
        found["strongest"] = far
        if a < 4 and all(p.upper().startswith(("FP", "AF")) for p in far[:2]):
            said.append("Slow waves at the forehead mostly come from blinks and moving eyes, not from the brain.")
    return panels.analysis(_named(rec, f"rhythms of {name}" if against is None else f"rhythms, compared with {against.name}"), said, shown, key=key, tool="analyze rhythm",
                           duration=rec.duration, data=found, reference="Donoghue et al. 2020, Nature Neuroscience 23:1655-1665 (rhythms and background)",
                           notes=["Each channel is measured against the average of all electrodes."] if len(on_head) > 8 else [])


def _shuffle(a: np.ndarray, b: np.ndarray, tries: int = 2000) -> float:
    """How often shuffling the labels gives a difference this large. Every second stretch is used, because neighbours overlap."""
    a, b = a[::2], b[::2]
    rng = np.random.default_rng(1)
    pool = np.log(np.concatenate([a, b]) + 1e-30)
    real = abs(pool[: a.size].mean() - pool[a.size:].mean())
    more = sum(abs(q[: a.size].mean() - q[a.size:].mean()) >= real for q in (rng.permutation(pool) for _ in range(tries)))
    return (more + 1) / (tries + 1)


def scalp_map(title: str, names: Sequence[str], values: np.ndarray, unit: str, *, note: str = "", diverging: bool = False, size: int = 67) -> Dict[str, Any]:
    """A map of the head from above, with spherical splines between the electrodes (Perrin et al. 1989)."""
    from ..brains.scanner import places

    at = np.array([places()[n] for n in names])
    values = np.asarray(values, dtype=float)

    def smooth(cosine: np.ndarray) -> np.ndarray:
        x = np.clip(cosine, -1, 1)
        before, here, total = np.ones_like(x), x, np.zeros_like(x)
        for n in range(1, 21):
            total += (2 * n + 1) / (n * (n + 1)) ** 4 * here
            before, here = here, ((2 * n + 1) * x * here - n * before) / (n + 1)
        return total / (4 * np.pi)

    n = len(names)
    system = np.ones((n + 1, n + 1))
    system[:n, :n] = smooth(at @ at.T) + 1e-6 * np.eye(n)
    system[n, n] = 0.0
    weights = np.linalg.solve(system, np.append(values, 0.0))
    line = np.linspace(-1.12, 1.12, size)
    X, Y = np.meshgrid(line, line)
    r = np.hypot(X, Y)  # distance on paper is the angle from the top of the head; the rim is just below the ears
    angle, turn = r * np.pi / 2, np.arctan2(Y, X)
    points = np.stack([np.sin(angle) * np.cos(turn), np.sin(angle) * np.sin(turn), np.cos(angle)], axis=-1)
    grid = smooth(points @ at.T) @ weights[:n] + weights[n]
    grid = np.where(r <= 1.1, grid, np.nan)
    flat = np.arccos(np.clip(at[:, 2], -1, 1)) / (np.pi / 2)
    where = np.arctan2(at[:, 1], at[:, 0])
    seen = flat <= 1.09  # the few electrodes below the ears count, but lie outside the drawing
    if not seen.all():
        note = f"{note} {', '.join(n for n, s in zip(names, seen) if not s)} lie lower and are not drawn.".strip()
    limits = None if diverging else (float(min(values.min(), np.nanmin(grid))) if values.min() < 0 else 0.0, float(values.max()))
    out = panels.heat(title, np.maximum(grid, 0) if values.min() >= 0 else grid, "", "", unit, xs=line, ys=line, diverging=diverging, limits=limits, note=note)
    out["head"] = [[n_, round(float(a), 4), round(float(b), 4), float(f"{v:.4g}")] for n_, a, b, v, s in zip(names, flat * np.cos(where), flat * np.sin(where), values, seen) if s]
    return out


# -- events ---------------------------------------------------------------------------------------------------------


def trigger(rec: Recording, times: Optional[Dict[str, np.ndarray]] = None, *, neuron: Optional[int] = None, channels: Sequence[str] = (), before: float = 200.0,
            after: float = 800.0) -> Recording:
    """What happens around events: spikes counted, or signals averaged, from ``before`` to ``after`` each one."""
    if times is None and neuron is not None:
        if not 0 <= neuron < rec.units:
            raise ValueError(f"There are only {rec.units} neurons, numbered from 0")
        times = {f"spikes of {rec.label(neuron)}": rec.train(neuron)}
    if times is None:
        marked = rec.meta.get("events") or []
        times = {}
        for row in marked:
            times.setdefault(str(row[2]), []).append(float(row[0]))  # type: ignore[attr-defined]
        times = {k: np.array(v) for k, v in times.items()}
    times = {k: t[(t >= before) & (t <= rec.duration - after)] for k, t in times.items()}
    times = {k: t for k, t in times.items() if t.size >= 3}
    if not times:
        raise ValueError("I found no events that happen at least three times. Name them with --at, --file or --neuron")
    if len(times) > 4:
        times = dict(sorted(times.items(), key=lambda q: -q[1].size)[:4])
    shown: List[Dict[str, Any]] = []
    said: List[str] = []
    key: List[List[Any]] = []
    found: Dict[str, Any] = {"events": {k: int(t.size) for k, t in times.items()}}
    counts = ", ".join(f"{t.size} × {k}" for k, t in times.items())
    own = neuron is not None
    if rec.spike_times.size and not own:
        width = max(1.0, (before + after) / 100)
        edges = np.arange(-before, after + width / 2, width)
        lines = []
        for k, t in times.items():
            table = np.array([np.histogram(rec.spike_times - e, bins=edges)[0] for e in t]) / width * 1000.0 / rec.units
            mean, error = table.mean(axis=0), table.std(axis=0, ddof=1) / math.sqrt(t.size)
            middle = (edges[:-1] + edges[1:]) / 2
            lines.append(panels.line(k, middle, mean, low=mean - error, high=mean + error))
            quiet = mean[middle < 0]
            limit = quiet.mean() + 3 * max(quiet.std(ddof=1), 1e-9)
            up = np.flatnonzero((middle > 0) & (mean > limit))
            peak = int(np.argmax(np.where(middle > 0, mean, -np.inf)))
            if up.size:
                said.append(f"After {k} the rate rises from {quiet.mean():.3g} to {mean[peak]:.3g} spikes per second, first at {middle[up[0]]:.0f} ms, most at {middle[peak]:.0f} ms.")
                key += [[f"First response, {k}", float(middle[up[0]]), "ms"], [f"Peak, {k}", float(mean[peak]), "Hz"]]
            else:
                said.append(f"After {k} the rate does not rise clearly above its usual {quiet.mean():.3g} spikes per second.")
        shown.append(panels.xy("Firing rate around the event", lines, "Time from the event (ms)", "Spikes per second and neuron", marks=[{"x": 0, "label": "event"}],
                               note=f"{counts}. The band is one standard error."))
        first = next(iter(times.values()))[:120]
        busy = int(np.argmax([s.size for s in rec.trains()]))
        train = rec.train(busy)
        shown.append(panels.raster(f"Spikes of {rec.label(busy)}, one line for each event", [train[(train > e - before) & (train < e + after)] - e for e in first], span=(-before, after), x="Time from the event (ms)"))
    signals = [t for t in rec.traces if t.name in ("current", "injected", "synaptic current")] if own else [q for q in rec.traces if q.name in ("eeg", "lfp", "signal", "activity", "voltage")]
    for trace in signals[:2]:
        if own and trace.name == "current" and np.ptp(trace.data) == 0:
            continue
        rows = _rows(rec, trace, channels) if channels else [_default_channel(trace)] if not own else [min(neuron or 0, trace.data.shape[0] - 1)]
        for row in rows[:4]:
            lines = []
            clock = np.arange(-int(before / trace.dt), int(after / trace.dt) + 1)
            x = trace.data[row]
            for k, t in times.items():
                at = np.rint((t - trace.start) / trace.dt).astype(int)
                at = at[(at + clock[0] >= 0) & (at + clock[-1] < x.size)]
                if at.size < 3:
                    continue
                cut = x[at[:, None] + clock]
                if not own:  # against the time just before the event
                    cut = cut - cut[:, clock < 0].mean(axis=1, keepdims=True)
                mean, error = cut.mean(axis=0), cut.std(axis=0, ddof=1) / math.sqrt(at.size)
                lines.append(panels.line(k, clock * trace.dt, mean, low=mean - error, high=mean + error))
                k_top = int(np.argmax(np.abs(mean - (mean.mean() if own else 0))))
                where = trace.labels[row] if trace.labels and trace.labels[row] else trace.name
                key.append([f"Largest at {where}, {k}"[:44], float(clock[k_top] * trace.dt), "ms"])
                found.setdefault("averages", {})[f"{trace.name} {where} {k}"] = {"time": clock * trace.dt, "mean": mean}
            if lines and not (own and max(np.ptp([v for v in q["y"] if v is not None]) for q in lines) < 1e-9):
                label = trace.labels[row] if trace.labels and trace.labels[row] else trace.name
                shown.append(panels.xy(f"Average {'of the ' + trace.name + ' before and after a spike' if own else 'signal at ' + label}", lines, "Time from the event (ms)", trace.unit,
                                       marks=[{"x": 0, "label": "event"}], note=f"{counts}. The band is one standard error."))
        if not own and trace.name in ("eeg", "lfp", "activity", "signal") and before + after >= 1000:
            more, words = _rhythms_around(trace, rows[0], times, before, after)
            shown, said = shown + more, said + words
    if not shown:
        raise ValueError("There is nothing to average in this recording")
    if not said:
        said.append(f"Averages around {counts}.")
        if own:
            said.append("What the current looked like just before a spike is what this neuron looks for in its input.")
    return panels.analysis(_named(rec, "what happens around " + ("each spike" if own else "events")), said, shown, key=key[:6], tool="analyze trigger", duration=rec.duration, data=found)


def _rhythms_around(trace: Trace, row: int, times: Dict[str, np.ndarray], before: float, after: float) -> Tuple[List[Dict[str, Any]], List[str]]:
    """How the rhythms swell and fade around an event, against the time before it (Morlet wavelets)."""
    fs = 1000.0 / trace.dt
    freqs = np.geomspace(max(3.0, 3000.0 / (before + after)), min(45.0, 0.4 * fs), 28)
    x = trace.data[row] - trace.data[row].mean()
    n = int(2 ** math.ceil(math.log2(x.size + fs * 4)))
    F, axis = np.fft.fft(x, n), np.fft.fftfreq(n, 1.0 / fs)
    skip = max(1, int((before + after) / trace.dt / 160))
    clock = np.arange(-int(before / trace.dt), int(after / trace.dt) + 1, skip)
    ms = clock * trace.dt
    late = (ms > min(500.0, 0.25 * after)) & (ms < 0.9 * after)
    grids: Dict[str, List[np.ndarray]] = {k: [] for k in times}
    change: Dict[str, List[np.ndarray]] = {k: [] for k in times}
    for f in freqs:
        cycles = min(7.0, max(3.0, f / 2.5))
        size = np.abs(np.fft.ifft(F * np.exp(-0.5 * ((axis - f) * cycles / f) ** 2) * (axis > 0)))[: x.size] ** 2
        for k, t in times.items():
            at = np.rint((t - trace.start) / trace.dt).astype(int)
            at = at[(at + clock[0] >= 0) & (at + clock[-1] < x.size)]
            cut = size[at[:, None] + clock]
            quiet = cut[:, ms < -0.1 * before].mean(axis=1)
            grids[k].append(10 * np.log10(cut.mean(axis=0) / max(quiet.mean(), 1e-30)))
            if 8 <= f <= 30:
                change[k].append(np.log10(np.maximum(cut[:, late].mean(axis=1), 1e-30) / np.maximum(quiet, 1e-30)))
    top = min(8.0, float(np.percentile(np.abs([g for v in grids.values() for g in v]), 99)))
    where = trace.labels[row] if trace.labels and trace.labels[row] else trace.name
    words = []
    for k, rows in change.items():
        each = 10 * np.mean(rows, axis=0)
        mean, error = float(each.mean()), float(each.std(ddof=1) / math.sqrt(each.size))
        words.append(f"After {k}, the 8-30 Hz rhythms at {where} {'weaken' if mean < 0 else 'grow'} by {abs(mean):.1f} dB" +
                     (f" (standard error {error:.1f})." if abs(mean) > 2 * error else f", which is within chance (standard error {error:.1f})."))
    return [panels.heat(f"Rhythms at {where} around {k}", np.array(v), "Time from the event (ms)", "Frequency (Hz)", "dB", xs=ms, y_names=[f"{f:.0f}" for f in freqs],
                        diverging=True, limits=(-top, top), note=f"Stronger or weaker than before the event, average of {times[k].size}.") for k, v in list(grids.items())[:3]], words


def _default_channel(trace: Trace) -> int:
    from ..brains.scanner import place_of

    names = [place_of(x) for x in trace.labels]
    return names.index("Cz") if "Cz" in names else 0


# -- populations ------------------------------------------------------------------------------------------------------


def crowd(rec: Recording, width: float = 20.0) -> Recording:
    """How many things a population does at once: its main patterns and the path it takes through them."""
    trace = next((t for t in rec.traces if t.name in ("activity", "eeg") and t.data.shape[0] >= 5), None)
    if rec.units >= 5 and rec.spike_times.size:
        step = max(1.0, width / 4)
        bins = max(20, int(rec.duration / step))
        table = np.array([np.histogram(t, bins=bins, range=(0, bins * step))[0] for t in rec.trains()], dtype=float) / step * 1000.0
        bell = np.exp(-0.5 * (np.arange(-12, 13) * step / width) ** 2)
        table = np.array([np.convolve(row, bell / bell.sum(), mode="same") for row in table])
        clock, names, unit = (np.arange(bins) + 0.5) * step, [rec.label(k) for k in range(rec.units)], "neurons"
    elif trace is not None:
        skip = max(1, trace.data.shape[1] // 6000)
        table, clock, names, unit = trace.data[:, ::skip], trace.times[::skip], trace.labels, "channels"
    else:
        raise ValueError("This needs at least five neurons or channels")
    live = table.std(axis=1) > 0
    if live.sum() < 5:
        raise ValueError("Fewer than five of them ever change")
    # Loud ones count more, but not without limit: divide by the size plus a little (Churchland et al. 2012).
    rows = table[live]
    soft = np.ptp(rows, axis=1) + (5.0 if unit == "neurons" else 1e-3 * np.ptp(rows, axis=1).max())
    z = (rows - rows.mean(axis=1, keepdims=True)) / soft[:, None]
    u, size, path = np.linalg.svd(z, full_matrices=False)
    share = size ** 2 / (size ** 2).sum()
    dims = float(1.0 / (share ** 2).sum())
    need = int(np.searchsorted(np.cumsum(share), 0.9) + 1)
    # What would independent neurons give? Shift each one in time and look again.
    rng = np.random.default_rng(1)
    chance = []
    for _ in range(10):
        moved = np.array([np.roll(row, rng.integers(row.size)) for row in z])
        s = np.linalg.svd(moved, compute_uv=False)
        chance.append(s ** 2 / (s ** 2).sum())
    usual = np.percentile(chance, 95, axis=0)
    real = int(np.argmax(share <= usual)) if (share <= usual).any() else share.size
    low = size[:3, None] * path[:3]
    top = min(12, share.size)
    kept = np.array(names if len(names) == table.shape[0] else [str(k) for k in range(table.shape[0])], dtype=object)[live]
    parts = [panels.line(f"pattern {k + 1}", clock, low[k]) for k in range(min(3, low.shape[0]))]
    heavy = np.argsort(-np.abs(u[:, 0]))[:12]
    said = [f"{int(live.sum())} {unit} move along about {dims:.1f} independent directions; {need} patterns hold 90% of what they do.",
            f"{real} pattern{'s are' if real != 1 else ' is'} stronger than independent {unit} would give." if real else f"No pattern is stronger than independent {unit} would give: they do not move together."]
    shown = [panels.xy("The path through the two main patterns", [panels.line("activity", low[0], low[1])], f"Pattern 1 ({share[0]:.0%})", f"Pattern 2 ({share[1]:.0%})", square=True,
                       note="Each moment of the recording is a point. A ring is a rhythm; separate clouds are separate states."),
             panels.xy("The main patterns over time", parts, "Time (ms)", "size"),
             panels.bars("How much each pattern explains", [str(k + 1) for k in range(top)], [100 * share[:top], 100 * usual[:top]], "%", x="pattern", names=["measured", f"independent {unit}"]),
             panels.bars("Who makes up pattern 1", [str(kept[k]) for k in heavy], u[heavy, 0], "weight")]
    return panels.analysis(_named(rec, "patterns of the whole population"), said, shown, key=[["Directions", dims, ""], ["Patterns for 90%", need, ""], ["Stronger than chance", real, ""]],
                           tool="analyze crowd", duration=rec.duration, reference="Cunningham & Yu 2014, Nature Neuroscience 17:1500-1509",
                           data={"share": share, "chance": usual, "dimensions": dims, "path": low[:, :: max(1, low.shape[1] // 500)] if low.shape[0] < low.shape[1] else low[:: max(1, low.shape[0] // 500)]})
