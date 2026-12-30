"""Single-neuron models, vectorised so many variants run in one pass.

Every model describes its own knobs (:class:`Param`) and well-known settings
(:class:`Preset`). The command line, the live dashboard, the design search and
the assistant server all read these descriptions, so adding a model here makes
it appear everywhere.

Each parameter may be a number or an array of length ``n``. A sweep or a search
over hundreds of candidate neurons is therefore a single vectorised run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

import numpy as np

Params = Dict[str, np.ndarray]
State = Dict[str, np.ndarray]


@dataclass(frozen=True)
class Param:
    """One adjustable quantity of a model."""

    name: str
    default: float
    low: float
    high: float
    unit: str = ""
    help: str = ""

    @property
    def step(self) -> float:
        """A comfortable increment for turning this knob by hand."""
        raw = (self.high - self.low) / 40.0
        magnitude = 10.0 ** np.floor(np.log10(raw))
        for nice in (1.0, 2.0, 5.0, 10.0):
            if raw <= nice * magnitude:
                return float(nice * magnitude)
        return float(10.0 * magnitude)


@dataclass(frozen=True)
class Preset:
    """A named parameter setting with a plain-language description."""

    name: str
    label: str
    blurb: str
    params: Mapping[str, float] = field(default_factory=dict)


class CellModel:
    """Base class: a model is a state, one time step, and its description."""

    id: str = ""
    name: str = ""
    summary: str = ""
    reference: str = ""
    current_unit: str = ""
    dt: float = 0.1
    v_range: Tuple[float, float] = (-85.0, 40.0)
    params: Tuple[Param, ...] = ()
    presets: Tuple[Preset, ...] = ()
    #: Does the voltage jump back after a spike, instead of coming down by itself?
    resets: bool = True

    @property
    def peak(self) -> float:
        """How high a spike is drawn when the equations of the model do not draw it."""
        low, high = self.v_range
        return high - min(5.0, 0.1 * (high - low))

    def param(self, name: str) -> Param:
        for p in self.params:
            if p.name == name:
                return p
        known = ", ".join(p.name for p in self.params)
        raise KeyError(f"{self.name} has no parameter '{name}'. It has: {known}")

    def preset(self, name: str) -> Preset:
        for p in self.presets:
            if p.name == name:
                return p
        known = ", ".join(p.name for p in self.presets)
        raise KeyError(f"{self.name} has no preset '{name}'. It has: {known}")

    def resolve(self, preset: str = "", overrides: Mapping[str, object] | None = None) -> Dict[str, object]:
        """Defaults, then the preset, then explicit values."""
        values: Dict[str, object] = {p.name: p.default for p in self.params}
        if preset:
            values.update(self.preset(preset).params)
        for key, value in (overrides or {}).items():
            self.param(key)  # raises a helpful error for a typo
            values[key] = value
        return values

    def init(self, p: Params, n: int) -> State:
        raise NotImplementedError

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        """Advance one step in place. Returns the spike's position in the step.

        The value is the fraction of the step (0-1] at which the neuron fired,
        or NaN if it did not. Interpolating the crossing keeps firing rates
        accurate without needing a tiny time step.
        """
        raise NotImplementedError

    def voltage(self, s: State) -> np.ndarray:
        return s["v"]

    #: Name and unit of the slow variable that shapes the firing, if there is one.
    slow_name: Tuple[str, str] = ("", "")

    def slow(self, s: State) -> Optional[np.ndarray]:
        return None


def _crossing(before: np.ndarray, after: np.ndarray, level) -> np.ndarray:
    """Fraction of the step at which a rising voltage reached ``level``."""
    rise = after - before
    with np.errstate(divide="ignore", invalid="ignore"):
        fraction = np.where(rise > 0, (level - before) / rise, 1.0)
    return np.clip(np.nan_to_num(fraction, nan=1.0), 1e-9, 1.0)


def _finish(s: State, slow: str, x: Tuple[np.ndarray, np.ndarray], new: Tuple[np.ndarray, np.ndarray], level: float, back, jump, p: Params, current,
            dt: float, step: Callable[..., Tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Finish a step. Neurons above ``level`` fire where they crossed it, jump back, gain fatigue, and live the rest of the step.

    Without that rest every spike would cost half a step on average, and a rhythm would run slow.
    """
    (v, w), (after, w_after) = x, new
    fired = np.flatnonzero(after >= level)
    when = np.full(after.shape, np.nan)
    if fired.size:
        part = _crossing(v[fired], after[fired], level)
        few = {k: np.broadcast_to(q, after.shape)[fired] for k, q in p.items()}
        tired = w[fired] + part * (w_after[fired] - w[fired]) + few[jump]
        after[fired], w_after[fired] = step(few[back].astype(float), tired, few, np.broadcast_to(current, after.shape)[fired], (1.0 - part) * dt)
        after[fired] = np.minimum(after[fired], level - 1e-9)  # one spike in a step at most
        when[fired] = part
    s["v"], s[slow] = after, w_after
    return when


