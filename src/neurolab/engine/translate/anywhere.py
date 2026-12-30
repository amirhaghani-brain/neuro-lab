"""One door to every translation: a neuron or a network in, a file for another language or simulator out.

>>> from neurolab.engine.translate.anywhere import write
>>> print(write(neurolab.sim("adex"), "rust").text)      # doctest: +SKIP

Programs carry NeuroLab's own answer with them. When they run, they compare: spike by spike if
nothing is random, by firing rates if something is.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

from ..language.custom import CustomModel
from ..language.library import as_equations, find_model
from ..neurons.simulate import Stimulus, simulate
from ..recording import Recording
from .plain import Plan, plan_cell, plan_network, slug, write_program
from .tongues import CALLED, TONGUES, translate


@dataclass(frozen=True)
class Target:
    """A place a model can go."""

    key: str
    name: str
    ending: str
    kind: str                            # "language" or "simulator"
    needs: str
    run: Tuple[str, ...]
    about: str


SIMULATORS = (
    Target("brian2", "Brian 2", ".py", "simulator", "Python with brian2 (pip install brian2)", ("python3 {file}",), "A Python simulator that reads equations as they are."),
    Target("neuron", "NEURON", ".py", "simulator", "Python with neuron (pip install neuron) and a C compiler", ("python3 {file}",),
           "The classic for cells with channels. The equations travel as a mechanism in its own language, NMODL."),
    Target("nest", "NEST", ".py", "simulator", "NEST 3 and NESTML (conda install -c conda-forge nest-simulator, then pip install nestml)", ("python3 {file}",),
           "For large networks of point neurons. The equations travel as NESTML. Spikes fall on its time steps, so each can be up to one step late."),
    Target("xppaut", "XPPAUT", ".ode", "simulator", "XPPAUT, from sites.pitt.edu/~phase/bard/bardware/xpp/xpp.html", ("xppaut {file}",),
           "For phase planes and bifurcations of a single neuron."),
)
ABOUT = {
    "python": "Plain Python without any package. The easiest one to read and to change.",
    "rust": "Fast and safe, for embedded work and long runs.",
    "c": "Fast, and runs on nearly every chip. Valid C++ too.",
    "csharp": "For Windows software, games and Unity.",
    "julia": "Fast and close to the mathematics.",
    "matlab": "One function file. GNU Octave, which is free, runs it too, though slowly for networks.",
    "go": "Fast, with short build times.",
    "javascript": "Runs in Node.js. The functions can move to a web page as they are.",
}
TARGETS: Dict[str, Target] = {**{t.key: Target(t.key, t.name, t.ending, "language", t.needs, tuple(t.run), ABOUT[t.key]) for t in (TONGUES[k] for k in ABOUT)},
                              **{t.key: t for t in SIMULATORS}}
ENDINGS = {**{t.ending: t.key for t in reversed(list(TARGETS.values())) if t.ending != ".py"}, ".py": "brian2"}


@dataclass(frozen=True)
class Written:
    """A finished file."""

    file: str
    text: str
    target: Target
    needs: str
    run: Tuple[str, ...]
    check: str                           # what the program compares itself with, in one sentence


def target_of(name: str) -> Target:
    """A target by its name, a common other name, or a file ending."""
    key = name.strip().lower()
    key = {"brian": "brian2", "xpp": "xppaut", "ode": "xppaut", ".ode": "xppaut", "nestml": "nest", "nmodl": "neuron", ".mod": "neuron"}.get(key, key)
    key = key if key in TARGETS else ENDINGS.get(key, CALLED.get(key.lstrip("."), key))
    if key not in TARGETS:
        raise ValueError(f"I cannot write {name}. I can write {', '.join(t.name for t in TARGETS.values())}.")
    return TARGETS[key]


# -- from whatever NeuroLab has, to a plan ----------------------------------------------------------


def plan_of(source: Any) -> Plan:
    """A plan from a run, a Neuro program, or a network description."""
    if isinstance(source, Plan):
        return source
    if isinstance(source, Recording):
        meta = source.meta
        if meta.get("kind") == "circuit":
            if meta.get("driven"):
                raise ValueError("This network was driven from outside while it ran, so a program of its own would not do the same.")
            return plan_network(meta["circuit"], duration=source.duration, dt=meta["dt"], seed=int(meta.get("seed", 1)))
        if meta.get("kind") == "cell":
            count = max([1, *[np.size(v) for v in meta["params"].values()]])
            return plan_cell(meta, source.name, source.duration, count, _cell(meta))
        if meta.get("kind") == "connectome":
            raise ValueError("A run of a whole connectome is too large for a program of its own. Name the diagram in a Neuro program (cell N from worm, then N -> N wired) and export that.")
        raise ValueError("Only a simulated neuron or network can become a program. This result holds measurements, which you can export as a table.")
    if hasattr(source, "spec") and hasattr(source, "seed"):
        return plan_network(source.spec, seed=source.seed)
    if isinstance(source, Mapping) and "groups" in source:
        return plan_network(source)
    raise ValueError("I can translate a run of a neuron or network, a program in Neuro, or a network description.")


def from_toml(text: str, name: str = "model", folder: Optional[Path] = None) -> Any:
    """A network or a neuron from the text of a model file."""
    from ..language.custom import from_text, read_toml
    from ..networks.circuit import complete

    data = read_toml(text, name)
    if "groups" in data:
        return complete(data, name, folder)
    cell = from_text(text, slug(name))
    rec = simulate(cell, 1.0, traces=False, strict=False)
    return plan_cell(rec.meta, rec.name, 500.0, 1, cell)


def _cell(meta: Mapping[str, Any]) -> CustomModel:
    if meta.get("definition"):
        from ..language.custom import from_text

        given = meta["definition"]
        return from_text(given if isinstance(given, str) else given["text"], slug(meta["model"]))
    found = find_model(str(meta["model"]))
    return found if isinstance(found, CustomModel) else as_equations(found.id)


# -- what NeuroLab itself gets -----------------------------------------------------------------------


class TooLong(Exception):
    """The engine's own run would take longer than anybody wants to wait."""


