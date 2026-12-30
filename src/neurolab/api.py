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

import textwrap
from pathlib import Path
from typing import Any, Optional

import numpy as np

from .core.workspace import find_workspace
from .engine.neurons.cable import Cell as Cell
from .engine.files.importer import open_recording as open_recording
from .engine.neurons.morph import Shape as Shape, grow as grow, read_swc as read_swc
from .engine.brains.program import Brain as Brain
from .engine.recording import Recording, Trace
from .engine.runs import Run, save_run
from .engine.neurons.simulate import Stimulus as Stimulus, simulate as simulate
from .engine.stage import plot as plot
from .engine.networks.wire import Network as Network
from .flow import Flow as Flow
from .flow.pictures import digits_to_learn as digits  # noqa: F401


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


def neuro(program: Any, duration: Optional[float] = None, seed: int = 1, **numbers: float) -> Recording:
    """Run a program in Neuro, from its text or its file::

        result = nl.neuro('''
        neuron leaky
          v' = (rest - v + I) / tau
          rest = -65 mV, tau = 10 ms
          fire when v > -50, then v = rest
        cell A
        push A with 20
        ''', 300)

    ``numbers`` change numbers of the program by their path, with a double underline for the dot: ``A__tau=20``.
    """
    from .engine import stage
    from .engine.networks.circuit import simulate_circuit
    from .engine.language.neuro import compile_file, compile_text

    is_file = isinstance(program, Path) or (isinstance(program, str) and "\n" not in program.strip() and program.strip().endswith(".neuro"))
    made = compile_file(Path(program)) if is_file else compile_text(textwrap.dedent(str(program)).strip("\n") + "\n")
    rec = simulate_circuit(made.spec, params={k.replace("__", "."): float(v) for k, v in numbers.items()}, duration=duration, seed=seed)
    stage.send(rec)
    return rec


def export(source: Any, file: Any, to: str = "", check: bool = True) -> Path:
    """Write a model as a program in another language, or for another simulator::

        nl.export(result, "model.rs")                # Rust; also .c .cs .jl .m .go .js .ode
        nl.export(result, "model.py", to="neuron")   # or brian2, nest, python

    ``source`` is a simulation, or a program from :func:`open_model`. The program carries NeuroLab's spikes and
    compares itself with them, unless ``check`` is False.
    """
    from .engine.translate import anywhere

    target = Path(file)
    made = anywhere.write(source, to or target.suffix.lower(), check=check, stem=target.stem)
    if target.suffix != made.target.ending:
        raise ValueError(f"A file for {made.target.name} ends in {made.target.ending}.")
    target.write_text(made.text, encoding="utf-8")
    return target


def open_model(file: Any) -> Any:
    """A model from a file: NeuroML (``.nml``), XPPAUT (``.ode``) or Neuro (``.neuro``)::

        model = nl.open_model("cell.nml")
        print(model.text)                            # the same model as a program in Neuro
        result = model.run(300)
    """
    from .engine.language.neuro import compile_file, compile_text
    from .engine.translate.incoming import arrive

    path = Path(file)
    return compile_file(path) if path.suffix.lower() == ".neuro" else compile_text(arrive(path).text, path.stem)


def connectome(name: str, workspace: Optional[Path] = None, get: bool = False) -> Any:
    """Open the wiring of a brain: a published one, one of your own, or a file.

    ::

        fly = nl.connectome("fly")
        nl.show(fly.run({"sugar-shiu": 100}, watch="MN9"))
        small = fly.edit("around MN9, 2 steps, from, at least 5")
        small.keep_as("feeding")

    Published ones are fetched once, with ``get=True`` or ``lab connectome get fly``.
    """
    from .engine.connectomes.shelf import open_connectome
    from .engine.connectomes.sources import PUBLISHED, fetch

    if get and name.lower() in PUBLISHED:
        return fetch(name)
    return open_connectome(name, workspace or find_workspace().path)


def practice(name: str = "tetrode") -> Recording:
    """A recording made by NeuroLab, whose true answer is known: ``tetrode``, ``links`` or ``arm``."""
    from .engine.files.practice import practice as make

    return make(name if name.startswith("practice/") else f"practice/{name}")


def sort(rec: Recording, level: float = 4.5, **more: Any) -> Recording:
    """Find the spikes in a raw recording and say which neuron each one came from. ``level`` counts in units of the noise."""
    from .engine.analysis.sorting import sort as work

    return work(rec, level=level, **more)


def decode(rec: Recording, target: Optional[Recording] = None, **more: Any) -> Recording:
    """Follow a movement, or another signal, from the spikes of many neurons. It is always tested on a part it has not seen."""
    from .engine.analysis.decode import movement

    return movement(rec, target, **more)


def show(*things: Any, title: str = "") -> Any:
    """See a result move: the neuron with its shape, the network in space or the brain.

    In the Studio the picture is already beside your code. Anywhere else this writes one page,
    with every chart that :func:`plot` made, and opens it in the browser.
    """
    from .engine import stage
    from .views.alone import open_page

    recs = [recording(x) for x in things]
    if stage.folder() is not None:
        for rec in recs:
            if not rec.meta.get("_shown") and not stage.can_show(rec):
                from .engine.analysis.panels import of_recording

                for panel in of_recording(rec):
                    stage.add_panel(panel)
        return None
    return open_page(recs, list(stage.PANELS), title)


__all__ = ["Brain", "Cell", "Network", "Shape", "decode", "grow", "neuro", "plot", "practice", "read_swc", "show", "sort", "Recording", "Run", "Stimulus", "Trace", "open_recording", "recording", "save", "simulate"]