class LIF(CellModel):
    id = "lif"
    name = "Leaky integrate-and-fire"
    summary = "The simplest useful neuron: a leaky bucket that fires when it is full."
    reference = "Lapicque 1907; Gerstner et al., Neuronal Dynamics (2014), ch. 1"
    current_unit = "pA"
    dt = 0.1
    v_range = (-80.0, 20.0)
    params = (
        Param("I", 250.0, 0.0, 600.0, "pA", "injected current"),
        Param("tau_m", 10.0, 2.0, 50.0, "ms", "how slowly the membrane leaks"),
        Param("R", 0.1, 0.02, 0.4, "GOhm", "membrane resistance"),
        Param("v_rest", -70.0, -80.0, -55.0, "mV", "resting voltage"),
        Param("v_reset", -65.0, -80.0, -52.0, "mV", "voltage after a spike"),
        Param("v_th", -50.0, -60.0, -40.0, "mV", "firing threshold"),
        Param("t_ref", 0.0, 0.0, 10.0, "ms", "pause after a spike"),
    )
    presets = (
        Preset("steady", "Steady firing", "Constant input, constant rhythm."),
        Preset("refractory", "With a refractory pause", "A 5 ms pause caps how fast it can fire.",
               {"I": 400.0, "t_ref": 5.0}),
        Preset("silent", "Below threshold", "The input leaks away before it can fire.", {"I": 180.0}),
    )

    def init(self, p: Params, n: int) -> State:
        return {"v": np.broadcast_to(p["v_rest"], (n,)).astype(float).copy(), "hold": np.zeros(n)}

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        # The equation is linear, so each step uses its exact solution.
        v, hold = s["v"], s["hold"]
        active = np.clip(dt - hold, 0.0, dt)
        target = p["v_rest"] + p["R"] * current
        after = target + (v - target) * np.exp(-active / p["tau_m"])
        fired = (after >= p["v_th"]) & (active > 0)
        s["hold"] = np.maximum(hold - dt, 0.0)
        when = np.full(v.shape, np.nan)
        if fired.any():
            with np.errstate(divide="ignore", invalid="ignore"):
                exact = p["tau_m"] * np.log((target - v) / (target - p["v_th"]))
            wait = np.clip(np.nan_to_num(exact, nan=0.0, posinf=dt), 0.0, dt) + (dt - active)
            left = dt - wait - p["t_ref"]
            restart = target + (p["v_reset"] - target) * np.exp(-np.maximum(left, 0.0) / p["tau_m"])
            when = np.where(fired, np.maximum(wait / dt, 1e-9), np.nan)
            after = np.where(fired, restart, after)
            s["hold"] = np.where(fired, np.maximum(-left, 0.0), s["hold"])
        s["v"] = after
        return when