def _spikes(plan: Plan, seed: int, until: float = float("inf")) -> Tuple[np.ndarray, np.ndarray]:
    """The same plan in NeuroLab's engine, with every neuron given by its equations."""
    def watch(_: float) -> None:
        if time.perf_counter() > until:
            raise TooLong

    if plan.shaped is not None:
        group, cell = plan.groups[0], plan.kinds[0].cell
        params = {p.name: np.array(group.each[p.name]) if p.name in group.each else group.params[p.name] for p in cell.params}
        rec = simulate(cell, plan.duration, params=params, stimulus=plan.shaped, seed=seed, dt=plan.dt, traces=False, strict=False, progress=watch)
    else:
        from ..networks.circuit import simulate_circuit

        assert plan.spec is not None
        rec = simulate_circuit({**plan.spec, "neurons": {**plan.spec["neurons"], **{k.key: k.cell.definition.text for k in plan.kinds}}}, duration=plan.duration, dt=plan.dt, seed=seed, progress=watch)
    keep = rec.spike_ids < plan.neurons
    return rec.spike_times[keep], rec.spike_ids[keep]


def answer_of(plan: Plan, patience: float = 6.0, limit: float = float("inf")) -> Dict[str, Any]:
    """What a translation should find: exact spikes, or for a random plan the range of rates over several runs.

    More runs start only while ``patience`` seconds are not over. After ``limit`` seconds it gives up and answers nothing.
    """
    from ... import __version__

    begun = time.perf_counter()
    try:
        times, ids = _spikes(plan, plan.seed, begun + limit)
    except TooLong:
        return {"late": True}
    if not plan.is_random:
        order = np.lexsort((ids, np.ceil(times / plan.dt - 4e-10)))              # as the program meets them: step by step, and within a step neuron by neuron
        return {"spikes": (times[order][:300], ids[order][:300]), "total": int(times.size), "tolerance": 0.01, "version": __version__}
    took = max(time.perf_counter() - begun, 1e-3)
    runs = [ids, *[_spikes(plan, plan.seed + n)[1] for n in range(1, min(6, 1 + int(patience / took)))]]
    rates = []
    for g in plan.groups:
        room = g.count * plan.duration / 1000.0
        counts = np.array([np.count_nonzero((x >= g.first) & (x < g.first + g.count)) for x in runs]) / room
        # Wide on purpose: a right translation should pass with any seed, a wrong constant or a wrong unit should not.
        loose = float(np.ptp(counts)) + 0.2 * float(counts.mean()) + 4.0 * np.sqrt(max(float(counts.mean()), 0.5 / room) / room) + 1.0 / room
        rates.append((max(0.0, round(float(counts.min() - loose), 3)), round(float(counts.max() + loose), 3)))
    return {"rates": rates, "runs": len(runs), "version": __version__}


# -- writing ------------------------------------------------------------------------------------------


