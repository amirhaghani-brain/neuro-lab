"""Reading a brain signal: which of a few things a person did, or how a hand moved.

Three jobs, each scored only on data that the decoder has never seen:

* ``choices`` on EEG or field potentials: spatial filters that find the channels whose rhythms differ
  (common spatial patterns), then a linear rule.
* ``choices`` on spikes: counts after the event, and a rule that takes neurons as independent.
* ``movement`` on spikes: three ways to follow a hand, from the population vector to a Kalman filter.

How likely the same score is by luck is found by shuffling the answers and doing everything again.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import panels
from ..recording import Recording, Trace

Progress = Optional[Callable[[float], None]]
QUIET = {"rest", "t0", "baseline"}


# -- events and folds ---------------------------------------------------------------------------------------------


def _classes(rec: Recording, times: Optional[Dict[str, np.ndarray]], between: Sequence[str]) -> Tuple[List[str], np.ndarray, np.ndarray]:
    """The names, and for every event its time and its name."""
    if times is None:
        times = {}
        for row in rec.meta.get("events") or []:
            times.setdefault(str(row[2]), []).append(float(row[0]))  # type: ignore[attr-defined]
    times = {k: np.asarray(v, dtype=float) for k, v in times.items()}
    if between:
        low = {k.lower(): k for k in times}
        missing = [b for b in between if b.lower() not in low]
        if missing:
            raise ValueError(f"There is no event called '{missing[0]}'. There is: {', '.join(times) or 'none'}")
        times = {low[b.lower()]: times[low[b.lower()]] for b in between}
    elif sum(k.lower() not in QUIET for k in times) >= 2:
        times = {k: v for k, v in times.items() if k.lower() not in QUIET}
    times = {k: v for k, v in times.items() if v.size >= 5}
    if len(times) < 2:
        raise ValueError("Decoding needs at least two kinds of event, each at least five times. Name them with --file, a table with the time in ms and the name")
    if len(times) > 12:
        raise ValueError(f"There are {len(times)} kinds of event. Pick up to twelve with --between")
    names = list(times)
    t = np.concatenate(list(times.values()))
    y = np.concatenate([np.full(v.size, k) for k, v in enumerate(times.values())])
    by = np.argsort(t, kind="stable")
    return names, t[by], y[by]


def _folds(count: int, parts: int) -> List[np.ndarray]:
    """Neighbours in time stay together, so slow changes of the signal cannot help."""
    return [q for q in np.array_split(np.arange(count), min(parts, count)) if q.size]


def _score(truth: np.ndarray, said: np.ndarray, classes: int) -> float:
    """The mean over the kinds of how often each is recognised, so a frequent kind does not count more."""
    return float(np.mean([(said[truth == k] == k).mean() for k in range(classes) if (truth == k).any()]))


def _sure(right: float, count: int) -> Tuple[float, float]:
    """Where the true share lies with 95% certainty (Wilson 1927)."""
    z2 = 1.96 ** 2
    middle = (right + z2 / (2 * count)) / (1 + z2 / count)
    half = 1.96 * math.sqrt(right * (1 - right) / count + z2 / (4 * count ** 2)) / (1 + z2 / count)
    return max(0.0, middle - half), min(1.0, middle + half)


def bits(right: float, classes: int) -> float:
    """What one answer tells, in bits (Wolpaw et al. 2002)."""
    p = min(max(right, 1e-9), 1 - 1e-9)
    if p <= 1 / classes:
        return 0.0
    return float(math.log2(classes) + p * math.log2(p) + (1 - p) * math.log2((1 - p) / (classes - 1)))


# -- rules --------------------------------------------------------------------------------------------------------


class Linear:
    """Linear discriminant analysis with the covariance pulled towards a ball (Ledoit and Wolf 2004)."""

    def __init__(self, x: np.ndarray, y: np.ndarray, classes: int) -> None:
        self.mean = np.array([x[y == k].mean(axis=0) if (y == k).any() else np.zeros(x.shape[1]) for k in range(classes)])
        rest = x - self.mean[y]
        cov = self.shrunk(rest)
        self.w = np.linalg.solve(cov, self.mean.T).T
        self.b = -0.5 * (self.w * self.mean).sum(axis=1)

    @staticmethod
    def shrunk(rest: np.ndarray) -> np.ndarray:
        n, p = rest.shape
        cov = rest.T @ rest / n
        size = np.trace(cov) / p
        spread = ((cov - size * np.eye(p)) ** 2).sum()
        wobble = sum(((np.outer(r, r) - cov) ** 2).sum() for r in rest) / n ** 2 if p <= 80 and n <= 600 else spread * p / (n + p)
        part = float(np.clip(wobble / max(spread, 1e-30), 0.0, 1.0))
        return (1 - part) * cov + (part * size + 1e-9 * size + 1e-15) * np.eye(p)

    def says(self, x: np.ndarray) -> np.ndarray:
        return np.argmax(x @ self.w.T + self.b, axis=1)


class Poisson:
    """Every neuron counts on its own, and spikes come at random around a rate (naive Bayes)."""

    def __init__(self, x: np.ndarray, y: np.ndarray, classes: int) -> None:
        overall = x.mean(axis=0) + 0.05
        # A little of the overall mean goes in, so a neuron that was silent in training does not rule a kind out.
        self.rate = np.array([(x[y == k].sum(axis=0) + overall) / ((y == k).sum() + 1) for k in range(classes)])

    def says(self, x: np.ndarray) -> np.ndarray:
        return np.argmax(x @ np.log(self.rate).T - self.rate.sum(axis=1), axis=1)


def spatial_filters(covs: np.ndarray, y: np.ndarray, classes: int, pairs: int = 3) -> Tuple[np.ndarray, np.ndarray]:
    """Common spatial patterns: mixes of channels whose power differs most between the kinds (Blankertz et al. 2008).

    Gives the filters and the patterns, both one per row. With more than two kinds, each is held against all others.
    """
    size = covs.shape[1]
    sides = [(0, 1)] if classes == 2 else [(k, -1) for k in range(classes)]
    filters, patterns = [], []
    for a, b in sides:
        one = covs[y == a].mean(axis=0)
        two = covs[y == b].mean(axis=0) if b >= 0 else covs[y != a].mean(axis=0)
        # A little of a ball goes into both, so a direction without any signal looks the same for either.
        ball = 0.01 * np.trace(one + two) / size * np.eye(size)
        one, both = one + ball, one + two + 2 * ball
        values, vectors = np.linalg.eigh(both)
        white = vectors / np.sqrt(values)
        order, turn = np.linalg.eigh(white.T @ one @ white)
        w = (white @ turn).T
        keep = min(pairs, size // 2) if size > 1 else 1
        best = list(range(size - 1, size - 1 - keep, -1)) + (list(range(keep)) if size > 1 and classes == 2 else [])
        filters.append(w[best])
        patterns.append(w[best] @ both)
    return np.concatenate(filters), np.concatenate(patterns)


def _power(covs: np.ndarray, filters: np.ndarray) -> np.ndarray:
    return np.log(np.maximum(np.einsum("fc,tcd,fd->tf", filters, covs, filters, optimize=True), 1e-30))


def _cross(make: Callable[[np.ndarray, np.ndarray], Callable[[np.ndarray], np.ndarray]], y: np.ndarray, folds: List[np.ndarray]) -> np.ndarray:
    said = np.zeros_like(y)
    for test in folds:
        train = np.setdiff1d(np.arange(y.size), test)
        said[test] = make(train, y[train])(test)
    return said


# -- which of a few things ----------------------------------------------------------------------------------------


def choices(rec: Recording, times: Optional[Dict[str, np.ndarray]] = None, *, between: Sequence[str] = (), channels: Sequence[str] = (), low: float = 8.0, high: float = 30.0,
            begin: Optional[float] = None, end: Optional[float] = None, parts: int = 9, shuffles: int = 200, seed: int = 1, progress: Progress = None) -> Recording:
    """Tell which kind of event happened, from the signal or the spikes that follow it."""
    names, t, y = _classes(rec, times, between)
    usual = [q for q in rec.traces if q.name in ("eeg", "lfp", "signal", "activity")]
    if rec.spike_times.size and not channels:
        return _from_spikes(rec, names, t, y, begin, end, parts, shuffles, seed, progress)
    if not usual:
        raise ValueError("There is no signal and there are no spikes to decode in this recording")
    return _from_signal(rec, usual[0], names, t, y, channels, low, high, begin, end, parts, shuffles, seed, progress)


def _from_signal(rec: Recording, trace: Trace, names: List[str], t: np.ndarray, y: np.ndarray, channels: Sequence[str], low: float, high: float, begin: Optional[float],
                 end: Optional[float], parts: int, shuffles: int, seed: int, progress: Progress) -> Recording:
    from .analyze import _rows, scalp_map
    from ..brains.scanner import place_of

    fs = 1000.0 / trace.dt
    if not 0 < low < high < fs / 2:
        raise ValueError(f"This signal holds frequencies up to {fs / 2:.0f} Hz. Choose --low and --high below that")
    rows = _rows(rec, trace, channels) if channels else list(range(trace.data.shape[0]))
    if len(rows) > 256:
        raise ValueError("That is over 256 channels. Pick some with -c")
    gap = float(np.median(np.diff(t))) if t.size > 1 else 4000.0
    begin = 500.0 if begin is None and gap > 1500 else 0.0 if begin is None else begin
    end = min(gap * 0.85, 3500.0) if end is None else end
    if end - begin < 3000.0 / low / 2:
        raise ValueError(f"{end - begin:.0f} ms is too short to measure a rhythm of {low:g} Hz. Make the time from --begin to --end longer")
    x = trace.data[rows]
    if len(rows) > 7:
        x = x - x.mean(axis=0)  # against the average of all electrodes
    n = int(2 ** math.ceil(math.log2(x.shape[1] + fs)))
    f = np.fft.rfftfreq(n, 1.0 / fs)
    gain = 1.0 / np.sqrt((1 + (low / np.maximum(f, 1e-9)) ** 8) * (1 + (f / high) ** 8))
    x = np.fft.irfft(np.fft.rfft(x - x.mean(axis=1, keepdims=True), n) * gain, n)[:, : x.shape[1]]

    def covariances(a: float, b: float) -> Tuple[np.ndarray, np.ndarray]:
        at = np.rint((t - trace.start) / trace.dt).astype(int)
        lo, hi = int(round(a / trace.dt)), int(round(b / trace.dt))
        fit = np.flatnonzero((at + lo >= 0) & (at + hi <= x.shape[1]))
        out = []
        for q in fit:
            piece = x[:, at[q] + lo:at[q] + hi]
            out.append(piece @ piece.T / piece.shape[1])
        return np.array(out), fit

    covs, fit = covariances(begin, end)
    # A trial with a jolt far above the others would rule the average.
    power = np.log(np.trace(covs, axis1=1, axis2=2))
    calm = power < np.median(power) + 5 * 1.4826 * max(np.median(np.abs(power - np.median(power))), 1e-9)
    dropped = int((~calm).sum())
    covs, use = covs[calm], fit[calm]
    who = y[use]
    k = len(names)
    if min(np.bincount(who, minlength=k)) < 5:
        raise ValueError("Fewer than five clean events of one kind are left. Decoding needs more")
    folds = _folds(who.size, parts)

    def rule(all_covs: np.ndarray) -> Callable[[np.ndarray, np.ndarray], Callable[[np.ndarray], np.ndarray]]:
        def make(train: np.ndarray, labels: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
            filters, _ = spatial_filters(all_covs[train], labels, k)
            line = Linear(_power(all_covs[train], filters), labels, k)
            return lambda test: line.says(_power(all_covs[test], filters))
        return make

    said = _cross(rule(covs), who, folds)
    right = _score(who, said, k)
    luck = _luck(lambda labels: _score(labels, _cross(rule(covs), labels, folds), k), who, shuffles, seed, progress, 0.8)
    # The same with a window of one second that slides along.
    span = max(1000.0, 3000.0 / low)
    starts = np.arange(max(-1500.0, -float(t.min())), min(gap, end + 1000.0) - span + 1, 250.0)
    curve = []
    for q, a in enumerate(starts):
        c, where = covariances(a, a + span)
        mine = np.isin(where, use)
        c, labels = c[mine], y[where[mine]]
        curve.append(_score(labels, _cross(rule(c), labels, _folds(labels.size, parts)), k) if min(np.bincount(labels, minlength=k)) >= 5 else np.nan)
        if progress:
            progress(0.8 + 0.2 * (q + 1) / starts.size)
    shown = [_curve(starts + span / 2, curve, k, f"Each point uses {span / 1000:g} s of signal around it, and is scored on events the decoder never saw."), _confusion(names, who, said)]
    filters, patterns = spatial_filters(covs, who, k)
    labels = [trace.labels[r] if trace.labels and trace.labels[r] else f"channel {r + 1}" for r in rows]
    spots = [place_of(q) for q in labels]
    good = [q for q, s in enumerate(spots) if s]
    per = 3 if len(rows) >= 6 else max(1, len(rows) // 2)
    picks = [(0, names[0]), (per, names[1])] if k == 2 and len(filters) > per else [(q * per, names[q]) for q in range(min(k, 4)) if q * per < len(filters)]
    strongest = {}
    for at, name in picks:
        p = patterns[at] * np.sign(patterns[at][np.argmax(np.abs(patterns[at]))])
        top = [labels[q] for q in np.argsort(-np.abs(p))[:3]]
        strongest[name] = top
        title = f"Where the rhythm is stronger for {name}"
        if len(good) >= 12:
            shown.append(scalp_map(title, [spots[q] for q in good], p[good] / np.abs(p).max(), "relative", diverging=True, note=f"Strongest at {', '.join(top)}."))
        elif len(rows) > 1:
            shown.append(panels.bars(title, labels, p / np.abs(p).max(), "relative"))
    marks = _power(covs, filters[[picks[0][0], picks[1][0]]]) if len(picks) > 1 else None
    if marks is not None:
        shown.append(panels.xy("Every event, seen through two of the filters", [panels.line(n, marks[who == q, 0], marks[who == q, 1], style="dots") for q, n in enumerate(names[:4])],
                               f"Power through the filter for {picks[0][1]} (log)", f"Power through the filter for {picks[1][1]} (log)",
                               note="Fitted to all events, so this picture is a little too good. The score above is not."))
    notes = ([f"{dropped} events with a jolt in the signal were left out."] if dropped else [])
    out = _told(rec, names, who, said, right, luck, end, k, notes, shown, f"{low:g}-{high:g} Hz of {len(rows)} channels, {begin:.0f} to {end:.0f} ms after the event",
                "Blankertz et al. 2008, IEEE Signal Processing Magazine 25:41-56; Ledoit and Wolf 2004, J. Multivariate Analysis 88:365-411")
    if k == 2 and len(strongest) == 2:
        out.meta["summary"].append(f"The rhythm is strongest at {', '.join(strongest[names[0]])} for {names[0]}, and at {', '.join(strongest[names[1]])} for {names[1]}.")
    return out


def _from_spikes(rec: Recording, names: List[str], t: np.ndarray, y: np.ndarray, begin: Optional[float], end: Optional[float], parts: int, shuffles: int, seed: int,
                 progress: Progress) -> Recording:
    begin, end = begin if begin is not None else 0.0, end if end is not None else 500.0
    if end <= begin:
        raise ValueError("--end must come after --begin")
    keep = (t + begin >= 0) & (t + end <= rec.duration)
    t, y = t[keep], y[keep]
    k, folds = len(names), _folds(int(keep.sum()), parts)
    trains = rec.trains()

    def counts(a: float, b: float) -> np.ndarray:
        return np.array([np.searchsorted(tr, t + b) - np.searchsorted(tr, t + a) for tr in trains], dtype=float).T

    def judge(x: np.ndarray, labels: np.ndarray) -> np.ndarray:
        def make(train: np.ndarray, known: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
            rule = Poisson(x[train], known, k)
            return lambda test: rule.says(x[test])

        return _cross(make, labels, folds)

    x = counts(begin, end)
    said = judge(x, y)
    right = _score(y, said, k)
    luck = _luck(lambda labels: _score(labels, judge(x, labels), k), y, shuffles, seed, progress, 0.6)
    width = max(50.0, (end - begin) / 4)
    starts = np.arange(-min(400.0, float(t.min())), end + 300.0 - width + 1, width / 2)
    curve = [_score(y, judge(counts(a, a + width), y), k) if (t + a + width).max() <= rec.duration else np.nan for a in starts]
    # How many neurons does it take?
    rng = np.random.default_rng(seed)
    sizes = np.unique(np.round(np.geomspace(1, len(trains), 9)).astype(int))
    grow = []
    for q, size in enumerate(sizes):
        tries = [_score(y, judge(x[:, rng.choice(len(trains), size, replace=False)], y), k) for _ in range(1 if size == len(trains) else 12)]
        grow.append((np.mean(tries), np.std(tries)))
        if progress:
            progress(0.6 + 0.4 * (q + 1) / sizes.size)
    alone = np.array([_score(y, judge(x[:, [q]], y), k) for q in range(len(trains))]) if len(trains) <= 200 else np.empty(0)
    mean, spread = 100 * np.array(grow).T
    shown = [_curve(starts + width / 2, curve, k, f"Each point uses {width:.0f} ms of spikes, and is scored on events the decoder never saw."), _confusion(names, y, said),
             panels.xy("How many neurons it takes", [panels.line("right answers", sizes, mean, low=mean - spread, high=np.minimum(100, mean + spread), style="line")], "Neurons", "Right (%)",
                       log_x=len(trains) > 20, marks=[{"y": 100 / k, "label": "luck"}], note="Twelve random choices of that many neurons. The band is their spread.")]
    if alone.size > 1:
        by = np.argsort(-alone)[:12]
        shown.append(panels.bars("The neurons that tell most on their own", [rec.label(q) for q in by], 100 * alone[by], "Right (%)", line_at=100 / k, line_label="luck"))
    return _told(rec, names, y, said, right, luck, end, k, [], shown, f"spikes of {len(trains)} neurons, {begin:.0f} to {end:.0f} ms after the event",
                 "Zhang et al. 1998, J. Neurophysiology 79:1017-1044; Quian Quiroga and Panzeri 2009, Nature Reviews Neuroscience 10:173-185")


def _luck(score: Callable[[np.ndarray], float], y: np.ndarray, shuffles: int, seed: int, progress: Progress, share: float) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.zeros(shuffles)
    for q in range(shuffles):
        out[q] = score(rng.permutation(y))
        if progress and q % 5 == 0:
            progress(share * (q + 1) / shuffles)
    return out


def _curve(at: np.ndarray, right: Sequence[float], classes: int, note: str) -> Dict[str, Any]:
    return panels.xy("When the answer is there", [panels.line("right answers", at, 100 * np.asarray(right), style="both")], "Time from the event (ms)", "Right (%)",
                     marks=[{"x": 0, "label": "event"}, {"y": 100 / classes, "label": "luck"}], note=note)


def _confusion(names: List[str], truth: np.ndarray, said: np.ndarray) -> Dict[str, Any]:
    k = len(names)
    grid = np.array([[100 * float((said[truth == a] == b).mean()) for b in range(k)] for a in range(k)])
    return panels.heat("What was said for what happened", grid[::-1], "Decoder said", "What happened", "% of events", x_names=names, y_names=names[::-1], limits=(0, 100),
                       note="A perfect decoder fills only the diagonal from the top left.")


def _told(rec: Recording, names: List[str], truth: np.ndarray, said: np.ndarray, right: float, luck: np.ndarray, each: float, k: int, notes: List[str], shown: List[Dict[str, Any]],
          used: str, reference: str) -> Recording:
    from .analyze import _named

    chance = float((np.sum(luck >= right - 1e-12) + 1) / (luck.size + 1)) if luck.size else float("nan")
    limit = float(np.percentile(luck, 95)) if luck.size else 1.0 / k
    told = bits(right, k)
    hits = int((truth == said).sum())
    words = [f"The decoder is right {right:.0%} of the time, where luck gives {1 / k:.0%}. It saw {truth.size} events of {k} kinds, and was scored only on events it had not learned from."]
    if luck.size:
        words.append(f"With shuffled answers it reaches that score in {chance:.2g} of the tries, so " + ("this is no luck." if chance < 0.01 else "luck is unlikely, but possible." if chance < 0.05 else
                     "this may well be luck. More events would settle it."))
    if chance < 0.05 and told > 0:
        words.append(f"One answer every {each / 1000:.1f} s would carry {told * 60000 / each:.3g} bits a minute. " +
                     ("Useful control starts near 70% for two choices." if k == 2 and right < 0.7 else "").strip())
    low, high = _sure(right, truth.size)
    key = [["Right", 100 * right, "%"], ["95% range", f"{100 * low:.0f}-{100 * high:.0f}", "%"], ["Luck stays under", 100 * limit, "%"], ["Events", int(truth.size), ""],
           ["Bits per minute", told * 60000 / each if chance < 0.05 else 0.0, ""]]
    rows = [[n, int((truth == q).sum()), 100 * float((said[truth == q] == q).mean()), 100 * float((truth[said == q] == q).mean()) if (said == q).any() else None] for q, n in enumerate(names)]
    shown.append(panels.table("Every kind of event", ["Event", "How often", "Recognised (%)", "Right when said (%)"], rows))
    return panels.analysis(_named(rec, "decoded"), [w.strip() for w in words], shown, key=key, tool="decode", duration=rec.duration, reference=reference,
                           notes=[f"Used: {used}.", *notes], data={"right": right, "chance": chance, "hits": hits, "names": names, "truth": truth, "said": said, "bits": told})


# -- following a movement -----------------------------------------------------------------------------------------


class PopulationVector:
    """Every neuron votes for the direction it likes, weighted by how far it is above its mean rate (Georgopoulos et al. 1986)."""

    def __init__(self, r: np.ndarray, v: np.ndarray) -> None:
        self.mean, self.spread = r.mean(axis=0), r.std(axis=0) + 1e-9
        z = (r - self.mean) / self.spread
        self.likes = np.linalg.lstsq(np.c_[v, np.ones(len(v))], z, rcond=None)[0][:-1]
        raw = z @ self.likes.T
        self.fix = np.array([float(raw[:, d] @ v[:, d] / max(raw[:, d] @ raw[:, d], 1e-12)) for d in range(v.shape[1])])

    def follow(self, r: np.ndarray) -> np.ndarray:
        return ((r - self.mean) / self.spread) @ self.likes.T * self.fix


class History:
    """A weighted sum of the last half second of every neuron (a Wiener filter), kept small by a ridge penalty."""

    def __init__(self, r: np.ndarray, v: np.ndarray, back: int = 10) -> None:
        self.back = back
        x = self.spread(r)
        self.mean, self.at = x.mean(axis=0), v.mean(axis=0)
        x, y = x - self.mean, v - self.at
        self.size = x.std(axis=0) + 1e-9
        x = x / self.size
        # The penalty is picked on the last fifth of the training data.
        cut = int(0.8 * len(x))
        best = None
        gram, side = x[:cut].T @ x[:cut], x[:cut].T @ y[:cut]
        for penalty in np.geomspace(1, 1e5, 11):
            w = np.linalg.solve(gram + penalty * np.eye(len(gram)), side)
            miss = float(((x[cut:] @ w - y[cut:]) ** 2).sum())
            if best is None or miss < best[0]:
                best = (miss, penalty)
        self.w = np.linalg.solve(x.T @ x + best[1] * np.eye(x.shape[1]), x.T @ y)  # type: ignore[index]

    def spread(self, r: np.ndarray) -> np.ndarray:
        padded = np.concatenate([np.repeat(r[:1], self.back - 1, axis=0), r])
        return np.concatenate([padded[self.back - 1 - q: len(padded) - q] for q in range(self.back)], axis=1)

    def follow(self, r: np.ndarray) -> np.ndarray:
        return (self.spread(r) - self.mean) / self.size @ self.w + self.at


class Kalman:
    """Expects the hand to go on roughly as it did, and corrects that with every new bin of spikes (Wu et al. 2006)."""

    def __init__(self, r: np.ndarray, v: np.ndarray) -> None:
        self.mean, self.at = r.mean(axis=0), v.mean(axis=0)
        z, s = r - self.mean, v - self.at
        a, b = s[:-1], s[1:]
        self.A = np.linalg.lstsq(a, b, rcond=None)[0].T
        self.W = np.cov((b - a @ self.A.T).T).reshape(s.shape[1], -1) + 1e-9 * np.eye(s.shape[1])
        self.C = np.linalg.lstsq(s, z, rcond=None)[0].T
        rest = z - s @ self.C.T
        self.Q = Linear.shrunk(rest) + 1e-6 * np.eye(z.shape[1])

    def follow(self, r: np.ndarray) -> np.ndarray:
        inside = np.linalg.inv(self.Q)
        side = self.C.T @ inside
        gain = side @ self.C
        state, P = np.zeros(self.A.shape[0]), np.linalg.pinv(gain + 1e-9 * np.eye(len(gain)))
        out = np.zeros((len(r), state.size))
        for k, z in enumerate(r - self.mean):
            state, P = self.A @ state, self.A @ P @ self.A.T + self.W
            P = np.linalg.inv(np.linalg.inv(P) + gain)
            state = state + P @ (side @ z - gain @ state)
            out[k] = state
        return out + self.at


FOLLOWERS: Dict[str, Any] = {"population vector": PopulationVector, "history filter": History, "Kalman filter": Kalman}


def movement(rec: Recording, target: Optional[Recording] = None, *, width: float = 50.0, lead: Optional[float] = None, parts: int = 5, progress: Progress = None) -> Recording:
    """Follow a movement, or any other signal, from the spikes of many neurons."""
    source = target if target is not None else rec
    wanted = [q for q in source.traces if q.name == "movement"] or [q for q in source.traces if target is not None and q.name != "injected"]
    if not wanted:
        raise ValueError("There is no movement in this recording. Give a file that holds it with --follow")
    if rec.spike_times.size == 0:
        raise ValueError("Following a movement needs spikes of several neurons")
    trace = wanted[0]
    if trace.data.shape[0] > 6:
        raise ValueError("Choose up to six channels to follow with -c")
    whole = min(rec.duration, trace.start + trace.data.shape[1] * trace.dt)
    count = int(whole // width)
    if count < 200:
        raise ValueError(f"That is only {count} steps of {width:.0f} ms. Following a movement needs at least 200")
    edges = np.arange(count + 1) * width
    rate = np.sqrt(np.array([np.histogram(tr, bins=edges)[0] for tr in rec.trains()], dtype=float).T)  # the root makes the noise even
    clock = trace.times
    truth = np.array([np.histogram(clock, bins=edges, weights=row)[0] for row in trace.data]).T
    seen = np.histogram(clock, bins=edges)[0][:, None]
    if (seen == 0).mean() > 0.01:
        truth = np.array([np.interp(edges[:-1] + width / 2, clock, row) for row in trace.data]).T
    else:
        truth = truth / np.maximum(seen, 1)
    folds = [q for q in np.array_split(np.arange(count), parts)]

    def shift(by: int) -> Tuple[np.ndarray, np.ndarray]:
        return (rate[: count - by], truth[by:]) if by >= 0 else (rate[-by:], truth[: count + by])

    leads = np.arange(-4, 9)
    if lead is None:
        fit = []
        for by in leads:  # the plain linear rule is enough to find the delay, on the first four fifths only
            r, v = shift(int(by))
            cut, stop = int(0.6 * len(r)), int(0.8 * len(r))
            fit.append(_explained(v[cut:stop], PopulationVector(r[:cut], v[:cut]).follow(r[cut:stop])).mean())
        steps = int(leads[int(np.argmax(fit))])
    else:
        steps, fit = int(round(lead / width)), []
    r, v = shift(steps)
    folds = np.array_split(np.arange(len(r)), parts)
    guess = {name: np.zeros_like(v) for name in FOLLOWERS}
    for q, test in enumerate(folds):
        train = np.setdiff1d(np.arange(len(r)), test)
        for name, make in FOLLOWERS.items():
            guess[name][test] = make(r[train], v[train]).follow(r[test])
        if progress:
            progress((q + 1) / parts)
    names = [trace.labels[q] if trace.labels and trace.labels[q] else f"{trace.name} {q + 1}" for q in range(v.shape[1])]
    rows, scores = [], {}
    for name, g in guess.items():
        each = np.array([_explained(v[test], g[test]) for test in folds])
        like = np.array([[_alike(v[test][:, d], g[test][:, d]) for d in range(v.shape[1])] for test in folds])
        scores[name] = float(each.mean())
        rows.append([name, 100 * each.mean(), 100 * each.mean(axis=1).std(ddof=1) / math.sqrt(parts), like.mean(), *[100 * q for q in each.mean(axis=0)]])
    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    # Luck: hold the guess against the movement at another time.
    rng = np.random.default_rng(1)
    turn = rng.integers(len(v) // 10, len(v) - len(v) // 10, 200)
    luck = np.array([_explained(np.roll(v, int(q), axis=0), guess[best]).mean() for q in turn])
    limit = float(np.percentile(luck, 99))
    unit = trace.unit
    begin = folds[1][0]
    piece = slice(begin, min(len(v), begin + int(15000 / width)))
    at = (np.arange(len(v)) + 0.5) * width
    shown = [panels.xy(f"Fifteen seconds: {names[d]}", [panels.line("the movement", at[piece], v[piece, d]), panels.line(best, at[piece], guess[best][piece, d])], "Time (ms)", unit,
                       note="From a stretch that this decoder did not learn from.") for d in range(min(2, v.shape[1]))]
    events = [e for e in (rec.meta.get("events") or []) if len(e) > 2 and float(e[1]) > 0]
    if v.shape[1] == 2 and events:
        real, read = [], []
        for e in events[: 40]:
            a, b = int((float(e[0])) / width), int((float(e[0]) + float(e[1]) + 200) / width)
            if b < len(v):
                real.append(np.cumsum(v[a:b], axis=0) * width / 1000)
                read.append(np.cumsum(guess[best][a:b], axis=0) * width / 1000)
        for title, paths in (("Where the hand went", real), ("Where the decoder says it went", read)):
            gap = np.full((1, 2), np.nan)
            flat = np.concatenate([np.concatenate([np.zeros((1, 2)), q, gap]) for q in paths])
            reach = 1.1 * max(float(np.nanmax(np.abs(np.concatenate(q)))) for q in (real, read))
            shown.append(panels.xy(title, [panels.line("path", flat[:, 0], flat[:, 1], low=None)], f"{names[0]} (cm)" if unit == "cm/s" else names[0], f"{names[1]} (cm)" if unit == "cm/s" else names[1],
                                   square=True, x_range=(-reach, reach), y_range=(-reach, reach), note=f"{len(paths)} movements, each from the same start."))
    shown.append(panels.bars("How much of the movement each way explains", [q[0] for q in rows], [q[1] for q in rows], "Explained variance (%)", errors=[q[2] for q in rows], note="Mean and standard error over the parts that were left out."))
    if len(fit):
        shown.append(panels.xy("How far the spikes run ahead", [panels.line("explained", leads * width, 100 * np.array(fit), style="both")], "Spikes come before the movement by (ms)", "Explained variance (%)"))
    shown.append(panels.table("Every way to follow it", ["Way", "Explained (%)", "± (%)", "Correlation", *[f"{n} (%)" for n in names]], rows))
    words = [f"The {best} explains {scores[best]:.0%} of the movement, on stretches it never learned from. It reads {rec.units} neurons in steps of {width:.0f} ms.",
             f"The spikes run about {steps * width:.0f} ms ahead of the movement." if steps > 0 else f"The spikes follow the movement by about {-steps * width:.0f} ms." if steps < 0 else "Spikes and movement go together, with no delay.",
             (f"Held against the movement at a wrong time it explains {'nothing' if limit <= 0 else f'{limit:.0%} at best'}, so this is no luck." if scores[best] > max(limit, 0) else
              "It does no better when held against the movement at a wrong time, so this is not more than luck.")]
    from .analyze import _named

    return panels.analysis(_named(rec, "movement decoded"), words, shown, tool="decode", duration=rec.duration,
                           key=[["Explained", 100 * scores[best], "%"], ["Correlation", float(max(rows, key=lambda q: q[1])[3]), ""], ["Neurons", rec.units, ""], ["Spikes ahead by", steps * width, "ms"]],
                           reference="Georgopoulos et al. 1986, Science 233:1416-1419; Wu et al. 2006, Neural Computation 18:80-118; Glaser et al. 2020, eNeuro 7(4)",
                           notes=["Square root of the counts, so busy neurons do not drown the others."], data={"scores": scores, "lead": steps * width, "names": names})


def _explained(truth: np.ndarray, guess: np.ndarray) -> np.ndarray:
    """The share of the variance that is explained, for every column. Below zero is worse than saying the mean."""
    return 1.0 - ((truth - guess) ** 2).sum(axis=0) / np.maximum(((truth - truth.mean(axis=0)) ** 2).sum(axis=0), 1e-30)


def _alike(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0