class Izhikevich(CellModel):
    id = "izhikevich"
    name = "Izhikevich"
    summary = "Two equations, four knobs, and nearly every firing pattern seen in cortex."
    reference = "Izhikevich 2003, IEEE Trans. Neural Networks 14(6)"
    current_unit = "a.u."
    dt = 0.1
    v_range = (-90.0, 35.0)
    params = (
        Param("I", 10.0, 0.0, 40.0, "a.u.", "injected current"),
        Param("a", 0.02, 0.005, 0.15, "1/ms", "speed of the recovery variable"),
        Param("b", 0.2, 0.05, 0.3, "", "how strongly recovery follows voltage"),
        Param("c", -65.0, -75.0, -40.0, "mV", "voltage after a spike"),
        Param("d", 8.0, 0.0, 12.0, "", "recovery added by each spike"),
    )
    presets = (
        Preset("regular", "Regular spiking", "Starts fast, then settles. The most common cortical neuron.",
               {"a": 0.02, "b": 0.2, "c": -65.0, "d": 8.0}),
        Preset("intrinsic-burst", "Intrinsic bursting", "Opens with a burst, then fires single spikes.",
               {"a": 0.02, "b": 0.2, "c": -55.0, "d": 4.0}),
        Preset("chattering", "Chattering", "Fires in rapid repeating bursts.",
               {"a": 0.02, "b": 0.2, "c": -50.0, "d": 2.0}),
        Preset("fast", "Fast spiking", "An inhibitory neuron that fires fast without slowing down.",
               {"a": 0.1, "b": 0.2, "c": -65.0, "d": 2.0}),
        Preset("low-threshold", "Low-threshold spiking", "An inhibitory neuron that fires easily, then slows down.",
               {"a": 0.02, "b": 0.25, "c": -65.0, "d": 2.0}),
        Preset("resonator", "Resonator", "Prefers inputs that arrive at its own rhythm.",
               {"a": 0.1, "b": 0.26, "c": -65.0, "d": 2.0}),
    )

    slow_name = ("recovery u", "")

    def slow(self, s: State) -> Optional[np.ndarray]:
        return s["u"]

    def init(self, p: Params, n: int) -> State:
        v = np.full(n, -65.0)
        return {"v": v, "u": np.broadcast_to(p["b"], (n,)) * v}

    @staticmethod
    def _step(v: np.ndarray, u: np.ndarray, p: Params, current: np.ndarray, dt: Any) -> Tuple[np.ndarray, np.ndarray]:
        """Runge-Kutta, order 4. Past the peak the voltage counts as if it stood there."""

        def slope(x, y):
            x = np.minimum(x, 30.0)
            return (0.04 * x + 5.0) * x + 140.0 - y + current, p["a"] * (p["b"] * x - y)

        half = 0.5 * dt
        k1, l1 = slope(v, u)
        k2, l2 = slope(v + half * k1, u + half * l1)
        k3, l3 = slope(v + half * k2, u + half * l2)
        k4, l4 = slope(v + dt * k3, u + dt * l3)
        return v + dt / 6.0 * (k1 + 2.0 * (k2 + k3) + k4), u + dt / 6.0 * (l1 + 2.0 * (l2 + l3) + l4)

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        now = s["v"], s["u"]
        return _finish(s, "u", now, self._step(*now, p, current, dt), 30.0, "c", "d", p, current, dt, self._step)