def refusal(plan: Plan, target: str) -> str:
    """Why this plan cannot go there, or nothing."""
    key = target_of(target).key
    if key in ("neuron", "nest"):
        from .scripts import refuse

        try:
            refuse(plan, TARGETS[key].name)
        except ValueError as error:
            return str(error)
    if key == "xppaut" and (plan.neurons != 1 or plan.ways or plan.rain or plan.inputs):
        return "XPPAUT works on a single neuron without connections."
    if key == "xppaut" and plan.groups[0].noise:
        return "This neuron gets random input, and XPPAUT cannot repeat that."
    if key == "brian2" and plan.shaped is not None and plan.shaped.noise:
        return "This run used noise. Two simulators never draw the same random numbers, so a Brian 2 script could not be compared with it."
    return ""


def write(source: Any, target: str, *, name: str = "", answer: Optional[Mapping[str, Any]] = None, check: bool = True, stem: str = "") -> Written:
    """Translate a neuron or network.

    ``source`` is a run, a Neuro program or a network description; ``target`` a name such as
    ``"rust"`` or ``"nest"``. ``check`` puts NeuroLab's own spikes or rates into the file, and
    ``stem`` is the file's name without its ending.
    """
    goal, plan = target_of(target), plan_of(source)
    why = refusal(plan, goal.key)
    if why:
        raise ValueError(why)
    if name:
        plan = replace(plan, name=name)
    given = stem
    stem = given or slug(plan.name) + (f"-{goal.key}" if goal.kind == "simulator" and goal.ending == ".py" else "")     # never a file called neuron.py: it would hide the package
    if goal.key == "brian2":
        from ..files.export import brian2_script

        text, said = brian2_script(source if isinstance(source, Recording) else _as_run(plan)), "It prints its spike counts, to compare by eye."
    elif goal.key == "xppaut":
        from .to_xpp import write_xpp

        text, said = write_xpp(plan), "Nothing: XPPAUT is a workbench, not a script."
    else:
        answer = answer if answer is not None else answer_of(plan) if check else {}
        if goal.key == "neuron":
            from .to_neuron import write_neuron

            text = write_neuron(plan, answer)
        elif goal.key == "nest":
            from .to_nest import write_nest

            text = write_nest(plan, answer)
        else:
            title = re.sub(r"\W+", "_", stem, flags=re.ASCII).strip("_") or "model"
            if not given and goal.key == "python" and title in sys.stdlib_module_names:
                title += "_model"
            if not title[0].isalpha() or goal.key == "matlab" and len(title) > 60:
                title = "model_" + title[:50]
            if given and goal.key == "matlab" and title != given:
                raise ValueError(f"MATLAB finds a function by its file name, so that name may hold only letters, digits and _. Take {title}.m, for example.")
            text = translate(write_program(plan, answer or None), goal.key, title)
            stem = given or title
        said = _what_is_checked(answer)
    file = stem + goal.ending
    return Written(file, text, goal, goal.needs.format(stem=stem, file=file), tuple(line.format(stem=stem, file=file) for line in goal.run), said)


def _what_is_checked(answer: Mapping[str, Any]) -> str:
    if answer.get("spikes") is not None:
        n = int(answer["total"])
        return f"NeuroLab's own run: {n} spike{'s' * (n != 1)}" + (", the first 300 one by one." if n > 300 else ", one by one.")
    if answer.get("rates") is not None:
        runs = answer.get("runs", 1)
        return f"The firing rates of {runs} runs in NeuroLab, because something in it is random." if runs > 1 else "The firing rates of a run in NeuroLab, because something in it is random."
    return "Nothing: NeuroLab's own run of it takes too long." if answer.get("late") else "Nothing."


def _as_run(plan: Plan) -> Recording:
    """The notes that a run of this plan would have, without running it."""
    assert plan.spec is not None
    return Recording(plan.name, plan.duration, units=plan.neurons, meta={"kind": "circuit", "circuit": dict(plan.spec), "dt": plan.dt, "seed": plan.seed})


def cell_plan(model: str, *, preset: str = "", params: Optional[Mapping[str, Any]] = None, duration: float = 500.0, stimulus: Optional[Stimulus] = None) -> Plan:
    """A neuron from the library, without running it first."""
    cell = find_model(model)
    equations = cell if isinstance(cell, CustomModel) else as_equations(cell.id)
    rec = simulate(equations, 1.0, preset=preset, params=params, stimulus=stimulus, traces=False, strict=False)
    return plan_cell(rec.meta, rec.name, duration, 1, equations)


def everywhere(source: Any, answer: Optional[Mapping[str, Any]] = None) -> List[Tuple[Target, str]]:
    """Every target, with the reason where this one cannot go."""
    plan = plan_of(source)
    return [(t, refusal(plan, t.key)) for t in TARGETS.values()]
