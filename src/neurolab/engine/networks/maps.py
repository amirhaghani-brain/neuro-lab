"""Maps of networks and of the brain: one whole simulation for every combination of two numbers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..brains import brain
from . import circuit, network
from ..analysis import panels
from ..analysis.measure import measure, population
from ..recording import Recording
from ..together import run_all

NETWORK = {"rate": ("Firing rate", "Hz"), "rhythm": ("Rhythm of the group", "Hz"), "synchrony": ("How much it fires in waves", ""),
           "irregularity": ("Irregularity of each neuron (CV)", "")}
BRAIN = {"rhythm": ("Main rhythm", "Hz"), "size": ("Size of the waves", "mV"), "coherence": ("How much regions move together", "")}


def _one(job: Tuple[str, Any, str, Dict[str, float], float, int, str, str]) -> float:
    """One point of the map. Runs in a process of its own."""
    sort, spec, preset, params, duration, seed, what, group = job
    try:
        if sort == "brain":
            m = measure(brain.simulate_brain(duration, preset=preset or "rest", params=params, seed=seed))
            value = {"rhythm": m["rhythm_hz"], "size": m["amplitude_mv"], "coherence": m["coherence"]}[what]
        else:
            rec = (circuit.simulate_circuit(spec, params=params, duration=duration, seed=seed) if sort == "circuit" else
                   network.simulate_network(duration, preset=preset, params=params, seed=seed))
            low, high = next((lo, hi) for name, lo, hi in rec.groups if name == group)
            keep = (rec.spike_ids >= low) & (rec.spike_ids < high)
            p = population(Recording("", rec.duration, rec.spike_times[keep], rec.spike_ids[keep] - low, high - low))
            value = {"rate": p["rate_hz"], "rhythm": p["rhythm_hz"], "synchrony": p["synchrony"], "irregularity": p["isi_cv"]}[what]
    except (FloatingPointError, ArithmeticError):
        return float("nan")
    return float("nan") if value is None else float(value)


def wide_map(kind: Any, x: Tuple[str, Sequence[float]], y: Tuple[str, Sequence[float]], *, preset: str = "", params: Optional[Mapping[str, float]] = None,
             what: str = "", group: str = "", duration: Optional[float] = None, seed: int = 1, workspace: Optional[Path] = None,
             tell: Optional[Callable[[float], None]] = None) -> Recording:
    """Simulate a network or the brain at every point of a grid."""
    known = BRAIN if kind.sort == "brain" else NETWORK
    what = what or next(iter(known))
    if what not in known:
        raise ValueError(f"I cannot measure '{what}' here. Choose from: {', '.join(known)}")
    if x[0] == y[0]:
        raise ValueError("Choose two different numbers")
    xs, ys = np.array(x[1], dtype=float), np.array(y[1], dtype=float)
    if xs.size * ys.size > 1600:
        raise ValueError("That is more than 1,600 simulations. Use fewer steps, such as --x name=1:5:8")
    spec: Any = None
    if kind.sort == "circuit":
        spec = circuit.read_circuit(kind.file)
        circuit.change(spec, {x[0]: float(xs[0]), y[0]: float(ys[0]), **(params or {})})  # finds wrong names before the work starts
        groups = list(spec["groups"])
        length = min(duration or spec["time"], duration or 1000.0)
    else:
        for name in (x[0], y[0]):
            next((p for p in kind.params if p.name == name), None) or _unknown(kind, name)
        groups = [] if kind.sort == "brain" else [name for name, _, _ in network.simulate_network(1.0, preset=preset).groups]
        length = duration or (6000.0 if kind.sort == "brain" else 500.0)
    if group and group not in groups:
        raise ValueError(f"There is no group called '{group}'. It has: {', '.join(groups) or 'none'}")
    group = group or (groups[0] if groups else "")
    jobs = [(kind.sort, spec, preset, {**(params or {}), x[0]: float(a), y[0]: float(b)}, length, seed, what, group) for b in ys for a in xs]
    grid = np.array(run_all(_one, jobs, tell)).reshape(ys.size, xs.size)
    title, unit = known[what]
    whose = f" of {group}" if group else ""
    said = [f"{title}{whose} goes from {np.nanmin(grid):.3g} to {np.nanmax(grid):.3g} {unit}".rstrip() + "."] if np.isfinite(grid).any() else \
        [f"{title}{whose} could not be measured anywhere on this map."]
    if np.isfinite(grid).any():
        r, c = np.unravel_index(int(np.nanargmax(grid)), grid.shape)
        said.append(f"It is highest at {x[0]} = {xs[c]:.3g} and {y[0]} = {ys[r]:.3g}.")
        if np.isnan(grid).any():
            said.append(f"{np.isnan(grid).sum()} of the {grid.size} points have no " + ("clear rhythm." if what == "rhythm" else "value."))
    label = " ".join(q for q in (kind.id, preset) if q)
    return panels.analysis(f"{label}: {title.lower()}{whose} for {x[0]} and {y[0]}", said, [panels.heat(title + whose, grid, x[0], y[0], unit, xs=xs, ys=ys)],
                           key=[["Lowest", float(np.nanmin(grid)), unit], ["Highest", float(np.nanmax(grid)), unit]] if np.isfinite(grid).any() else [],
                           tool="map", reference=kind.reference, seed=seed, duration=length,
                           notes=[f"{grid.size} simulations of {length:g} ms each, all with the same random numbers."],
                           data={"model": kind.id, "x": [x[0], xs], "y": [y[0], ys], "measure": what, "group": group, "grid": grid})


def _unknown(kind: Any, name: str) -> None:
    raise KeyError(f"The {kind.id} has no parameter '{name}'. It has: {', '.join(p.name for p in kind.params)}")
