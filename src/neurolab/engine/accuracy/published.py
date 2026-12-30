"""Numbers that are printed in papers."""

from __future__ import annotations

from dataclasses import replace
from typing import List

import numpy as np

from ..analysis.measure import dominant_frequency
from ..neurons.cable import Cell
from .exact import fibre, turns_of
from .rows import Check, Row, references


def _squid_turns() -> List[Row]:
    low, high = turns_of("hh", "", {"E_L": -54.401}, 0, 180)
    return [Row("Steady firing can begin", low, 9.78, "uA/cm2", 0.002), Row("Too much input: firing stops", high, 154.5, "uA/cm2", 0.002)]


def axon_speed(pieces: int, dt: float) -> float:
    """How fast a spike runs along the squid axon of 1952, cut into so many pieces, in m/s."""
    long = 60_000.0
    cell = Cell(fibre(238.0, long, pieces), channels="squid", longest=long / pieces * 1.01, inside=35.4)
    cell.celsius = 18.5
    cell.inject(300_000, at="soma", start=0.2, stop=0.7)
    seen = cell.run(5, dt=dt, frames=max(dt, 0.01)).trace("everywhere")
    path = cell.pieces.path

    def passes(i: int) -> float:
        v = seen.data[i]
        k = int(np.flatnonzero((v[1:] >= -20) & (v[:-1] < -20))[0])
        return float((k + (-20 - v[k]) / (v[k + 1] - v[k])) * seen.dt)

    a, b = (int(np.argmin(np.abs(path - x))) for x in (20_000, 40_000))
    return float(path[b] - path[a]) / 1000 / (passes(b) - passes(a))


def _axon() -> List[Row]:
    return [Row("Speed of the spike", axon_speed(480, 0.00125), 18.8, "m/s", 0.02)]


def _barnacle() -> List[Row]:
    one, two = turns_of("morris-lecar", "class-1", {"phi": 1 / 15}, 0, 250), turns_of("morris-lecar", "class-2", {}, 0, 250)
    return [Row("Class I, firing begins", one[-2] if len(one) > 1 else one[0], 39.963153092743, "uA/cm2", 1e-6), Row("Class I, firing stops", one[-1], 97.787888964022, "uA/cm2", 1e-6),
            Row("Class II, firing begins", two[0], 93.857618373723, "uA/cm2", 1e-6), Row("Class II, firing stops", two[-1], 212.018816100372, "uA/cm2", 1e-6)]


def mean_field(g: float, eta: float, excite: int = 1000, kick: float = 0.1, level: float = 20.0, reset: float = 10.0, tau: float = 20.0, pause: float = 2.0, calm: float = 0.25) -> List[float]:
    """The rates in Hz that a sparse random network can settle at: Brunel 2000, solved for a rate that causes itself."""
    outside = eta * level / (kick * excite * tau)
    t = np.linspace(1e-6, 12, 40001)

    def excess(rate: float) -> float:
        mean = excite * kick * tau * (outside + rate * (1 - calm * g))
        spread = np.sqrt(excite * kick ** 2 * tau * (outside + rate * (1 + calm * g * g)))
        a, b = (reset - mean) / spread, (level - mean) / spread
        y = (np.exp(-t * t + 2 * b * t) - np.exp(-t * t + 2 * a * t)) / t
        return float(1 / (pause + tau * ((y[1:] + y[:-1]) / 2).sum() * (t[1] - t[0])) - rate)

    grid = np.linspace(1e-6, 0.499, 500)
    side = np.sign([excess(x) for x in grid])
    out = []
    for k in np.flatnonzero(np.diff(side)):
        low, high = grid[k], grid[k + 1]
        for _ in range(40):
            middle = (low + high) / 2
            low, high = (middle, high) if np.sign(excess(middle)) == side[k] else (low, middle)
        out.append(1000 * low)
    return out


def _crowd() -> List[Row]:
    from ..networks.network import simulate_network

    def rate(g: float, eta: float) -> float:
        rec = simulate_network(800, params={"neurons": 12500, "J": 0.1, "g": g, "eta": eta, "delay": 1.5}, seed=1)
        return float((rec.spike_times > 200).sum()) / 12500 / 0.6

    nest = references()["nest"]["crowd"]
    steady = rate(5.0, 2.0)
    # In the second state the whole network wanders, so four runs of NEST differ among themselves by 5%.
    return [Row("Steady state, against the equations of the paper", steady, mean_field(5.0, 2.0)[0], "Hz", 0.04), Row("Steady state, against NEST", steady, float(np.mean(nest["5, 2"])), "Hz", 0.04),
            Row("Slow, wandering state, against NEST", rate(4.5, 0.9), float(np.mean(nest["4.5, 0.9"])), "Hz", 0.15)]