class AdEx(CellModel):
    id = "adex"
    name = "Adaptive exponential"
    summary = "A realistic spike onset plus fatigue, with parameters you can measure in a real cell."
    reference = "Brette & Gerstner 2005, J. Neurophysiol. 94; presets from Naud et al. 2008, Table 1"
    current_unit = "pA"
    dt = 0.05
    v_range = (-80.0, 10.0)
    params = (
        Param("I", 500.0, 0.0, 1000.0, "pA", "injected current"),
        Param("C", 200.0, 50.0, 400.0, "pF", "membrane capacitance"),
        Param("g_L", 10.0, 1.0, 30.0, "nS", "leak conductance"),
        Param("E_L", -70.0, -80.0, -55.0, "mV", "resting voltage"),
        Param("V_T", -50.0, -60.0, -40.0, "mV", "where a spike starts to take off"),
        Param("D_T", 2.0, 0.5, 6.0, "mV", "sharpness of the take-off"),
        Param("a", 2.0, -12.0, 12.0, "nS", "adaptation that follows voltage"),
        Param("tau_w", 30.0, 10.0, 400.0, "ms", "how long fatigue lasts"),
        Param("b", 0.0, 0.0, 150.0, "pA", "fatigue added by each spike"),
        Param("V_r", -58.0, -75.0, -40.0, "mV", "voltage after a spike"),
        Param("t_ref", 0.0, 0.0, 10.0, "ms", "pause after a spike"),
    )
    presets = (
        Preset("tonic", "Tonic spiking", "An even rhythm.",
               {"C": 200, "g_L": 10, "E_L": -70, "a": 2, "tau_w": 30, "b": 0, "V_r": -58, "I": 500}),
        Preset("adapting", "Adapting", "Tires and slows down.",
               {"C": 200, "g_L": 12, "E_L": -70, "a": 2, "tau_w": 300, "b": 60, "V_r": -58, "I": 500}),
        Preset("initial-burst", "Initial burst", "A burst first, then a slow rhythm.",
               {"C": 130, "g_L": 18, "E_L": -58, "a": 4, "tau_w": 150, "b": 120, "V_r": -50, "I": 400}),
        Preset("bursting", "Regular bursting", "Repeating bursts.",
               {"C": 200, "g_L": 10, "E_L": -58, "a": 2, "tau_w": 120, "b": 100, "V_r": -46, "I": 210}),
        Preset("accelerating", "Delayed, accelerating", "Hesitates, then speeds up.",
               {"C": 200, "g_L": 12, "E_L": -70, "a": -10, "tau_w": 300, "b": 0, "V_r": -58, "I": 300}),
        Preset("irregular", "Irregular", "No noise at all, yet it never repeats itself.",
               {"C": 100, "g_L": 12, "E_L": -60, "a": -11, "tau_w": 130, "b": 30, "V_r": -48, "I": 160}),
    )
    cutoff = 0.0

    slow_name = ("adaptation w", "pA")

    def slow(self, s: State) -> Optional[np.ndarray]:
        return s["w"]

    def init(self, p: Params, n: int) -> State:
        return {"v": np.broadcast_to(p["E_L"], (n,)).astype(float).copy(), "w": np.zeros(n), "hold": np.zeros(n)}

    def _step(self, v: np.ndarray, w: np.ndarray, p: Params, current: np.ndarray, dt: Any, share: Any = 1.0) -> Tuple[np.ndarray, np.ndarray]:
        """Runge-Kutta, order 2. ``share`` is the part of the step in which the voltage is free to move."""

        def slope(x, y):
            x = np.minimum(x, self.cutoff)
            push = p["g_L"] * p["D_T"] * np.exp(np.minimum((x - p["V_T"]) / p["D_T"], 25.0))
            return (-p["g_L"] * (x - p["E_L"]) + push - y + current) / p["C"] * share, (p["a"] * (x - p["E_L"]) - y) / p["tau_w"]

        k1, l1 = slope(v, w)
        k2, l2 = slope(v + 0.5 * dt * k1, w + 0.5 * dt * l1)
        return v + dt * k2, w + dt * l2

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        now, hold = (s["v"], s["w"]), s["hold"]
        share: Any = 1.0
        if hold.any():
            share = np.clip(1.0 - hold / dt, 0.0, 1.0)
            s["hold"] = np.maximum(hold - dt, 0.0)
        pausing = p["t_ref"].any()

        def rest(v, w, few, drive, left):
            free = np.clip(1.0 - few["t_ref"] / np.maximum(left, 1e-12), 0.0, 1.0) if pausing else 1.0
            return self._step(v, w, few, drive, left, free)

        when = _finish(s, "w", now, self._step(*now, p, current, dt, share), self.cutoff, "V_r", "b", p, current, dt, rest)
        if pausing:
            s["hold"] = np.where(np.isnan(when), s["hold"], np.maximum(p["t_ref"] - (1.0 - np.nan_to_num(when)) * dt, 0.0))
        return when


def _rate(x: np.ndarray, scale: float) -> np.ndarray:
    """``x / (1 - exp(-x / scale))`` with its limit at zero."""
    ratio = x / scale
    small = np.abs(ratio) < 1e-6
    safe = np.where(small, 1.0, ratio)
    return np.where(small, scale * (1.0 + ratio / 2.0), scale * safe / -np.expm1(-safe))


