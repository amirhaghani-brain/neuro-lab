"""Model neurons that copy real human ones, cell by cell.

The Allen Institute measured living neurons from the cortex of people who had
brain surgery: how much a cell resists, how slowly it follows, where it rests,
how much current it takes to fire, and how much faster it fires with more. Those
five numbers fix the adaptive exponential neuron almost completely, without any
fitting: each formula below says which measurement sets which parameter.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

import numpy as np

from ..files.opendata import HumanCell, human_cells
from ..analysis.panels import Panel, line, xy

SHARPNESS = 2.0                                # mV, the usual value for cortical cells; not in the table
FATIGUE_LASTS = {True: 150.0, False: 80.0}     # ms, for exciting and inhibiting cells; not in the table either
PAUSE = 2.0                                    # ms
REFERENCE = "Allen Institute for Brain Science (2015), Allen Cell Types Database, human neurons, celltypes.brain-map.org"


def draw(count: int, exciting: bool, lobe: str = "", seed: int = 1) -> List[HumanCell]:
    """``count`` real cells. When there are fewer, some are used more than once."""
    cells = human_cells(exciting, lobe.capitalize())
    pick = np.random.default_rng([seed, int(exciting)])
    order = np.concatenate([pick.permutation(len(cells)) for _ in range(count // len(cells) + 1)])[:count]
    return [cells[k] for k in order]


def as_adex(cells: Sequence[HumanCell]) -> Dict[str, List[float]]:
    """The parameters of the adaptive exponential neuron, one value for each cell."""
    resistance, tau, rest, rheobase, gain = (np.array([getattr(c, k) for c in cells]) for k in ("resistance", "tau", "rest", "rheobase", "gain"))
    lasts = np.array([FATIGUE_LASTS[c.exciting] for c in cells])
    leak = 1000.0 / resistance                                  # nS, from MOhm
    capacity = tau * leak                                       # pF
    take_off = rest + rheobase / leak + SHARPNESS               # a longer current than the rheobase just reaches this
    reset = np.minimum(rest + 8.0, take_off - 6.0)
    # Every spike costs the charge to climb back from the reset, plus the fatigue it leaves behind.
    # Their sum decides how many spikes one more pA buys, and that is the measured gain.
    fatigue = np.clip((1000.0 / gain - capacity * (take_off - reset)) / lasts, 0.0, 400.0)
    count = len(cells)
    table = {"C": capacity, "g_L": leak, "E_L": rest, "V_T": take_off, "V_r": reset, "b": fatigue, "tau_w": lasts,
             "D_T": np.full(count, SHARPNESS), "a": np.zeros(count), "t_ref": np.full(count, PAUSE)}
    return {k: [round(float(v), 4) for v in column] for k, column in table.items()}


def compare(cells: Sequence[HumanCell]) -> Dict[str, Any]:
    """Do the copies do what the real cells did? Threshold and gain, measured in the copies the way the lab did it."""
    from .simulate import simulate

    params: Dict[str, Any] = {k: np.array(v) for k, v in as_adex(cells).items()}
    rheobase, gain = np.array([c.rheobase for c in cells]), np.array([c.gain for c in cells])

    def spikes(current: np.ndarray) -> np.ndarray:
        return np.array([t.size for t in simulate("adex", 1000, params={**params, "I": current}, traces=False).trains()])

    below, above = spikes(0.95 * rheobase), spikes(1.05 * rheobase)
    copied = (spikes(rheobase + 120.0) - spikes(rheobase + 20.0)) / 100.0
    return {"right_threshold": float(((below == 0) & (above > 0)).mean()), "gain_measured": gain.tolist(), "gain_model": copied.tolist()}


def panels(exciting: Sequence[HumanCell], inhibiting: Sequence[HumanCell]) -> List[Panel]:
    """The real cells behind the model, and how well the copies behave."""
    sets = (("exciting (spiny)", exciting), ("inhibiting (aspiny)", inhibiting))
    unique = [(name, list({c.id: c for c in cells}.values())) for name, cells in sets]
    tests = [(name, compare(cells)) for name, cells in unique]
    top = max(max(t["gain_measured"]) for _, t in tests)
    low = min(min(t["gain_measured"]) for _, t in tests)
    right = sum(t["right_threshold"] * len(t["gain_model"]) for _, t in tests) / sum(len(t["gain_model"]) for _, t in tests)
    return [
        xy("The human neurons in it", [line(name, [c.resistance for c in cells], [c.rheobase for c in cells], style="dots",
                                            labels=[f"cell {c.id}, {c.area or '?'}, layer {c.layer or '?'}" for c in cells]) for name, cells in unique],
           "Input resistance (MOhm)", "Current needed to fire (pA)", log_x=True, log_y=True, note="Each dot is one living neuron, measured by the Allen Institute."),
        xy("Do the copies behave like the originals?", [
            line(name, t["gain_measured"], np.where(np.array(t["gain_model"]) > 0, t["gain_model"], np.nan), style="dots") for name, t in tests] + [
            line("equal", [low, top], [low, top], style="dash", color="soft")],
           "Gain of the real neuron (spikes per second for each pA)", "Gain of its copy", log_x=True, log_y=True,
           note=f"Set by one formula, then measured in the copies the way the lab did it. {right:.0%} of the copies are silent just below "
                "the threshold of their cell and fire just above it."),
    ]
