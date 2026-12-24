"""What a scanner would see of the simulated brain, and where electrodes sit on the head.

A scanner does not see neurons. It sees blood that arrives seconds later. To
compare a simulation with a measurement, the same blur has to be put on both.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, Tuple

import numpy as np

from .brain import regions

# Standard places on the head, as two angles in degrees (theta from the top, phi around), 10-10 system
_PLACES = """Fp1 -92 -72 Fpz 92 90 Fp2 92 72 AF7 -92 -54 AF3 -74 -65 AFz 69 90 AF4 74 65 AF8 92 54 F7 -92 -36 F5 -75 -41 F3 -60 -51 F1 -50 -68
Fz 46 90 F2 50 68 F4 60 51 F6 75 41 F8 92 36 FT7 -92 -18 FC5 -72 -21 FC3 -50 -28 FC1 -32 -45 FCz 23 90 FC2 32 45 FC4 50 28 FC6 72 21
FT8 92 18 T9 -115 0 T7 -92 0 C5 -69 0 C3 -46 0 C1 -23 0 Cz 0 0 C2 23 0 C4 46 0 C6 69 0 T8 92 0 T10 115 0 TP7 -92 18 CP5 -72 21 CP3 -50 28
CP1 -32 45 CPz 23 -90 CP2 32 -45 CP4 50 -28 CP6 72 -21 TP8 92 -18 P7 -92 36 P5 -75 41 P3 -60 51 P1 -50 68 Pz 46 -90 P2 50 -68 P4 60 -51
P6 75 -41 P8 92 -36 PO7 -92 54 PO3 -74 65 POz 69 -90 PO4 74 -65 PO8 92 -54 O1 -92 72 Oz 92 -90 O2 92 -72 Iz 115 -90"""
OLD_NAMES = {"T3": "T7", "T4": "T8", "T5": "P7", "T6": "P8"}


@lru_cache(maxsize=1)
def places() -> Dict[str, Tuple[float, float, float]]:
    """Electrodes on a head of radius 1: x to the right, y to the front, z up."""
    words = _PLACES.split()
    out = {}
    for name, theta, phi in zip(words[::3], words[1::3], words[2::3]):
        t, p = math.radians(float(theta)), math.radians(float(phi))
        out[name] = (math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t))
    return out


def place_of(label: str) -> str:
    """The standard name behind a channel label such as ``Fc5.`` or ``EEG O1-REF``. Empty when there is none."""
    text = label.upper().replace("EEG", "").strip(" .")
    text = text.split("-")[0].strip(" .")
    text = OLD_NAMES.get(text, text)
    return next((name for name in places() if name.upper() == text), "")


# -- fMRI ---------------------------------------------------------------------------------------------


def bold(rates: np.ndarray, dt: float, tr: float = 1000.0, settle: float = 20_000.0) -> np.ndarray:
    """The slow blood signal that follows from firing rates (one row per region), one value every ``tr`` ms.

    Balloon-Windkessel model with the values of Friston et al. 2003, NeuroImage 19:1273-1302.
    """
    kappa, gamma, tau, alpha, rho, v0 = 0.65, 0.41, 0.98, 0.32, 0.34, 0.02
    h = dt / 1000.0
    if not 0 < h <= 0.1:
        raise ValueError("the blood model needs steps of 100 ms or less")
    drive = (rates - rates.mean(axis=1, keepdims=True)) / 5.0  # 5 spikes a second is the most a region can do
    n = rates.shape[0]
    signal, flow, volume, oxygen = np.zeros(n), np.ones(n), np.ones(n), np.ones(n)
    every = max(1, int(round(tr / dt)))
    out = []
    for k in range(rates.shape[1]):
        signal = signal + h * (drive[:, k] - kappa * signal - gamma * (flow - 1.0))
        flow = np.maximum(flow + h * signal, 0.01)
        gone = volume ** (1.0 / alpha)
        oxygen = oxygen + h / tau * (flow * (1.0 - (1.0 - rho) ** (1.0 / flow)) / rho - gone / volume * oxygen)
        volume = volume + h / tau * (flow - gone)
        if (k + 1) % every == 0:
            out.append(v0 * (7.0 * rho * (1.0 - oxygen) + 2.0 * (1.0 - oxygen / volume) + (2.0 * rho - 0.2) * (1.0 - volume)))
    table = np.array(out).T
    return table[:, int(settle / tr):] if table.shape[1] > 2 * settle / tr else table


def together(series: np.ndarray) -> np.ndarray:
    """How alike each pair of regions rises and falls (functional connectivity): correlations, with zeros on the diagonal."""
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.nan_to_num(np.corrcoef(series))
    np.fill_diagonal(out, 0.0)
    return out


def cortex_pairs() -> np.ndarray:
    """Every pair of cortical regions, once: a mask over the 76 x 76 table."""
    cortex = np.array([r.lobe != "Deep" for r in regions()])
    return np.triu(np.outer(cortex, cortex), 1)


def match(a: np.ndarray, b: np.ndarray, pairs: np.ndarray) -> float:
    """Correlation of two tables over the chosen pairs: 1 is the same pattern, 0 is none."""
    x, y = a[pairs], b[pairs]
    return float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else 0.0


# -- the scalp ------------------------------------------------------------------------------------------


def band_power(signals: np.ndarray, dt: float, low: float, high: float) -> np.ndarray:
    """Power between two frequencies, for every row."""
    from .measure import spectrum

    out = []
    for row in signals:
        freqs, power = spectrum(row, dt)
        band = (freqs >= low) & (freqs < high)
        out.append(float(power[band].sum() * (freqs[1] - freqs[0])))
    return np.array(out)
