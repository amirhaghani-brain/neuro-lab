"""An example recording, for people who want to try things before they have their own.

It is honest about what it is: a simulated cell. That has one advantage over a
real one. Its true values are known, so you can see whether a fit finds them.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ..recording import Trace
from ..neurons.simulate import simulate

NAME = "example-cell.csv"
TRUTH = {"C": 180.0, "g_L": 11.0, "E_L": -68.0, "V_T": -51.0, "D_T": 2.5, "a": 3.0, "tau_w": 120.0, "b": 50.0, "V_r": -60.0}
ABOUT = ("A simulated cortical cell under a restless current, with the noise of an amplifier added. It was made "
         "with C = 180 pF, g_L = 11 nS, tau_w = 120 ms and b = 50 pA, so you can see whether a fit finds them.")


def write_example(path: Path, duration: float = 3000.0, dt: float = 0.1, seed: int = 0) -> Path:
    """Write time, voltage and current to a CSV file, like an export from a recording program."""
    rng = np.random.default_rng(seed)
    steps, keep = int(round(duration / dt)), float(np.exp(-dt / 5.0))
    push = 150.0 * np.sqrt(1.0 - keep * keep) * rng.standard_normal(steps)
    current = np.zeros(steps)
    for k in range(1, steps):
        current[k] = keep * current[k - 1] + push[k]
    rec = simulate("adex", duration, params=TRUTH, waveform=Trace("current", current + 350.0, dt, "pA"))
    volts, amps = rec.trace("voltage"), rec.trace("current")
    noisy = volts.data[0] + 0.2 * rng.standard_normal(volts.data.shape[1])
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, np.c_[volts.times, noisy, amps.data[0]], delimiter=",", header="time (ms),Vm (mV),I (pA)",
               comments="", fmt=("%.1f", "%.2f", "%.1f"))
    return path
