"""Fit a neuron model to a real recording, and test the fit on unseen data.

Two situations are covered:

* **Voltage and injected current** were both recorded. Between spikes the
  membrane equation is linear in most of its parameters, so those are solved
  directly by least squares, as in Pozzorini et al. 2015 (PLoS Comput. Biol.
  11(6):e1004275). A short search then tunes the spike itself. The last part of
  the recording is kept out of the fit and used as an exam.
* **Only spikes** are known. A search looks for a neuron that reproduces the
  sequence of intervals under a constant current.

The search is CMA-ES, a standard method for rugged problems without gradients.
A whole generation of candidates is simulated in one pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..neurons.cells import CellModel, get_model
from ..recording import Recording, Trace
from ..neurons.simulate import simulate

DRIVEN = ("lif", "adex")
FREE_SPIKES = {
    "lif": ("I", "tau_m", "v_reset", "t_ref"),
    "izhikevich": ("I", "a", "b", "c", "d"),
    "adex": ("I", "C", "g_L", "a", "tau_w", "b", "V_r"),
}


class CannotFit(ValueError):
    """The recording does not contain what a fit needs."""


@dataclass
class Fit:
    """The best neuron found, and how far to trust it."""

    model: str
    params: Dict[str, float]
    mode: str
    scores: Dict[str, float]
    verdict: str
    notes: List[str] = field(default_factory=list)
    target: Optional[Recording] = None
    result: Optional[Recording] = None
    history: List[float] = field(default_factory=list)
    split: Optional[float] = None


# -- comparing spike trains --------------------------------------------------


def coincidence(model: np.ndarray, data: np.ndarray, duration: float, window: float = 4.0) -> float:
    """Coincidence factor: 1 is perfect, 0 is no better than chance.

    Kistler et al. 1997; the measure used in the INCF spike-time prediction
    competitions. ``window`` is the allowed error in ms.
    """
    model, data = np.sort(np.asarray(model, float)), np.sort(np.asarray(data, float))
    if data.size == 0 or duration <= 0:
        return 1.0 if model.size == data.size else 0.0
    hits, j = 0, 0
    for t in data:  # each model spike may be used once
        while j < model.size and model[j] < t - window:
            j += 1
        if j < model.size and abs(model[j] - t) <= window:
            hits += 1
            j += 1
    chance = 2.0 * window * model.size / duration
    norm = 1.0 - chance
    if norm <= 0:
        return 0.0
    return float((hits - chance * data.size) / (0.5 * (data.size + model.size)) / norm)


def explained(a: np.ndarray, b: np.ndarray, duration: float, width: float = 10.0) -> float:
    """How much of the firing of two trains is shared, once spikes are blurred by ``width`` ms (Teeter et al. 2018)."""
    bins = max(2, int(duration))
    bell = np.exp(-0.5 * (np.arange(-int(4 * width), int(4 * width) + 1) / width) ** 2)
    x, y = (np.convolve(np.histogram(t, bins=bins, range=(0, bins))[0].astype(float), bell, mode="same") for t in (a, b))
    both = float(x.var() + y.var())
    return float((both - (x - y).var()) / both) if both > 0 else 0.0


# -- the search ----------------------------------------------------------------


def cma_es(score: Callable[[np.ndarray], np.ndarray], start: np.ndarray, spread: float, rounds: int,
           size: int, rng: np.random.Generator, step: Optional[Callable[[int, float], None]] = None):
    """Minimise ``score`` over the unit cube (Hansen 2016, arXiv:1604.00772)."""
    n = start.size
    parents = size // 2
    w = np.log(parents + 0.5) - np.log(np.arange(1, parents + 1))
    w /= w.sum()
    mu = 1.0 / (w ** 2).sum()
    c_sigma = (mu + 2) / (n + mu + 5)
    d_sigma = 1 + 2 * max(0.0, np.sqrt((mu - 1) / (n + 1)) - 1) + c_sigma
    c_c = (4 + mu / n) / (n + 4 + 2 * mu / n)
    c_1 = 2 / ((n + 1.3) ** 2 + mu)
    c_mu = min(1 - c_1, 2 * (mu - 2 + 1 / mu) / ((n + 2) ** 2 + mu))
    expected = np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n ** 2))
    mean, sigma = start.copy(), spread
    cov, path_s, path_c = np.eye(n), np.zeros(n), np.zeros(n)
    best, best_x, history = np.inf, start.copy(), []
    for round_ in range(rounds):
        values, basis = np.linalg.eigh((cov + cov.T) / 2)
        scale = np.sqrt(np.maximum(values, 1e-20))
        y = (rng.standard_normal((size, n)) * scale) @ basis.T
        raw = mean + sigma * y
        x = np.clip(raw, 0.0, 1.0)
        if round_ == 0:
            x[0] = start
        loss = score(x) + 10.0 * ((raw - x) ** 2).sum(axis=1)
        order = np.argsort(loss)
        if loss[order[0]] < best:
            best, best_x = float(loss[order[0]]), x[order[0]].copy()
        history.append(best)
        chosen = (x[order[:parents]] - mean) / sigma
        shift = w @ chosen
        mean = mean + sigma * shift
        whitened = basis @ ((basis.T @ shift) / scale)
        path_s = (1 - c_sigma) * path_s + np.sqrt(c_sigma * (2 - c_sigma) * mu) * whitened
        length = np.linalg.norm(path_s)
        steady = length / np.sqrt(1 - (1 - c_sigma) ** (2 * (round_ + 1))) < (1.4 + 2 / (n + 1)) * expected
        path_c = (1 - c_c) * path_c + steady * np.sqrt(c_c * (2 - c_c) * mu) * shift
        cov = ((1 - c_1 - c_mu) * cov + c_1 * np.outer(path_c, path_c) + c_mu * (chosen.T * w) @ chosen)
        sigma = float(np.clip(sigma * np.exp((c_sigma / d_sigma) * (length / expected - 1)), 1e-4, 0.5))
        if step is not None:
            step(round_ + 1, best)
        if sigma < 5e-4:
            break
    return best_x, best, history


def _unpack(cell: CellModel, names: Sequence[str], x: np.ndarray, base: Dict[str, float]) -> Dict[str, Any]:
    out: Dict[str, Any] = dict(base)
    for j, name in enumerate(names):
        spec = cell.param(name)
        out[name] = spec.low + x[:, j] * (spec.high - spec.low)
    return out


def _start(cell: CellModel, names: Sequence[str], guess: Dict[str, float]) -> np.ndarray:
    out = []
    for name in names:
        spec = cell.param(name)
        value = guess.get(name, spec.default)
        out.append(np.clip((value - spec.low) / (spec.high - spec.low), 0.03, 0.97))
    return np.array(out)


def _read_spike_shape(v: np.ndarray, dt: float, spikes: np.ndarray) -> Tuple[float, float, float]:
    """Threshold, voltage after the spike, and how long the spike lasts (ms)."""
    onset, floor, width = [], [], []
    slope = np.gradient(v, dt)
    back = max(2, int(4 / dt))
    for t in spikes:
        k = min(int(t / dt), v.size - 1)
        rise = np.flatnonzero(slope[max(0, k - back):k + 1] > 10.0)
        level = v[max(0, k - back) + rise[0]] if rise.size else v[max(0, k - int(1 / dt))]
        onset.append(level)
        after = v[k:k + int(12 / dt)]
        fallen = np.flatnonzero(after < level)
        if fallen.size:
            width.append(fallen[0] * dt)
            floor.append(after[fallen[0]:fallen[0] + max(1, int(3 / dt))].min())
    level = float(np.median(onset))
    return level, float(np.median(floor)) if floor else level - 8.0, float(np.median(width)) if width else 1.0


LEAD, LONGEST = 300.0, 4000.0  # ms: time to settle before the spikes count, and the most to tune on


def _busiest(spikes: np.ndarray, duration: float) -> Tuple[float, float]:
    """The stretch with the most spikes: when it starts, and how long it is."""
    if duration <= LONGEST:
        return 0.0, duration
    starts = np.maximum(spikes - LEAD - 1.0, 0.0)
    starts = starts[starts <= duration - LONGEST] if (starts <= duration - LONGEST).any() else np.array([duration - LONGEST])
    held = np.searchsorted(spikes, starts + LONGEST) - np.searchsorted(spikes, starts + np.minimum(LEAD, starts))
    return float(starts[int(np.argmax(held))]), LONGEST


def _windows(spikes: np.ndarray, duration: float, length: float = 3300.0, most: int = 4) -> List[Tuple[float, float]]:
    """Up to four stretches that hold the most spikes and do not overlap, all of one length."""
    if duration <= length:
        return [(0.0, duration)]
    starts = np.clip(np.arange(0.0, duration, 250.0), 0.0, duration - length)
    out: List[Tuple[float, float]] = []
    held = np.searchsorted(spikes, starts + length) - np.searchsorted(spikes, starts + np.minimum(LEAD, starts))
    while len(out) < most and held.max() > 0:
        begin = float(starts[int(np.argmax(held))])
        out.append((begin, length))
        held = np.where(np.abs(starts - begin) < length - LEAD, 0, held)
    return out or [(0.0, length)]


def _solve_membrane(v: np.ndarray, i: np.ndarray, dt: float, spikes: np.ndarray, level: float, reset: float,
                    width: float, tired: bool) -> Dict[str, float]:
    """Least squares for the linear part of the membrane equation.

    ``C dV/dt = I - g_L (V - E_L) + take-off - w`` holds between spikes. Once the
    fatigue time constant and the sharpness of the take-off are chosen, ``w`` and
    the take-off are known shapes with unknown sizes, so everything else follows
    from one linear solve. A small grid covers the two that are left.

    A slope read from a sampled voltage is an average over a short window, so
    current and voltage are averaged over that same window. Without this the
    capacitance comes out a few percent too large, and ``a`` far too large.
    """
    calm = np.ones(v.size, dtype=bool)
    clean = v.copy()
    for t in spikes:
        lo, hi = max(0, int((t - 1.5) / dt)), int((t + width + 0.5) / dt)
        clean[lo:hi] = reset
        calm[max(0, int((t - 3.0) / dt)):int((t + width + 3.0) / dt)] = False
    calm &= v < level - 1.0
    marks = np.bincount(np.minimum((spikes / dt).astype(int), v.size - 1), minlength=v.size).astype(float)
    block = max(1, int(round(0.5 / dt)))  # average over half a millisecond to tame noise
    count = v.size // block

    def mean(x: np.ndarray) -> np.ndarray:
        return x[: count * block].reshape(count, block).mean(axis=1)

    edges = np.arange(1, count - 1)
    use = calm[: count * block].reshape(count, block).all(axis=1)
    use = use[edges] & use[edges - 1] & use[edges + 1]
    vm, im = mean(v), mean(i)
    slope = (vm[2:] - vm[:-2])[use] / (2 * block * dt)
    if use.sum() < 60:
        raise CannotFit("There is too little quiet voltage between the spikes to measure the membrane.")

    def smooth(x: np.ndarray, tau: float) -> np.ndarray:
        fade, out, level_now = np.exp(-block * dt / tau), np.empty(count), 0.0
        for k, value in enumerate(x):
            level_now = level_now * fade + value * (1 - fade)
            out[k] = level_now
        return out

    def seen(x: np.ndarray) -> np.ndarray:
        """What the slope sees of a signal: the same weights as the difference above."""
        return (0.25 * x[:-2] + 0.5 * x[1:-1] + 0.25 * x[2:])[use]

    here = seen(vm)
    rows = [seen(im), here, np.ones(here.size)]
    base = float(np.median(clean))
    slow: Dict[float, List[np.ndarray]] = {}

    def solve(tau: float, sharp: float) -> Tuple[float, Dict[str, float]]:
        extra: List[np.ndarray] = []
        if tired:
            if tau not in slow:
                slow[tau] = [seen(smooth(mean(clean) - base, tau)), seen(smooth(mean(marks) * tau / dt, tau)),
                             seen(np.exp(-np.arange(count) * block * dt / tau))]  # fatigue left from before
            extra = [*slow[tau], np.exp((here - level) / sharp)]
        x = np.column_stack(rows + extra)
        scale = np.abs(x).max(axis=0) + 1e-12
        answer, *_ = np.linalg.lstsq(x / scale, slope, rcond=None)
        answer = answer / scale
        miss = float(((x @ answer - slope) ** 2).mean())
        gain, leak, const = answer[0], -answer[1], answer[2]
        if gain <= 0 or leak <= 0:
            return np.inf, {}
        cap = 1.0 / gain
        found = {"C": cap, "g_L": leak * cap, "E_L": const / leak}
        if tired:
            follow, jump, lift = -answer[3] * cap, -answer[4] * cap, answer[6] * cap
            if lift <= 0 or leak * cap + follow <= 0:
                return np.inf, {}
            # w also has a constant part, a * (base - E_L); put it back where it belongs.
            found["E_L"] = (const * cap + follow * base) / (leak * cap + follow)
            found.update(a=follow, b=max(jump, 0.0), tau_w=float(tau), D_T=float(sharp),
                         V_T=float(level - sharp * np.log(lift / (leak * cap * sharp))))
        return miss, found

    if tired:
        rough = [(solve(tau, sharp), tau, sharp) for tau in np.geomspace(4.0, 400.0, 18) for sharp in np.geomspace(0.4, 6.0, 9)]
        best, tau, sharp = min(rough, key=lambda one: one[0][0])
        near = np.geomspace(0.77, 1.3, 9)
        best = min([best] + [solve(tau * p, sharp * q) for p in near for q in near], key=lambda one: one[0])
    else:
        best = solve(100.0, 1.0)
    if not best[1]:
        raise CannotFit("The voltage does not respond to the current as a membrane should. "
                        "Check that the voltage and current columns belong together, and their units.")
    return best[1]


# -- the two kinds of fit --------------------------------------------------------


def fit(rec: Recording, model: str = "adex", *, unit: int = 0, seed: int = 1, effort: float = 1.0,
        holdout: float = 0.3, progress: Optional[Callable[[float, float], None]] = None) -> Fit:
    """Find the parameters that make ``model`` behave like the recorded neuron."""
    cell = get_model(model)
    if not 0 <= unit < max(rec.units, 1):
        raise CannotFit(f"There is no neuron {unit}. This recording has {rec.units}.")
    volts, amps = rec.trace("voltage"), rec.trace("current")
    spikes = rec.train(unit)
    if spikes.size < 4:
        busy = max(range(rec.units), key=lambda k: rec.train(k).size) if rec.units > 1 else unit
        more = f" {rec.label(busy)} has {rec.train(busy).size}: add --neuron {busy}." if busy != unit and rec.train(busy).size >= 4 else ""
        raise CannotFit(f"Only {spikes.size} spikes. A fit needs at least 4, and is much better with 20 or more.{more}")
    if volts is not None and amps is not None and cell.id in DRIVEN:
        v = Trace("voltage", volts.data[min(unit, volts.data.shape[0] - 1)], volts.dt, "mV")
        i = Trace("current", amps.data[min(unit, amps.data.shape[0] - 1)], amps.dt, amps.unit)
        if np.ptp(i.data) > 0 or np.abs(i.data).max() > 0:
            return _fit_driven(cell, v, i, spikes, rec.duration, seed, effort, holdout, progress, _repeats(rec, amps, unit))
    if cell.id not in FREE_SPIKES:
        raise CannotFit(f"{cell.name} cannot be fitted yet. Use one of: {', '.join(sorted(FREE_SPIKES))}")
    return _fit_spikes(cell, spikes, rec.duration, seed, effort, progress)


def _repeats(rec: Recording, amps: Trace, unit: int) -> List[np.ndarray]:
    """The spikes of other sweeps that got the very same current."""
    if rec.units < 2 or amps.data.shape[0] != rec.units:
        return []
    mine = amps.data[unit]
    size = float(np.abs(mine - np.median(mine)).max()) or 1.0
    return [rec.train(k) for k in range(rec.units) if k != unit and float(np.abs(amps.data[k] - mine).max()) < 0.02 * size]


def _wide_box(cell: CellModel, solved: Dict[str, float], level: float, reset: float, width: float) -> Dict[str, Tuple[float, float]]:
    """How far every value may go when nothing is held."""
    if cell.id == "adex":
        load = solved["g_L"] + solved["a"]
        return {"C": (0.4 * solved["C"], 2.2 * solved["C"]), "g_L": (0.4 * load, 2.5 * load), "E_L": (solved["E_L"] - 4, solved["E_L"] + 4), "V_T": (level - 9, level + 8),
                "D_T": (0.3, 7.0), "a": (-0.4 * load, 1.5 * load), "tau_w": (5.0, 400.0), "b": (0.0, max(150.0, 2 * solved["b"])), "V_r": (reset - 10, level + 4),
                "t_ref": (0.0, width + 6.0)}
    tau, res = solved["C"] / solved["g_L"], 1.0 / solved["g_L"]
    return {"tau_m": (0.3 * tau, 2.0 * tau), "R": (0.4 * res, 2.0 * res), "v_rest": (solved["E_L"] - 4, solved["E_L"] + 4), "v_th": (level - 8, level + 8),
            "v_reset": (reset - 14, level - 0.5), "t_ref": (0.0, width + 8.0)}


def _search_all(job: Dict[str, Any], seed: int, effort: float, progress) -> Tuple[Dict[str, float], List[float]]:
    """Four searches from different places, side by side. The best one on the training part wins."""
    from ..together import run_all

    jobs = [{**job, "seed": seed + k, "spread": spread, "home": home} for k, (spread, home) in enumerate(((0.12, 1.0), (0.2, 1.0), (0.25, 0.5), (0.3, 0.0)))]
    found = run_all(_one_search, jobs, (lambda part: progress(0.35 + 0.65 * part, 0.0)) if progress else None)
    params, _, history = min(found, key=lambda one: one[1])
    return params, history


def _one_search(job: Dict[str, Any]) -> Tuple[Dict[str, float], float, List[float]]:
    """Search every value of a model for the spikes and the quiet voltage of one stretch.

    Spikes are compared on two time scales. The fine one asks for the right moment, the broad
    one for the right number. With the fine one alone, a neuron that is hard to predict is best
    matched by a model that never fires.
    """
    cell, box, dt = get_model(job["cell"]), job["box"], job["dt"]
    names = list(box)
    low = np.array([box[k][0] for k in names])
    span = np.array([box[k][1] - box[k][0] for k in names])
    near = np.clip((np.array([job["from"][k] for k in names]) - low) / span, 0.03, 0.97)
    start = job["home"] * near + (1 - job["home"]) * 0.5
    drive, goal, quiet, marks = (np.atleast_2d(job[k]) for k in ("drive", "goal", "quiet", "marks"))
    parts, steps = drive.shape
    lead, count = np.atleast_1d(job["lead"]), max(1.0, float(marks.sum()))
    fine, broad = float(np.exp(-dt / 12.0)), float(np.exp(-dt / 100.0))
    crowd = 1.0 + 100.0 * count / (parts * steps * dt)
    look = max(1, int(round(0.5 / dt)))

    def parameters(x: np.ndarray) -> Dict[str, np.ndarray]:
        out = {q.name: np.full(len(x), float(q.default)) for q in cell.params}
        out["I"] = np.zeros(len(x))
        for j, name in enumerate(names):
            out[name] = low[j] + x[:, j] * span[j]
        if cell.id == "lif":
            out["v_reset"] = np.minimum(out["v_reset"], out["v_th"] - 0.5)
        return out

    def miss(x: np.ndarray) -> np.ndarray:
        """Every candidate meets every stretch at once, as one row of neurons."""
        n = len(x)
        p = {k: np.repeat(v, parts) for k, v in parameters(x).items()}
        state = cell.init(p, n * parts)
        flow, wants, still, home = (np.tile(m.T, (1, n)) for m in (drive, marks, quiet, goal))
        counts = np.tile(np.arange(steps)[:, None] >= lead[None], (1, n))
        gap, wide, cost, off = (np.zeros(n * parts) for _ in range(4))
        for k in range(steps):
            fired = ~np.isnan(cell.advance(state, p, flow[k], dt))
            wrong = fired - wants[k]
            gap, wide = gap * fine + wrong, wide * broad + wrong
            cost += counts[k] * (gap * gap / 12.0 + 2.0 * wide * wide / 100.0 / crowd)
            if k % look == 0:
                gone = np.minimum(np.abs(state["v"] - home[k]), 10.0)
                off += still[k] * gone * gone
        cost, off = cost.reshape(n, parts).sum(axis=1), off.reshape(n, parts).sum(axis=1)
        return np.nan_to_num(cost * dt / count + 0.5 * off / max(1, int(quiet[:, ::look].sum())) / 25.0, nan=1e6, posinf=1e6)

    best, loss, history = cma_es(miss, start, job["spread"], job["rounds"], 48, np.random.default_rng(job["seed"]))
    return {k: float(v[0]) for k, v in parameters(best[None]).items()}, loss, history


def _fit_driven(cell: CellModel, volts: Trace, amps: Trace, spikes: np.ndarray, duration: float, seed: int,
                effort: float, holdout: float, progress, again: Sequence[np.ndarray] = ()) -> Fit:
    notes: List[str] = []
    cut = duration * (1.0 - holdout)
    train, exam = spikes[spikes < cut], spikes[spikes >= cut]
    if train.size < 3 or exam.size < 3:
        cut, train, exam = duration, spikes, np.empty(0)
        notes.append("Too few spikes to keep some back, so the fit could not be tested on unseen data.")
    fine = volts.dt
    size_v = int(cut / fine)
    v, i = volts.data[0][:size_v], np.interp(volts.times[:size_v], amps.times, amps.data[0])
    level, reset, width = _read_spike_shape(v, fine, train)
    tired = cell.id == "adex"
    solved = _solve_membrane(v, i, fine, train, level, reset, width, tired)

    # What is left to search: where the spike starts, how sharply, and how it ends.
    dt = 0.1
    wide = (level - 6.0, level + 8.0)
    if cell.id == "adex":
        fixed = {**solved, "I": 0.0}
        start_v, sharp = solved["V_T"], solved["D_T"]
        search = {"V_T": (start_v - 5.0, start_v + 5.0), "D_T": (max(0.2, 0.4 * sharp), 1.8 * sharp + 0.5), "V_r": (reset - 8.0, level + 4.0), "t_ref": (0.0, width + 4.0),
                  "b": (0.4 * solved["b"], 1.8 * solved["b"] + 5.0)}
        guess = {"V_T": start_v, "D_T": sharp, "V_r": reset + 1.0, "t_ref": width, "b": solved["b"]}
    else:
        fixed = {"tau_m": solved["C"] / solved["g_L"], "R": 1.0 / solved["g_L"], "v_rest": solved["E_L"], "I": 0.0}
        search = {"v_th": wide, "v_reset": (reset - 12.0, level - 0.5), "t_ref": (0.0, width + 8.0)}
        guess = {"v_th": level, "v_reset": reset, "t_ref": width}
    names = list(search)
    low = np.array([search[k][0] for k in names])
    span = np.array([search[k][1] - search[k][0] for k in names])
    begin, look = _busiest(train, cut)  # long recordings: tune the spike where there are most of them
    steps, lead = int(look / dt), int(min(LEAD, begin) / dt) if begin else 0
    drive = np.interp(begin + np.arange(steps) * dt, amps.times, amps.data[0])
    tau = 12.0  # van Rossum filter: spikes this close still count as near
    fade = float(np.exp(-dt / tau))
    wanted = train[(train >= begin) & (train < begin + look)] - begin
    marks = np.bincount(np.minimum((wanted / dt).astype(int), steps - 1), minlength=steps)

    def parameters(x: np.ndarray) -> Dict[str, np.ndarray]:
        n = len(x)
        out = {k: np.full(n, float(fixed.get(k, cell.param(k).default))) for k in (p.name for p in cell.params)}
        for j, name in enumerate(names):
            out[name] = low[j] + x[:, j] * span[j]
        if cell.id == "lif":
            out["v_reset"] = np.minimum(out["v_reset"], out["v_th"] - 0.5)
        return out

    # The membrane equation already gave good values for some of these, so the search
    # leaves them only as far as the spikes ask for it.
    start = np.clip((np.array([guess[k] for k in names]) - low) / span, 0.02, 0.98)
    loose = {"V_T": 0.5, "D_T": 0.15 * solved["D_T"], "b": 0.1 * solved["b"] + 1.0} if tired else {}
    held = np.array([k for k, name in enumerate(names) if name in loose], dtype=int)
    slack = np.array([loose[names[k]] for k in held])

    def miss(x: np.ndarray) -> np.ndarray:
        p, n = parameters(x), len(x)
        state = cell.init(p, n)
        gap, cost = np.zeros(n), np.zeros(n)
        for k in range(steps):
            fired = ~np.isnan(cell.advance(state, p, drive[k], dt))
            gap = gap * fade + fired - marks[k]
            if k >= lead:
                cost += gap * gap
        return np.nan_to_num(cost * dt / tau / max(wanted.size, 1), nan=1e6, posinf=1e6)

    def near(x: np.ndarray) -> np.ndarray:
        return miss(x) + 0.005 * (((x - start)[:, held] * span[held] / slack) ** 2).sum(axis=1)

    rounds = max(4, int(11 * effort))

    def search_for(goal: Callable[[np.ndarray], np.ndarray], done: float, share: float):
        return cma_es(goal, start, 0.18, rounds, 56, np.random.default_rng(seed),
                      (lambda r, b: progress(done + share * r / rounds, b)) if progress else None)

    best, loss, history = search_for(near if held.size else miss, 0.0, 0.35)
    params = {k: float(value[0]) for k, value in parameters(best[None]).items()}
    if loss > 0.1:
        # A real spike need not have the shape this model gives it, and a real membrane is not
        # this simple. Then search for the best stand-in, with every value free.
        rows = [spikes, *again]
        parts = _windows(np.sort(np.concatenate([r[r < cut] for r in rows])), cut)
        steps = int(parts[0][1] / dt)
        clock = np.array([start_at + np.arange(steps) * dt for start_at, _ in parts])
        quiet = np.ones(clock.shape, dtype=bool)
        marks = np.zeros(clock.shape)
        for w, (start_at, _) in enumerate(parts):
            for row in rows:  # repeats are averaged, which tells chance from habit
                inside = row[(row >= start_at) & (row < start_at + steps * dt)] - start_at
                marks[w] += np.bincount(np.minimum((inside / dt).astype(int), steps - 1), minlength=steps) / len(rows)
            for t in spikes[(spikes >= start_at - 10) & (spikes < start_at + steps * dt)] - start_at:
                quiet[w, max(0, int((t - 3.0) / dt)):max(0, int((t + width + 4.0) / dt))] = False
        job = {"cell": cell.id, "dt": dt, "drive": np.interp(clock, amps.times, amps.data[0]), "goal": np.interp(clock, volts.times, volts.data[0]), "quiet": quiet,
               "marks": marks, "lead": [int(min(LEAD, start_at) / dt) for start_at, _ in parts], "from": params,
               "box": _wide_box(cell, solved, level, reset, width), "rounds": max(6, int(26 * effort))}
        params, history = _search_all(job, seed, effort, progress)
    result = simulate(cell, duration, params=params, waveform=amps, dt=dt)
    result.name = f"{cell.name}, fitted"
    mine = result.spike_times
    scores = {"train": coincidence(mine[mine < cut], train, cut)}
    if again and exam.size:  # the same input was given more than once: how well does the neuron agree with itself?
        rows = [r[r >= cut] - cut for r in (spikes, *again)]
        pairs = [(a, b) for k, a in enumerate(rows) for b in rows[k + 1:]]
        scores["itself"] = float(np.mean([coincidence(a, b, duration - cut) for a, b in pairs]))
        scores["explained_itself"] = float(np.mean([explained(a, b, duration - cut) for a, b in pairs]))
        scores["explained"] = float(np.mean([explained(mine[mine >= cut] - cut, r, duration - cut) for r in rows]))
    calm = np.ones(v.size, dtype=bool)
    for t in train:
        calm[max(0, int((t - 2) / fine)):int((t + 10) / fine)] = False
    model_v = np.interp(volts.times[:size_v], result.trace("voltage").times, result.trace("voltage").data[0])
    near_model = np.zeros(v.size, dtype=bool)
    for t in mine[mine < cut]:
        near_model[max(0, int((t - 2) / fine)):int((t + 10) / fine)] = True
    if (calm & ~near_model).any():
        scores["voltage_error_mv"] = float(np.sqrt(np.mean((model_v - v)[calm & ~near_model] ** 2)))
    if exam.size:
        scores["exam"] = float(np.mean([coincidence(mine[mine >= cut] - cut, r[r >= cut] - cut, duration - cut) for r in [spikes, *again]]))
    scores["spikes_data"], scores["spikes_model"] = float(spikes.size), float(mine.size)
    judged = scores.get("exam", scores["train"])
    where = "on the part it had never seen" if exam.size else "on the data it was fitted to"
    if judged >= 0.8:
        verdict = f"Good fit. Spike timing scores {judged:.2f} out of 1 {where}."
    elif judged >= 0.5:
        verdict = f"Useful but imperfect. Spike timing scores {judged:.2f} out of 1 {where}."
    else:
        verdict = f"Poor fit. Spike timing scores {max(judged, 0):.2f} out of 1 {where}. Do not rely on these values."
    if "itself" in scores and judged < 0.8:
        got, limit = max(scores["explained"], 0.0), scores["explained_itself"]
        share = got / limit if limit > 0.05 else 0.0
        verdict = (f"{'Good' if share >= 0.8 else 'Useful but imperfect' if share >= 0.5 else 'Poor'} fit. On the part it had never seen, the model explains {got:.0%} of the firing. "
                   f"The neuron explains {limit:.0%} of its own when the same input is repeated, so " +
                   ("the model is as good as a model can be." if share >= 0.97 else f"the model reaches {share:.0%} of what is possible."))
    elif judged < 0.5 and not again:
        notes.append("A real neuron never repeats itself exactly. Record the same input a few times, and the fit will also say how well any model could do.")
    if exam.size and scores["train"] - scores["exam"] > 0.25:
        notes.append("It does clearly better on the data it was fitted to than on the rest. That is overfitting: "
                     "try a simpler model or a longer recording.")
    source = Recording("recorded", duration, spikes, np.zeros(spikes.size, int), 1, [volts, amps])
    return Fit(cell.id, params, "voltage and current", scores, verdict, notes, source, result, history,
               cut if exam.size else None)


def _fit_spikes(cell: CellModel, spikes: np.ndarray, duration: float, seed: int, effort: float, progress) -> Fit:
    names = FREE_SPIKES[cell.id]
    notes = ["Only spike times were given, so the current is unknown. Many neurons could produce the same spikes: "
             "treat these values as one possible explanation, not as measurements."]
    span = min(duration, 3000.0)
    if span < duration:
        notes.append("Only the first 3 seconds were used.")
    target = spikes[spikes < span]
    first = float(target[0])
    isi = np.diff(target)
    size = max(24, int(96 * min(1.0, 0.5 + effort / 2)))
    rng = np.random.default_rng(seed)
    base = {p.name: p.default for p in cell.params}
    length = float(target[-1] + 0.5 * isi[-1])
    dt = 0.1 if cell.id != "izhikevich" else 0.2
    steps = int(length / dt)

    def score(x: np.ndarray) -> np.ndarray:
        n = len(x)
        p = {k: np.broadcast_to(np.asarray(v, float), (n,)).copy() for k, v in _unpack(cell, names, x, base).items()}
        state = cell.init(p, n)
        found: List[List[float]] = [[] for _ in range(n)]
        for k in range(steps):
            when = cell.advance(state, p, p["I"], dt)
            for j in np.flatnonzero(~np.isnan(when)):
                found[j].append((k + when[j]) * dt)
        out = np.empty(n)
        for j, train in enumerate(found):
            own = np.diff(train)
            share = min(own.size, isi.size)
            miss = abs(len(train) - target.size) / target.size
            if share == 0:
                out[j] = 4.0 + miss
                continue
            ratio = np.log(np.maximum(own[:share], 0.1) / isi[:share])
            out[j] = np.mean(np.minimum(np.abs(ratio), 3.0)) + miss + 0.1 * abs(np.log((train[0] + 5.0) / (first + 5.0)))
        return out

    rounds = max(6, int(50 * effort))
    best, _, history = cma_es(score, _start(cell, names, {}), 0.3, rounds, size, rng,
                              (lambda r, b: progress(r / rounds, b)) if progress else None)
    params = {k: float(np.ravel(v)[0]) for k, v in _unpack(cell, names, best[None], base).items()}
    result = simulate(cell, length, params=params, dt=dt)
    result.name = f"{cell.name}, fitted"
    own = np.diff(result.spike_times)
    share = min(own.size, isi.size)
    error = float(np.median(np.abs(own[:share] / isi[:share] - 1.0))) if share else 1.0
    scores = {"interval_error": error, "spikes_data": float(target.size), "spikes_model": float(result.spike_times.size)}
    close = abs(result.spike_times.size - target.size) <= max(1, 0.1 * target.size)
    if error < 0.1 and close:
        verdict = f"Good match. A typical interval is off by {error:.0%}."
    elif error < 0.25 and close:
        verdict = f"Rough match. A typical interval is off by {error:.0%}."
    else:
        verdict = (f"Poor match. A typical interval is off by {error:.0%}. A constant current probably cannot "
                   f"explain these spikes.")
    _edge_notes(cell, names, params, notes)
    source = Recording("recorded", length, target, np.zeros(target.size, int), 1)
    return Fit(cell.id, params, "spikes only", scores, verdict, notes, source, result, history)


def _edge_notes(cell: CellModel, names: Sequence[str], params: Dict[str, float], notes: List[str]) -> None:
    stuck = []
    for name in names:
        spec = cell.param(name)
        place = (params[name] - spec.low) / (spec.high - spec.low)
        if place < 0.01 or place > 0.99:
            stuck.append(name)
    if stuck:
        notes.append(f"{', '.join(stuck)} ended at the edge of the allowed range, so the recording does not pin "
                     f"{'it' if len(stuck) == 1 else 'them'} down well.")
