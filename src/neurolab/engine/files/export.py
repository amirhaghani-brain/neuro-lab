"""Take results out of NeuroLab: tables for a spreadsheet, scripts for Brian 2."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

import numpy as np

from ..neurons.cells import get_model
from ..recording import Recording
from ..neurons.simulate import Stimulus


def write_spikes(rec: Recording, path: Path) -> int:
    """One row per spike: which neuron, when, and the time since its last one."""
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["neuron", "spike", "time_ms", "interval_ms"])
        for unit, train in enumerate(rec.trains()):
            for k, t in enumerate(train):
                gap = f"{t - train[k - 1]:.4f}" if k else ""
                out.writerow([_cell(rec.label(unit)), k + 1, f"{t:.4f}", gap])
    return int(rec.spike_times.size)


def write_signals(rec: Recording, path: Path) -> int:
    """One row per sample. Only signals sampled together fit in one table."""
    if not rec.traces:
        raise ValueError("This run has no signals to export, only spikes.")
    first = rec.traces[0]
    together = [t for t in rec.traces if t.dt == first.dt and t.data.shape[1] == first.data.shape[1]]
    head = ["time_ms"]
    columns = [first.times]
    for t in together:
        for i, row in enumerate(t.data):
            label = f" {t.labels[i]}" if t.labels else (f" {i}" if t.data.shape[0] > 1 else "")
            head.append(_cell(f"{t.name}{label}" + (f" ({t.unit})" if t.unit else "")))
            columns.append(row)
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(head)
        for values in zip(*columns):
            out.writerow([f"{v:.6g}" for v in values])
    return int(first.data.shape[1])


def write_figures(rec: Recording, path: Path) -> int:
    """Every number behind the charts of an analysis, one row each."""
    from ..analysis.panels import as_columns, of_recording

    head, rows = as_columns(of_recording(rec))
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(head)
        out.writerows([[_cell(v) if isinstance(v, str) else v for v in row] for row in rows])
    return len(rows)


def _cell(text: str) -> str:
    """Stop a spreadsheet from running a label as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


# -- Brian 2 ---------------------------------------------------------------------


@dataclass(frozen=True)
class Recipe:
    """How one of NeuroLab's models is written in Brian 2."""

    equations: str
    threshold: str
    reset: str
    start: str
    method: str
    step: float
    refractory: str = "False"
    extra: str = ""


RECIPES: Dict[str, Recipe] = {
    "lif": Recipe(
        "dv/dt = (v_rest - v + R*I*shape(t)) / tau_m : volt (unless refractory)",
        "v >= v_th", "v = v_reset", "v_rest", "exact", 0.01, "t_ref"),
    "izhikevich": Recipe(
        "dv/dt = (0.04*v**2 + 5*v + 140 - u + I*shape(t)) / ms : 1\n"
        "du/dt = a*(b*v - u) / ms : 1",
        "v >= 30", "v = c; u += d", "-65", "rk4", 0.01),
    "adex": Recipe(
        "dv/dt = (g_L*(E_L - v) + g_L*D_T*exp(clip((v - V_T)/D_T, -50, 25)) - w + I*shape(t)) / C : volt (unless refractory)\n"
        "dw/dt = (a*(clip(v, -1*volt, 0*volt) - E_L) - w) / tau_w : amp",
        "v >= 0*mV", "v = V_r; w += b", "E_L", "rk4", 0.01, "t_ref"),
    "hh": Recipe(
        "dv/dt = (g_Na*m**3*h*(E_Na - v) + g_K*n**4*(E_K - v) + g_L*(E_L - v) + I*shape(t)) / C : volt\n"
        "x = v/mV : 1\n"
        "speed = 3**((T - 6.3)/10) : 1\n"
        "dm/dt = speed*((1 - m)/exprel(-(x + 40)/10) - 4*exp(-(x + 65)/18)*m)/ms : 1\n"
        "dh/dt = speed*(0.07*exp(-(x + 65)/20)*(1 - h) - h/(1 + exp(-(x + 35)/10)))/ms : 1\n"
        "dn/dt = speed*(0.1*(1 - n)/exprel(-(x + 55)/10) - 0.125*exp(-(x + 65)/80)*n)/ms : 1",
        "v > 0*mV", "", "-65*mV", "rk4", 0.01, "v > -30*mV", "C = 1*uF/cm**2  # membrane capacitance"),
}
# NeuroLab's unit -> how Brian 2 writes it, and the kind of quantity it is
UNITS = {
    "mV": ("mV", "volt"), "ms": ("ms", "second"), "pA": ("pA", "amp"), "pF": ("pF", "farad"),
    "nS": ("nS", "siemens"), "GOhm": ("Gohm", "ohm"), "uA/cm2": ("uA/cm**2", "amp/meter**2"),
    "mS/cm2": ("msiemens/cm**2", "siemens/meter**2"),
}


