"""Use NeuroLab from your own scripts and notebooks.

Three things to build and run: a neuron with its shape, a network, a brain::

    from neurolab import Cell, Network, Brain, plot, save, show

    result = Cell("pyramidal").inject(0.6, start=10, stop=90).run(120)
    show(result)                       # see it move; in the Studio this happens by itself
    save(result, title="First spike")  # keep it with its report

Results of other simulators are welcome too::

    run = neurolab.save(spike_monitor, voltage_monitor, title="My network")

``save`` understands Brian 2 monitors, a Nengo simulator, snnTorch spike
tensors, Neo segments, NEURON vectors and plain arrays. The run then shows up in
``lab results``, with a report, ready to be compared with any other run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import numpy as np

from .core.workspace import find_workspace
from .engine.cable import Cell as Cell
from .engine.importer import open_recording as open_recording
from .engine.morph import Shape as Shape, grow as grow, read_swc as read_swc
from .engine.program import Brain as Brain
from .engine.recording import Recording, Trace
from .engine.runs import Run, save_run
from .engine.simulate import Stimulus as Stimulus, simulate as simulate
from .engine.stage import plot as plot
from .engine.wire import Network as Network


def recording(*things: Any, dt: Optional[float] = None, title: str = "") -> Recording:
    """Turn whatever a simulator gives you into a :class:`Recording`.

    ``dt`` is the time between samples in ms, for tensors that do not carry it.
    """
    if not things:
        raise TypeError("Give me something to save, such as a SpikeMonitor or an array of spike times.")
    first = things[0]
    if isinstance(first, Recording):
        return first
    home, kind = type(first).__module__.split(".")[0], type(first).__name__
    if home == "brian2":
        return Recording.from_brian2(*things, name=title or "Brian 2")
    if home == "nengo":
        return Recording.from_nengo(first, *things[1:], name=title or "Nengo")
    if home == "neo":
        return Recording.from_neo(first, name=title)
    if home == "torch":
        return Recording.from_raster(first, dt or 1.0, name=title or "snnTorch")
    if len(things) == 2 and np.size(first) > 1 and np.ndim(first) == 1:
        # Two arrays of the same length: times with voltage, or times with neuron numbers.
        times, values = np.asarray(first, dtype=float), np.asarray(things[1])
        if values.dtype.kind in "iu" and values.shape == times.shape:
            return Recording.from_spikes(times, values, name=title or "spikes")
        return Recording.from_voltage(times, values, name=title or ("NEURON" if home in ("neuron", "hoc") else "voltage"))
    if len(things) == 1:
        data = np.asarray(first)
        if data.ndim == 1 and data.dtype.kind in "fiu" and (np.diff(data) >= 0).all():
            return Recording.from_spikes(data, name=title or "spikes")
        if data.ndim >= 2:
            return Recording.from_raster(data, dt or 1.0, name=title or "spikes")
    raise TypeError(f"I do not know how to read {kind}. Give spike times in ms, times with voltage, "
                    f"or a monitor from Brian 2, Nengo, snnTorch or Neo.")


def save(*things: Any, title: str = "", dt: Optional[float] = None, workspace: Optional[Path] = None) -> Run:
    """Save results from any simulator next to your NeuroLab runs."""
    rec = recording(*things, dt=dt, title=title)
    rec.meta.setdefault("kind", "script")
    where = Path(workspace) if workspace else find_workspace().path
    return save_run(rec, where / "results", title=title or rec.name)


def show(*things: Any, title: str = "") -> Any:
    """See a result move: the neuron with its shape, the network in space or the brain.

    In the Studio the picture is already beside your code. Anywhere else this writes one page,
    with every chart that :func:`plot` made, and opens it in the browser.
    """
    from .engine import stage
    from .views.stage_page import open_page

    recs = [recording(x) for x in things]
    if stage.folder() is not None:
        for rec in recs:
            if not rec.meta.get("_shown") and not stage.can_show(rec):
                from .engine.panels import of_recording

                for panel in of_recording(rec):
                    stage.add_panel(panel)
        return None
    return open_page(recs, list(stage.PANELS), title)


__all__ = ["Brain", "Cell", "Network", "Shape", "grow", "plot", "read_swc", "show", "Recording", "Run", "Stimulus", "Trace", "open_recording", "recording", "save", "simulate"]
