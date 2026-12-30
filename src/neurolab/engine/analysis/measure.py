"""Measure activity, then say what it means in plain words."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..recording import Recording, Trace


def intervals(train: np.ndarray) -> np.ndarray:
    return np.diff(np.sort(train))


def find_bursts(train: np.ndarray, gap: Optional[float] = None) -> List[np.ndarray]:
    """Split a spike train into bursts of two or more spikes.

    Without ``gap`` the split falls in the widest break between short and long
    intervals. If the intervals form a single cluster there are no bursts.
    """
    isi = intervals(train)
    if isi.size < 2:
        return []
    if gap is None:
        ranked = np.sort(isi)
        ratios = ranked[1:] / np.maximum(ranked[:-1], 1e-9)
        cut = int(np.argmax(ratios))
        if ratios[cut] < 2.0 or ranked[cut] > 40.0:
            return []
        gap = float(np.sqrt(ranked[cut] * ranked[cut + 1]))
    pieces = np.split(np.sort(train), np.flatnonzero(isi > gap) + 1)
    return [piece for piece in pieces if piece.size >= 2]


def measure_train(train: np.ndarray, duration: float) -> Dict[str, Any]:
    """Numbers and a pattern name for one neuron."""
    train = np.sort(np.asarray(train, dtype=float))
    isi = intervals(train)
    out: Dict[str, Any] = {
        "spikes": int(train.size),
        "rate_hz": 1000.0 * train.size / duration if duration > 0 else 0.0,
        "first_spike_ms": float(train[0]) if train.size else None,
        "isi_mean_ms": float(isi.mean()) if isi.size else None,
        "isi_cv": float(isi.std() / isi.mean()) if isi.size >= 2 else None,
        "adaptation": float(np.mean(isi[-min(3, isi.size):]) / isi[0]) if isi.size >= 2 else None,
        "bursts": 0, "spikes_per_burst": None,
    }
    bursts = find_bursts(train)
    repeating = len(bursts) >= 3 and sum(b.size for b in bursts) >= 0.6 * train.size
    if bursts:
        out["bursts"] = len(bursts)
        out["spikes_per_burst"] = float(np.mean([b.size for b in bursts]))
    out["pattern"] = _name_pattern(train, isi, bursts, repeating, duration)
    return out


def _name_pattern(train: np.ndarray, isi: np.ndarray, bursts: List[np.ndarray], repeating: bool,
                  duration: float) -> str:
    if train.size == 0:
        return "silent"
    if train.size == 1:
        return "single spike"
    if repeating:
        return "bursting"
    if duration - train[-1] > max(4.0 * float(isi.max()), 0.25 * duration):
        return "transient"
    if len(bursts) == 1 and bursts[0][0] == train[0] and train.size - bursts[0].size >= 2:
        return "initial burst"
    if isi.size < 3:
        return "tonic"
    tail = isi[1:]
    trend = float(np.mean(isi[-min(3, isi.size):]) / isi[0])
    late_cv = float(tail.std() / tail.mean())
    moves = np.abs(np.diff(isi)).sum()
    wander = moves / max(abs(isi[-1] - isi[0]), 1e-9)
    if late_cv > 0.25 and wander > 4.0:
        return "irregular"
    if trend > 1.25:
        return "adapting"
    if trend < 0.8:
        return "accelerating"
    return "irregular" if late_cv > 0.25 else "tonic"


def population(rec: Recording) -> Dict[str, Any]:
    """Rate, irregularity, synchrony and rhythm of a group of neurons."""
    settle = min(100.0, rec.duration / 2)  # leave out the start-up transient
    keep = rec.spike_times >= settle
    span = max(rec.duration - settle, 1e-9)
    times, ids = rec.spike_times[keep], rec.spike_ids[keep]
    spread = [intervals(t) for t in Recording("", rec.duration, times, ids, rec.units).trains()]
    cvs = [i.std() / i.mean() for i in spread if i.size >= 3]

    def counts(width: float) -> np.ndarray:
        bins = max(1, int(span / width))
        return np.histogram(times, bins=bins, range=(settle, settle + bins * width))[0]

    coarse = counts(5.0)
    # How far the group's rate swings beyond what chance alone would give:
    # 0 means independent neurons, 1 or more means they fire in waves.
    extra = max(float(coarse.var() - coarse.mean()), 0.0)
    rhythm, share = dominant_frequency(counts(1.0), 1.0, low=4.0, high=450.0)
    out: Dict[str, Any] = {
        "neurons": rec.units, "spikes": int(rec.spike_times.size),
        "rate_hz": 1000.0 * times.size / span / max(rec.units, 1),
        "active_fraction": float(np.unique(ids).size / rec.units) if rec.units else 0.0,
        "isi_cv": float(np.mean(cvs)) if cvs else None,
        "synchrony": extra ** 0.5 / float(coarse.mean()) if coarse.mean() > 0 else 0.0,
        "rhythm_hz": rhythm if share > 0.18 else None,
    }
    if rec.groups:
        out["groups"] = {
            name: 1000.0 * int(((ids >= lo) & (ids < hi)).sum()) / span / max(hi - lo, 1)
            for name, lo, hi in rec.groups
        }
    return out


def spectrum(signal: np.ndarray, dt_ms: float) -> Tuple[np.ndarray, np.ndarray]:
    """Welch power spectrum: frequencies in Hz, power per Hz."""
    x = np.asarray(signal, dtype=float)
    size = min(x.size, max(64, int(2000.0 / dt_ms)))
    if size < 8:
        return np.empty(0), np.empty(0)
    window = np.hanning(size)
    fs = 1000.0 / dt_ms
    chunks = [x[i:i + size] for i in range(0, x.size - size + 1, max(1, size // 2))]
    power = np.mean([np.abs(np.fft.rfft((c - c.mean()) * window)) ** 2 for c in chunks], axis=0)
    return np.fft.rfftfreq(size, 1.0 / fs), 2.0 * power / (fs * (window ** 2).sum())


def dominant_frequency(signal: np.ndarray, dt_ms: float, low: float = 1.0,
                       high: float = 200.0) -> Tuple[Optional[float], float]:
    """Strongest rhythm, and the share of power within 2 Hz of it."""
    freqs, power = spectrum(signal, dt_ms)
    band = (freqs >= low) & (freqs <= high)
    if not band.any() or power[band].sum() <= 0:
        return None, 0.0
    peak = freqs[band][int(np.argmax(power[band]))]
    near = band & (np.abs(freqs - peak) <= 2.0)
    return float(peak), float(power[near].sum() / power[band].sum())


BANDS = (("delta", 1, 4), ("theta", 4, 8), ("alpha", 8, 13), ("beta", 13, 30), ("gamma", 30, 80))


def band_of(frequency: float) -> str:
    return next((name for name, lo, hi in BANDS if lo <= frequency < hi), "")


def measure(rec: Recording) -> Dict[str, Any]:
    """Every number worth reporting about a recording."""
    out: Dict[str, Any] = {"duration_ms": round(rec.duration, 6), "units": rec.units}
    kind = rec.meta.get("kind", "")
    if kind == "brain":
        signal = rec.trace("activity")
        settled = signal.data[:, int(min(1000.0, rec.duration / 4) / signal.dt):]
        rows = [dominant_frequency(row, signal.dt) for row in settled]
        # Leave slow drifts out, so that "strongest" means the largest waves.
        window = max(1, min(int(1000.0 / signal.dt), settled.shape[1] // 2))
        padded = np.cumsum(np.pad(settled, ((0, 0), (1, 0))), axis=1)
        drift = (padded[:, window:] - padded[:, :-window]) / window
        half = (settled.shape[1] - drift.shape[1]) // 2
        strength = (settled[:, half:half + drift.shape[1]] - drift).std(axis=1)
        found = [f for f, _ in rows if f is not None]
        middle, share = dominant_frequency(settled.mean(axis=0), signal.dt)
        awake = settled[strength > 1e-9]  # a region that was switched off moves with nobody
        corr = np.corrcoef(awake) if len(awake) > 1 else np.eye(1)
        upper = corr[np.triu_indices_from(corr, 1)]
        out.update({
            "regions": settled.shape[0], "rhythm_hz": float(np.median(found)) if found else None,
            "whole_brain_hz": middle, "whole_brain_share": share,
            "amplitude_mv": float(strength.mean()),
            "coherence": float(upper.mean()) if upper.size else 0.0,
            "strongest": [signal.labels[i] for i in np.argsort(strength)[::-1][:3]] if signal.labels else [],
        })
        return out
    if kind == "analysis":
        out["key"] = rec.meta.get("key") or []
        return out
    if kind == "connectome":
        out["key"] = rec.meta.get("key") or []
        if rec.units:
            out["population"] = population(rec)
        return out
    if rec.units == 0:
        return out
    if kind == "circuit":
        cells = [g for g in rec.groups if g[0] not in rec.meta["circuit"]["inputs"]]
        last = max(hi for _, _, hi in cells)  # the inputs come after the neurons
        keep = rec.spike_ids < last
        core = Recording(rec.name, rec.duration, rec.spike_times[keep], rec.spike_ids[keep], last, groups=cells, unit_labels=rec.unit_labels[:last])
        out["population"] = population(core)
        if last <= 4:
            out["neurons"] = [{"label": core.label(i), **measure_train(t, rec.duration)} for i, t in enumerate(core.trains())]
        out["learned"] = [_how_it_learned(row) for row in rec.meta.get("learned") or []]
        return out
    if kind == "network" or (rec.units > 24 and not rec.meta.get("sweep")):
        out["population"] = population(rec)
        return out
    out["neurons"] = [
        {"label": rec.label(i), **measure_train(train, rec.duration)} for i, train in enumerate(rec.trains())
    ]
    sweep = rec.meta.get("sweep")
    if sweep and len(sweep.get("values", [])) == rec.units:
        out["sweep"] = {"name": sweep["name"], "unit": sweep.get("unit", ""), "values": list(sweep["values"]),
                        "rates": [row["rate_hz"] for row in out["neurons"]],
                        "patterns": [row["pattern"] for row in out["neurons"]]}
    return out


def _how_it_learned(row: Dict[str, Any]) -> Dict[str, Any]:
    """The share of synapses that ended in the weakest and the strongest tenth of their range."""
    def ends(counts: List[int]) -> Tuple[float, float]:
        tenth, total = max(1, len(counts) // 10), max(1, sum(counts))
        return sum(counts[:tenth]) / total, sum(counts[-tenth:]) / total

    def middle(counts: List[int]) -> float:
        return float((np.arange(len(counts)) + 0.5) @ np.asarray(counts, dtype=float) / max(1, sum(counts)) / len(counts))

    weak, strong = ends(row["after"])
    return {"name": row["name"], "weak": weak, "strong": strong, "mean_before": middle(row["before"]) * row["max"],
            "mean_after": middle(row["after"]) * row["max"]}


PATTERN_WORDS = {
    "silent": "never fires",
    "single spike": "fires once, then stays quiet",
    "tonic": "fires at an even rhythm",
    "adapting": "starts fast, then slows down",
    "accelerating": "starts slowly, then speeds up",
    "bursting": "fires in repeating bursts",
    "initial burst": "opens with a burst, then fires single spikes",
    "irregular": "fires irregularly",
    "transient": "fires briefly, then stops",
}


def describe(rec: Recording, numbers: Optional[Dict[str, Any]] = None) -> List[str]:
    """A few sentences a newcomer can follow."""
    if rec.meta.get("kind") in ("analysis", "connectome"):
        return list(rec.meta.get("summary") or [])
    m = numbers or measure(rec)
    if "regions" in m:
        lines = []
        if m["rhythm_hz"]:
            band = band_of(m["rhythm_hz"])
            lines.append(f"The regions swing at about {m['rhythm_hz']:.1f} Hz" + (f", in the {band} band." if band else "."))
        c = m["coherence"]
        lines.append("They move almost as one." if c > 0.6 else
                     "Neighbouring regions partly move together." if c > 0.15 else
                     "Each region mostly follows its own rhythm.")
        if m["strongest"]:
            lines.append("Strongest activity: " + ", ".join(m["strongest"]) + ".")
        return lines
    if "population" in m:
        p = m["population"]
        lines = [f"{p['neurons']:,} neurons fire {p['rate_hz']:.1f} times a second on average."]
        if p["spikes"] == 0:
            return ["The network is silent."]
        if rec.meta.get("kind") == "circuit":
            rates = [f"{name} {rate:.1f}" for name, rate in (p.get("groups") or {}).items()]
            if len(rates) > 1:
                lines = ["Spikes per second and neuron: " + ", ".join(rates) + "."]
            else:
                lines = [f"{p['neurons']:,} neuron{'s fire' if p['neurons'] > 1 else ' fires'} {p['rate_hz']:.1f} times a second" + (" on average." if p["neurons"] > 1 else ".")]
        if p["isi_cv"] is not None:
            cv = p["isi_cv"]
            lines.append("Each neuron's timing is irregular, as in a waking cortex." if cv > 0.7 else
                         "Each neuron's timing wobbles around a beat." if cv > 0.3 else
                         "Each neuron keeps an almost perfect beat.")
        if p["neurons"] > 4:
            lines.append("The group fires in waves." if p["synchrony"] > 0.7 else
                         "The group's activity stays steady; there are no big waves.")
        if p["rhythm_hz"]:
            lines.append(f"The group as a whole has a rhythm of about {p['rhythm_hz']:.0f} Hz.")
        for row in m.get("learned") or []:
            moved = row["mean_after"] / max(row["mean_before"], 1e-12) - 1.0
            lines.append(f"The synapses '{row['name']}' learned: their mean weight changed by {moved:+.0%}, and {row['weak'] + row['strong']:.0%} "
                         f"of them ended near zero or near their maximum.")
        return lines + list(rec.meta.get("extra_sentences") or [])
    if "sweep" in m:
        return _describe_sweep(m["sweep"])
    lines, rows = [], m.get("neurons", [])
    if len(rows) > 6 and (mute := sum(row["spikes"] == 0 for row in rows)) > 1:  # one line for all the quiet ones
        lines.append(f"{'None' if mute == len(rows) else mute} of the {len(rows)} {'ever fires' if mute == len(rows) else 'stay silent'}.")
        rows = [row for row in rows if row["spikes"]]
    for row in rows[:12]:
        who = row["label"][:1].upper() + row["label"][1:] if len(m["neurons"]) > 1 else "The neuron"
        text = f"{who} {PATTERN_WORDS[row['pattern']]}"
        if row["spikes"] > 1:
            text += f": {row['spikes']} spikes, {row['rate_hz']:.1f} per second"
            if row["pattern"] == "bursting":
                text += f", about {row['spikes_per_burst']:.1f} per burst"
        elif row["spikes"] == 1:
            text += f", at {row['first_spike_ms']:.0f} ms"
        lines.append(text + ".")
    if not lines and rec.traces:
        t: Trace = rec.traces[0]
        lines.append(f"{t.data.shape[0]} signal{'s' if t.data.shape[0] != 1 else ''} of '{t.name}', "
                     f"from {np.nanmin(t.data):.3g} to {np.nanmax(t.data):.3g} {t.unit}".rstrip() + ".")
    return lines or ["The recording is empty."]


def _describe_sweep(sweep: Dict[str, Any]) -> List[str]:
    values, rates, patterns = sweep["values"], sweep["rates"], sweep["patterns"]
    unit = f" {sweep['unit']}" if sweep["unit"] not in ("", "a.u.") else ""
    name = sweep["name"]
    if not any(rates):
        return [f"The neuron never fires for any {name} from {values[0]:g} to {values[-1]:g}{unit}."]
    lines = []
    order = np.argsort(values)
    silent = [values[i] for i in order if rates[i] == 0]
    active = [values[i] for i in order if rates[i] > 0]
    if silent and max(silent) < min(active):
        lines.append(f"The neuron starts firing between {name} = {max(silent):g} and {min(active):g}{unit}.")
    best = int(np.argmax(rates))
    lines.append(f"It fires fastest at {name} = {values[best]:g}{unit}: {rates[best]:.1f} spikes per second.")
    kinds = []
    for i in order:
        if patterns[i] not in kinds:
            kinds.append(patterns[i])
    if len(kinds) > 1:
        lines.append("Its behaviour changes along the way: " + ", then ".join(kinds) + ".")
    return lines