def brian2_script(rec: Recording) -> str:
    """A Brian 2 script for the neuron in this run, with exactly its values."""
    m = rec.meta
    if m.get("kind") == "circuit":
        from ..translate.to_brian import circuit_script

        return circuit_script(rec)
    if m.get("kind") == "cell" and m.get("definition"):
        from ..translate.to_brian import cell_script

        return cell_script(rec)
    if m.get("model") not in RECIPES or m.get("kind") != "cell":
        raise ValueError("Only a neuron, or a network from a file, can be written for Brian 2.")
    if m.get("waveform"):
        raise ValueError("This run used a recorded current, which a short script cannot hold. "
                         "Export a run with a simple stimulus instead.")
    stim = Stimulus(**(m.get("stimulus") or {}))
    if stim.noise:
        raise ValueError("This run used noise. Two simulators never draw the same random numbers, "
                         "so the script could not match it. Export a run without noise.")
    cell, recipe = get_model(str(m["model"])), RECIPES[str(m["model"])]
    fixed, declared, given = [], [], []
    for p in cell.params:
        value = m["params"][p.name]
        # Izhikevich's model is written without units, as in the original paper.
        unit, kind = UNITS.get(p.unit if cell.id != "izhikevich" else "", ("", "1"))
        times = f"*{unit}" if unit else ""
        if np.ndim(value):
            declared.append(f"{p.name} : {kind} (constant)")
            given.append(f"cells.{p.name} = [{', '.join(f'{float(v):.10g}' for v in np.ravel(value))}]{times}")
        else:
            fixed.append(f"{p.name} = {float(value):.10g}{times}  # {p.help}")
    if recipe.extra:
        fixed.append(recipe.extra)
    start = [f"cells.v = '{recipe.start}'"]
    if cell.id == "izhikevich":
        start.append("cells.u = 'b*v'")
    if cell.id == "hh":
        rest = cell.init({}, 1)["gates"][:, 0]
        start.append("cells.m, cells.h, cells.n = " + ", ".join(f"{g:.8g}" for g in rest))
    return TEMPLATE.format(
        name=cell.name, run="".join(ch for ch in rec.name if ch.isalnum() or ch in " -_.,=()")[:80],
        reference=cell.reference, step=f"{recipe.step:g}", duration=f"{rec.duration:.10g}",
        fixed="\n".join(fixed), shape=_shape(stim, rec.duration), count=max(1, rec.units),
        equations="\n".join([recipe.equations, *declared]).replace("\n", "\n    "),
        threshold=recipe.threshold, reset=recipe.reset, refractory=recipe.refractory, method=recipe.method,
        start="\n".join(given + start),
    )


def _shape(stim: Stimulus, duration: float) -> str:
    """The stimulus as numpy code that gives its multiplier at each time."""
    stop = duration if stim.stop is None else float(stim.stop)
    since = f"(when - {stim.start:g})" if stim.start else "when"
    level = {
        "ramp": f"{since}/{max(stop - stim.start, 1e-9):.10g}",
        "pulses": f"({since} % {1000.0 / max(stim.frequency, 1e-9):.10g} < {stim.width:g})*1.0",
        "sine": f"0.5 - 0.5*np.cos(2*np.pi*{stim.frequency:g}*{since}/1000)",
    }.get(stim.shape, "1.0")
    return f"np.where((when >= {stim.start:g}) & (when < {stop:.10g}), {level}, 0.0)"


TEMPLATE = '''#!/usr/bin/env python3
"""{name}: the neuron from the NeuroLab run "{run}", in Brian 2.

{reference}
"""

import numpy as np
from brian2 import *

prefs.codegen.target = "numpy"
defaultclock.dt = {step}*ms
duration = {duration}*ms

# The neuron
{fixed}

# The current over time, as a multiplier of I
when = np.arange(0, {duration}, 0.1)
shape = TimedArray({shape}, dt=0.1*ms)

cells = NeuronGroup({count}, """
    {equations}
    """, threshold="{threshold}", reset="{reset}", refractory="{refractory}", method="{method}")
{start}

spikes = SpikeMonitor(cells)
voltage = StateMonitor(cells, "v", record=True, dt=0.1*ms)
run(duration)
print(f"{{spikes.num_spikes}} spikes")

try:
    import neurolab
except ImportError:
    pass  # the simulation works without NeuroLab; saving it there needs NeuroLab
else:
    saved = neurolab.save(spikes, voltage, title="{name} in Brian 2")
    print("Saved in", saved.folder)
    print("Compare it with another run:  lab compare 1 2")
'''
