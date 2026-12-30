"""Problems that somebody solved on paper."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

from ..analysis.dynamics import follow, setting
from ..analysis.trust import lif_interval, lif_noisy_rate
from ..language.neuro import compile_text
from ..neurons.cable import Cell
from ..neurons.morph import AXON, SOMA, Shape
from ..neurons.simulate import Stimulus, simulate
from .rows import Check, Row

# A neuron that only leaks, and one that fires when it is pushed.
PASSIVE = """neuron passive
  v' = (rest - v + I) / tau
  rest = -65, tau = 20 ms
  fire when v > 1000, then v = -65

neuron sender
  v' = (rest - v + I) / tau
  rest = -65, tau = 20 ms
  fire when v > -30, then v = -65

"""


def fibre(radius: float, length: float, pieces: int, part: int = AXON) -> Shape:
    """A straight cable. Its first piece is as long as it is thick, and counts for the length."""
    x = np.linspace(0, length - 2 * radius, pieces + 1)
    return Shape("line", np.column_stack([0 * x, 0 * x, x]), np.full(x.size, radius), np.arange(-1, pieces), np.array([SOMA] + [part] * pieces))


def _interval() -> List[Row]:
    amps = [210.0, 250.0, 600.0]
    rec = simulate("lif", 3000, params={"I": amps}, traces=False)
    return [Row(f"Time between spikes at {i:g} pA", float(np.diff(t).mean()), lif_interval(i), "ms", 1e-3) for t, i in zip(rec.trains(), amps)]


def _noise() -> List[Row]:
    count, noise, dt = 500, 100.0, 0.05
    rec = simulate("lif", 2200, params={"I": np.full(count, 180.0), "t_ref": 2.0}, dt=dt, seed=3, traces=False, stimulus=Stimulus("noise", noise=noise))
    sigma = 0.1 * noise / math.sqrt(10.0)
    # A simulation looks for the threshold once in every step, which acts like a slightly higher one (Broadie, Glasserman & Kou 1997).
    shift = 0.5826 * sigma * math.sqrt(dt / 10.0)
    return [Row("Firing rate in noise", float((rec.spike_times > 200).sum()) / count / 2.0, lif_noisy_rate(-52.0, sigma, 10.0, -50.0 + shift, -65.0 + shift, 2.0), "Hz", 0.03)]


def turns_of(model: str, preset: str, params: Dict[str, float], low: float, high: float) -> List[float]:
    return [t.at for t in follow(setting(model, preset, params), "I", low, high)[1]]


def _turns() -> List[Row]:
    adex = setting("adex", "tonic", {}).params
    g, a, e, v, d = (float(adex[k]) for k in ("g_L", "a", "E_L", "V_T", "D_T"))
    start = (g + a) * (v - e - d + d * math.log(1 + a / g))
    fitz = setting("fitzhugh-nagumo", "", {}).params
    b, eps, c = (float(fitz[k]) for k in ("b", "eps", "a"))
    edge = math.sqrt(1 - b * eps)
    curve = [(x + c) / b - x + x ** 3 / 3 for x in (-edge, edge)]
    first, second = turns_of("fitzhugh-nagumo", "", {}, 0, 2)
    calm, gone = turns_of("izhikevich", "regular", {}, 0, 20)
    return [Row("AdEx begins to fire", turns_of("adex", "tonic", {}, 0, 1000)[-1], start, "pA", 1e-6), Row("FitzHugh-Nagumo begins to swing", first, curve[0], "", 1e-6),
            Row("FitzHugh-Nagumo stops swinging", second, curve[1], "", 1e-6), Row("Izhikevich loses its rest", calm, 3.7975, "", 1e-6), Row("Izhikevich has no rest left", gone, 4.0, "", 1e-6)]


def cable_voltage(where: float, when: np.ndarray, current: float = 0.1, radius: float = 0.5e-4, length: float = 0.1, inside: float = 100.0, skin: float = 4e4, store: float = 1.0) -> np.ndarray:
    """A leaky cable with sealed ends and a steady current into its beginning (Rall 1969). In cm, ohm, uF and nA, gives mV."""
    reach, tau = math.sqrt(radius * skin / (2 * inside)), skin * store * 1e-3
    long, x, t = length / reach, where / reach, np.asarray(when, dtype=float) / tau
    k = np.arange(1, 400)[:, None]
    fast = 1 + (k * math.pi / long) ** 2
    shape = math.cosh(long - x) / math.sinh(long) - np.exp(-t) / long - 2 / long * (np.cos(k * math.pi * x / long) * np.exp(-fast * t) / fast).sum(0)
    return np.asarray(current * 1e-9 * inside / (math.pi * radius ** 2) * reach * shape * 1e3)


def _cable() -> List[Row]:
    cell = Cell(fibre(0.5, 1000.0, 200), channels="passive", longest=5.01, inside=100.0)
    cell.density["leak"][:], cell.density["cap"][:] = 2.5e-5, 1.0
    cell.inject(0.1, at="soma", start=0.0)
    seen = cell.run(250, dt=0.025, frames=1.0).trace("everywhere")
    volts, at = seen.data - seen.data[:, :1], np.array([10, 50, 249])
    near, far = cable_voltage(0.0, at * seen.dt), cable_voltage(0.1, at * seen.dt)
    return [Row(f"Voltage at the {end}, {t * seen.dt:g} ms after the start", float(volts[i, t]), float(right[k]), "mV", 0.005)
            for i, end, right in ((0, "beginning", near), (-1, "far end", far)) for k, t in enumerate(at)]


def _synapse() -> List[Row]:
    rec = compile_text(PASSIVE + "cell sender A\ncell passive B\npush A with 1000 from 10 to 11 ms\nA -> B strength 4 fade 5 ms delay 1 ms\nrun 100 ms").run()
    volts = rec.traces[0]
    seen = volts.data[1] + 65
    top = int(seen.argmax())
    a, b, c = seen[top - 1: top + 2]
    peak = 4 * 5 / (20 - 5) * ((5 / 20) ** (5 / 15) - (5 / 20) ** (20 / 15))
    late = top + 0.5 * (a - c) / (a - 2 * b + c)
    return [Row("Height of the answer to one spike", float(b - (a - c) ** 2 / (8 * (a - 2 * b + c))), peak, "mV", 0.005),
            Row("Time from its arrival to the top", float(late * volts.dt - rec.spike_times[0] - 1), 5 * 20 / 15 * math.log(4), "ms", 0.01)]


def _touching() -> List[Row]:
    rec = compile_text(PASSIVE + "cell passive A, B\nA -- B strength 0.5\npush A with 10\nrun 400 ms").run()
    a, b = rec.traces[0].data[:, -1] + 65
    return [Row("Voltage of the neuron that is pushed", float(a), 7.5, "mV", 1e-3), Row("Voltage of the neuron that touches it", float(b), 2.5, "mV", 1e-3)]


def _tiring() -> List[Row]:
    rec = compile_text(PASSIVE + "cell sender A\ncell passive B with tau = 1000000 ms\npush A with 600 every 100 ms for 2 ms\nA -> B strength 1 mV tires\nrun 2500 ms").run()
    volts, at = rec.traces[0], rec.spike_times[rec.spike_ids == 0]
    k = (at / volts.dt).astype(int)
    lift = volts.data[1][np.minimum(k + 20, volts.data.shape[1] - 1)] - volts.data[1][k - 5]
    left, full = math.exp(-100 / 800), [1.0]
    for _ in range(3):
        full.append(1 - (1 - full[-1] * 0.5) * left)
    return [Row("Second kick", float(lift[1]), 0.5 * full[1], "mV", 0.005), Row("Fourth kick", float(lift[3]), 0.5 * full[3], "mV", 0.005),
            Row("After many kicks", float(lift[-1]), 0.5 * (1 - left) / (1 - 0.5 * left), "mV", 0.005)]


def _rain() -> List[Row]:
    program = compile_text(PASSIVE + "cell passive E[100]\nrain on E at 800 Hz strength 0.5 mV\nrun 6000 ms")
    program.spec["record"]["voltage"] = 100
    seen = program.run().traces[0]
    volts = seen.data[:, int(200 / seen.dt):] + 65
    return [Row("Mean voltage", float(volts.mean()), 0.5 * 0.8 * 20, "mV", 0.01), Row("How much it moves (standard deviation)", float(volts.std()), math.sqrt(0.5 ** 2 * 0.8 * 20 / 2), "mV", 0.03)]


CHECKS = [
    Check("interval", "The simplest neuron", "How long a leaky neuron needs from one spike to the next.", "Solution of the equation: tau ln((goal - reset) / (goal - threshold))", _interval, 0.5),
    Check("noise", "The simplest neuron in noise", "How often 500 leaky neurons fire when chance pushes them.", "Siegert 1951, Phys. Rev. 81:617, first-passage time; with the step correction of Broadie, Glasserman and Kou 1997", _noise, 2.5),
    Check("turns", "Where firing begins", "The exact input at which a model starts or stops firing.", "Worked out by hand from the equations: where the slope of the resting curve is zero, or its two rates of change cancel", _turns, 1.5),
    Check("cable", "Voltage along a cable", "A leaky fibre of 1 mm with a steady current into one end, in space and time.",
          "Rall 1969, Biophys. J. 9:1483; the numbers of Rallpack 1 (Bhalla, Bilitch and Bower 1992, Trends Neurosci. 15:453)", _cable, 1.5),
    Check("synapse", "One spike through one synapse", "The small hill that one spike makes in the next neuron.", "Solution of the equation: the difference of two exponentials", _synapse, 0.5),
    Check("touching", "Two neurons that touch", "How a steady current spreads through a gap junction.", "Two equations with two unknowns", _touching, 0.5),
    Check("tiring", "A synapse that tires", "How much weaker each kick is when they follow every 100 ms.", "Tsodyks and Markram 1997, PNAS 94:719, solved for regular spikes", _tiring, 1.0),
    Check("rain", "Many random kicks", "Mean and spread of the voltage under 800 small random kicks a second.", "Campbell's theorem for shot noise", _rain, 5.0),
]
