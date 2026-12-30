"""What other simulators answer to the same question.

Their answers were made with ``tools/references.py`` and are kept in ``data/references.json``, so nobody needs to
install them. NEURON used its own ``hh`` and ``pas``, NEST its own neurons. ``tools/references.py`` says with which steps:
a thousandth of a millisecond for single neurons and branches, 0.1 ms for the 12,500 neurons in NEST.
"""

from __future__ import annotations

from typing import List, Sequence

import numpy as np

from ..neurons.cable import Cell
from ..neurons.simulate import simulate
from .rows import Check, Row, references

def _trains(got: Sequence[float], right: Sequence[float], name: str, within: float) -> List[Row]:
    """The same number of spikes, and the last one at the same time: every small error on the way has added up by then."""
    return [Row(f"{name}: spikes", float(len(got)), float(len(right)), "", 0.0), Row(f"{name}: time of the last one", float(got[min(len(got), len(right)) - 1]) if len(got) else float("nan"), float(right[-1]), "ms", within)]


def _patch() -> List[Row]:
    return [row for current, right in references()["neuron"]["patch"].items()
            for row in _trains(simulate("hh", 200, params={"I": float(current)}, traces=False).spike_times, right, f"{current} uA/cm2", 0.005)]


def _tree() -> List[Row]:
    told = references()["neuron"]["passive"]
    cell = Cell(told["cell"], seed=told["seed"], channels="passive")
    far = told["far"]
    ohms = cell.links().solver(cell.density["leak"] * cell.area * 10).columns(np.array([0, far])) * 1000
    return [Row("Resistance at the cell body", float(ohms[0, 0]), told["at_soma"], "MOhm", 1e-6), Row("From the cell body to the tip of a branch", float(ohms[far, 0]), told["to_tip"], "MOhm", 1e-6),
            Row("Resistance at that tip", float(ohms[far, 1]), told["at_tip"], "MOhm", 1e-6)]


def _branched() -> List[Row]:
    told = references()["neuron"]["branched"]
    cell = Cell(told["cell"], seed=told["seed"], channels="squid")
    cell.inject(told["current"], at="soma", start=told["start"])
    seen = cell.run(60, dt=0.01, frames=0.05).trace("everywhere")

    def passes(v: np.ndarray, level: float = -20.0) -> np.ndarray:
        k = np.flatnonzero((v[1:] >= level) & (v[:-1] < level))
        return np.asarray((k + (level - v[k]) / (v[k + 1] - v[k])) * seen.dt)

    return [*_trains(passes(seen.data[0]), told["soma"], "Cell body", 0.005), *_trains(passes(seen.data[told["far"]]), told["tip"], "Tip of the axon", 0.005)]


def _nest(model: str, dt: float) -> List[Row]:
    return [row for name, right in references()["nest"][model].items() for row in _trains(simulate(model, 400, preset=name, dt=dt, traces=False).spike_times, right, name.capitalize(), 0.005)]


CHECKS = [
    Check("neuron-patch", "Squid membrane in NEURON", "One patch of membrane with a steady current for 200 ms.", "NEURON 9.0.2, its own hh, variable step with tolerance 1e-9", _patch, 1.0),
    Check("neuron-tree", "A branched neuron at rest in NEURON", "A pyramidal cell of 960 pieces: how strongly a current moves the voltage near and far.", "NEURON 9.0.2, its own pas and Impedance tool", _tree, 0.5),
    Check("neuron-spike", "A branched neuron that fires in NEURON", "A basket cell of 524 pieces. Spikes begin near the cell body and run out to the tip of the axon.", "NEURON 9.0.2, its own hh, 1,000 steps per millisecond", _branched, 4.0),
    Check("nest-adex", "Three firing patterns in NEST", "The adaptive exponential neuron: tonic, adapting and bursting.", "NEST 3.11.0, aeif_cond_exp, 1,000 steps per millisecond", lambda: _nest("adex", 0.01), 2.0),
    Check("nest-izhikevich", "Izhikevich's neurons in NEST", "Regular, chattering and fast.", "NEST 3.11.0, izhikevich with consistent integration, 1,000 steps per millisecond", lambda: _nest("izhikevich", 0.01), 2.0),
]