class HodgkinHuxley(CellModel):
    id = "hh"
    name = "Hodgkin-Huxley"
    summary = "The real machinery: sodium and potassium channels opening and closing."
    reference = "Hodgkin & Huxley 1952, J. Physiol. 117"
    current_unit = "uA/cm2"
    dt = 0.025
    v_range = (-85.0, 50.0)
    resets = False
    params = (
        Param("I", 10.0, 0.0, 60.0, "uA/cm2", "injected current"),
        Param("g_Na", 120.0, 0.0, 200.0, "mS/cm2", "sodium channels (0 is what tetrodotoxin does)"),
        Param("g_K", 36.0, 0.0, 80.0, "mS/cm2", "potassium channels"),
        Param("g_L", 0.3, 0.05, 1.5, "mS/cm2", "leak"),
        Param("E_Na", 50.0, 30.0, 70.0, "mV", "sodium reversal"),
        Param("E_K", -77.0, -95.0, -60.0, "mV", "potassium reversal"),
        Param("E_L", -54.387, -70.0, -45.0, "mV", "leak reversal"),
        Param("T", 6.3, 0.0, 24.0, "C", "temperature"),
    )
    presets = (
        Preset("squid", "Squid giant axon", "The 1952 experiment, at 6.3 C.", {}),
        Preset("warm", "Warmed axon", "At 18.5 C the channels move faster and so do the spikes.", {"T": 18.5, "I": 15.0}),
        Preset("poisoned", "Tetrodotoxin", "Sodium channels blocked: the neuron cannot fire at all.",
               {"g_Na": 0.0, "I": 20.0}),
        Preset("one-spike", "Single spike", "Enough to fire once, not enough to keep going.", {"I": 4.0}),
    )

    @staticmethod
    def _gates(v: np.ndarray):
        a_m = 0.1 * _rate(v + 40.0, 10.0)
        b_m = 4.0 * np.exp(-(v + 65.0) / 18.0)
        a_h = 0.07 * np.exp(-(v + 65.0) / 20.0)
        b_h = 1.0 / (1.0 + np.exp(-(v + 35.0) / 10.0))
        a_n = 0.01 * _rate(v + 55.0, 10.0)
        b_n = 0.125 * np.exp(-(v + 65.0) / 80.0)
        return a_m, b_m, a_h, b_h, a_n, b_n

    # The six rates depend on voltage alone, so they are tabulated once, every
    # 0.05 mV, and read back by straight-line interpolation (error below 1e-6).
    _LOW, _HIGH, _GRID = -150.0, 150.0, 0.05
    _table: np.ndarray | None = None

    @classmethod
    def _lookup(cls, v: np.ndarray) -> np.ndarray:
        """Total rate and resting value of m, h, n: shape (6, neurons)."""
        if cls._table is None:
            grid = np.arange(cls._LOW, cls._HIGH + cls._GRID / 2, cls._GRID)
            rows = cls._gates(grid)
            total = [rows[i] + rows[i + 1] for i in (0, 2, 4)]
            cls._table = np.array(total + [rows[i] / t for i, t in zip((0, 2, 4), total)])
        x = (v - cls._LOW) / cls._GRID
        cell = np.clip(x.astype(int), 0, cls._table.shape[1] - 2)
        left = cls._table[:, cell]
        return left + (x - cell) * (cls._table[:, cell + 1] - left)

    slow_name = ("potassium gate n", "")

    def slow(self, s: State) -> Optional[np.ndarray]:
        return s["gates"][2]

    def init(self, p: Params, n: int) -> State:
        v = np.full(n, -65.0)
        return {"v": v, "gates": self._lookup(v)[3:], "armed": np.ones(n, dtype=bool)}

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        # Exponential Euler, staggered like NEURON's default: stable even mid-spike.
        v = s["v"]
        speed = 3.0 ** ((p["T"] - 6.3) / 10.0)
        table = self._lookup(v)
        goal = table[3:]
        s["gates"] = gates = goal + (s["gates"] - goal) * np.exp(-dt * speed * table[:3])
        m, h, n = gates
        g_na = p["g_Na"] * m * m * m * h
        g_k = p["g_K"] * n * n * n * n
        g_all = g_na + g_k + p["g_L"]
        rest = (g_na * p["E_Na"] + g_k * p["E_K"] + p["g_L"] * p["E_L"] + current) / g_all
        after = rest + (v - rest) * np.exp(-dt * g_all)
        when = np.full(v.shape, np.nan)
        up = (after >= 0.0) & (v < 0.0) & s["armed"]
        if up.any():
            when = np.where(up, _crossing(v, after, 0.0), np.nan)
            s["armed"] = s["armed"] & ~up
        s["armed"] = s["armed"] | (after < -30.0)
        s["v"] = after
        return when


MODELS: Dict[str, CellModel] = {m.id: m for m in (LIF(), Izhikevich(), AdEx(), HodgkinHuxley())}

ALIASES = {
    "leaky": "lif", "integrate-and-fire": "lif", "iz": "izhikevich", "izh": "izhikevich",
    "hodgkin-huxley": "hh", "hodgkinhuxley": "hh", "squid": "hh", "exponential": "adex",
}


def get_model(name: str) -> CellModel:
    key = name.strip().lower().replace("_", "-")
    key = ALIASES.get(key, key)
    if key not in MODELS:
        from ..language.library import find_model

        return find_model(name)
    return MODELS[key]