def _alpha() -> List[Row]:
    from ..brains.brain import regions, simulate_brain

    rec = simulate_brain(3000, preset="rest", params={"coupling": 0.0, "noise": 0.0, "drive": 220.0, "back": 0.0})
    return [Row("Rhythm of one region", float(dominant_frequency(rec.trace("activity").data[len(regions()) // 2], 4.0)[0]), (8.0, 13.0), "Hz")]


def _joined(one: np.ndarray, two: np.ndarray, count: int) -> int:
    """The size of the largest group in which everybody is joined to everybody, over any number of steps."""
    group = np.arange(count)
    while True:
        low = np.minimum(group[one], group[two])
        new = group.copy()
        np.minimum.at(new, one, low)
        np.minimum.at(new, two, low)
        if (new == group).all():
            return int(np.bincount(group).max())
        group = new


def _worm_wires() -> List[Row]:
    from ..connectomes.measure import largest_part
    from ..connectomes.sources import fetch

    whole = fetch("worm-1986")
    neurons = whole.without("class=muscle, VC6")
    chemical, touching = neurons.chemical, neurons.electrical
    muscle = np.isin(whole.chemical.post, whole.find("class=muscle"))
    rows = [("Chemical connections", chemical.size, 2194), ("Their synapses", float(chemical.count.sum()), 6393), ("Synapses onto muscles", float(whole.chemical.count[muscle].sum()), 1410),
            ("Pairs that touch", touching.size, 514), ("Their gap junctions, without three of a cell with itself", float(touching.count.sum()), 890 - 3),
            ("Neurons that can all reach each other", len(largest_part(neurons)), 237), ("Neurons joined by gap junctions alone", _joined(touching.pre, touching.post, len(neurons)), 248)]
    return [Row(what, float(got), float(right), "", 0.001) for what, got, right in rows]


def _worm_swing() -> List[Row]:
    from ..connectomes.run import GRADED, let_run
    from ..connectomes.sources import fetch

    worm = fetch("worm-1986").without("class=muscle, VC6")
    answer = let_run(worm, {"touch-tail": 2000}, ms=15_000, how=GRADED)
    assert answer.volts is not None
    late = answer.volts[worm.find("front-motor")][:, answer.volts.shape[1] // 2:]
    size = np.linalg.svd(late - late.mean(1, keepdims=True), compute_uv=False) ** 2
    share = 100 * size / size.sum()
    return [Row("Share of the first pattern", float(share[0]), 61.86, "%", 0.05), Row("Share of the second pattern", float(share[1]), 37.36, "%", 0.05)]


def _fly_wires() -> List[Row]:
    from ..connectomes.sources import fetch

    x = fetch("fly").chemical
    strong = x.count >= 5
    return [Row("Connections of five or more synapses", float(strong.sum()), 2_700_513, "", 1e-9),
            Row("Neurons that they join", float(np.unique(np.concatenate([x.pre[strong], x.post[strong]])).size), 134_181, "", 1e-9)]


def _fly_taste() -> List[Row]:
    from ..connectomes.run import let_run
    from ..connectomes.sources import fetch

    fly = fetch("fly")
    rows = [Row(f"Neurons that fire when sugar neurons fire at {hz} Hz", float(let_run(fly, {"sugar-shiu": hz}, trials=30).responders(driven=True).size), right, "", within)
            for hz, right, within in ((10, 45.0, 0.1), (200, 455.0, 0.05))]
    goal, x = fly.find("MN9"), fly.chemical
    signed = x.count * np.where(fly.sign[x.pre] < 0, -1, 1)
    reached = 0
    for k in range(10):
        mixed = replace(fly, chemical=replace(x, count=np.random.default_rng(k).permutation(signed)), sign=np.ones_like(fly.sign))
        reached += bool(let_run(mixed, {"sugar-shiu": 100}, trials=1, seed=k).rate[goal].any())
    return [*rows, Row("Mixed-up brains, of 10, in which sugar still reaches the mouth", float(reached), (0.0, 1.0))]


CHECKS = [
    Check("squid", "When a squid neuron fires for good", "The two inputs between which the equations of Hodgkin and Huxley keep firing. The two papers print different values for the lower one, 9.78 and 9.737. NeuroLab agrees with the older paper.",
          "Guckenheimer and Oliva 2002, SIAM J. Appl. Dyn. Syst. 1:105 (first); Balti, Lanza and Aziz-Alaoui 2015, arXiv:1511.02156 (second)", _squid_turns, 1.0),
    Check("axon", "Speed of a spike in a squid axon", "An axon 0.48 mm thick at 18.5 degrees. The paper calculated 18.8 m/s by hand, and measured 21.2 in the living axon.",
          "Hodgkin and Huxley 1952, J. Physiol. 117:500, page 528", _axon, 3.0),
    Check("barnacle", "The muscle fibre of a barnacle", "Where two versions of the Morris-Lecar model start and stop firing.", "Pavesi 2026, doi:10.5281/zenodo.24015120, bounds proven with interval arithmetic", _barnacle, 1.0),
    Check("crowd", "12,500 neurons", "How often neurons fire in a sparse random network, in two of its states.", "Brunel 2000, J. Comput. Neurosci. 8:183, equations for the mean rate, solved here; NEST 3.11.0, four runs", _crowd, 16.0),
    Check("alpha", "The rhythm of a resting region", "One region of the brain model alone, with steady input.", "Jansen and Rit 1995, Biol. Cybern. 73:357: a rhythm in the alpha range", _alpha, 1.0),
    Check("worm-wires", "The wiring of a worm, counted", "How many connections there are, and how many neurons they join. The paper counts 890 gap junctions. Three of them join a cell to itself, carry no current, and are left out here.", "Varshney et al. 2011, PLoS Comput. Biol. 7:e1001066", _worm_wires, 1.0, "worm-1986"),
    Check("worm-swing", "A worm that is touched", "Touch neurons are pushed, and the motor neurons begin to swing in two patterns. The paper does not say whether the steady part was taken out, which time it used, or exactly which motor neurons. "
          "Here the steady part is out, the time is the last 7.5 seconds, and the neurons are VB and DB.", "Kunert, Shlizerman and Kutz 2014, Phys. Rev. E 89:052805", _worm_swing, 28.0, "worm-1986"),
    Check("fly-wires", "The wiring of a fly, counted", "Connections with five or more synapses, and how many neurons they join.", "Dorkenwald et al. 2024, Nature 634:124", _fly_wires, 2.0, "fly"),
    Check("fly-taste", "Sugar on the tongue of a fly", "All 138,639 neurons run. How many answer, and is it the wiring that decides? The paper used an earlier version of the map.",
          "Shiu et al. 2024, Nature 634:210", _fly_taste, 25.0, "fly"),
]
