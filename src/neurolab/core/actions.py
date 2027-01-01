"""What NeuroLab can do, without any screen: used by the commands, the dashboard and assistants."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..engine.brains import brain
from ..engine.networks import circuit, network
from ..engine.neurons.cells import MODELS, CellModel, Param, Preset, get_model
from ..engine.language.library import as_equations, find_model, key_of, own_files, shelf, what_is
from ..engine.language.formula import closest
from ..engine.files.importer import open_recording
from ..engine.recording import Recording, Trace
from ..engine.runs import rerun
from ..engine.neurons.simulate import Stimulus, simulate
from ..engine.analysis.trust import Check, check_data, check_fit, check_run
from . import packs

GROUPS = ("network", "brain")
DEFAULT_TIME = {"lif": 300.0, "hh": 100.0, "network": 500.0, "brain": 5000.0}  # ms; 500 for the others
NETWORKS = Path(__file__).resolve().parent.parent / "data" / "networks"
SHORT = {"lif": "LIF", "adex": "AdEx"}
SOURCES = {"network": "Brunel 2000, J. Comput. Neurosci. 8:183-208", "brain": brain.REFERENCE}


@dataclass(frozen=True)
class Kind:
    """One thing that can be simulated, described for a menu."""

    id: str
    name: str
    summary: str
    params: Tuple[Param, ...]
    presets: Tuple[Preset, ...]
    reference: str
    sort: str = "cell"  # cell, network, circuit (a network from a file) or brain
    file: Optional[Path] = None

    @property
    def time(self) -> float:
        return DEFAULT_TIME.get(self.id, 500.0)

    @property
    def quick(self) -> bool:
        """Checking repeats a run a few times. For these that takes about a second."""
        return self.sort == "cell" and self.id != "hh"

    def numbers(self) -> Dict[str, float]:
        """Everything that -p can change in a network from a file, with its value."""
        return circuit.numbers_of(circuit.read_circuit(self.file)) if self.sort == "circuit" and self.file else {}


def _cell_kind(m: CellModel, name: str = "", file: Optional[Path] = None) -> Kind:
    return Kind(name or m.id, m.name, m.summary, m.params, m.presets, m.reference, file=file)


def _circuit_kind(path: Path, name: str = "") -> Kind:
    """Only the words at the top, so that listing many files stays quick."""
    from ..engine.language.custom import read_toml

    if path.suffix.lower() == ".neuro":
        said = next((line.lstrip("# ").strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.startswith("#") and line.strip("# ")), "")
        return Kind(name or path.stem, path.stem, said or "A program in Neuro.", (), (), "", "circuit", path)
    data = read_toml(path.read_text(encoding="utf-8-sig"), path.name)
    return Kind(name or path.stem, str(data.get("name") or path.stem), str(data.get("about") or "A network from a file."), (), (),
                str(data.get("reference") or ""), "circuit", path)


def examples() -> Dict[str, Path]:
    """The networks that come with NeuroLab."""
    return {p.stem: p for p in sorted(NETWORKS.glob("*.toml"))}


def catalogue(workspace: Optional[Path] = None) -> List[Kind]:
    """Everything there is to simulate. With a workspace, your own files are in it too."""
    out = [_cell_kind(m) for m in MODELS.values()]
    out += [_cell_kind(as_equations(name)) for name in shelf() if name not in MODELS]
    out += [
        Kind("network", "Cortical network", "2,500 neurons, four in five exciting, one in five inhibiting.",
             network.PARAMS, network.PRESETS, SOURCES["network"], "network"),
        Kind("brain", "Whole brain", "76 real regions, each with its own rhythm, joined by the known pathways.",
             brain.PARAMS, brain.PRESETS, SOURCES["brain"], "brain"),
    ]
    out += [_circuit_kind(path) for path in examples().values()]
    if workspace:
        for path in [*own_files(workspace), *own_files(workspace, "network")]:
            try:
                out.append(_kind_of_file(path, packs.name_of(path, workspace, "models")))
            except (ValueError, KeyError, OSError):
                continue  # lab sim says what is wrong with it
    return out


def _kind_of_file(path: Path, name: str = "") -> Kind:
    what = what_is(path)
    if what == "network":
        return _circuit_kind(path, name)
    if what == "brain":
        raise ValueError(f"{path.name} is a recipe for the brain. Use it with: lab brain {path}")
    return _cell_kind(find_model(str(path)), name, path)


def find_kind(name: str, workspace: Optional[Path] = None) -> Kind:
    """Look a model up by its name or its file. Raises KeyError with the choices."""
    key = key_of(name)
    if key in GROUPS:
        return next(k for k in catalogue() if k.id == key)
    if key in MODELS:
        return _cell_kind(MODELS[key])
    if key in shelf():
        return _cell_kind(as_equations(key))
    if key in examples():
        return _circuit_kind(examples()[key])
    path = locate(name, workspace)
    if path:
        return _kind_of_file(path, name)
    if Path(name).suffix:
        raise KeyError(f"There is no file called {name}")
    own = [p.stem for what in ("neuron", "network") for p in own_files(workspace, what)]
    known = [*MODELS, *[n for n in shelf() if n not in MODELS], *GROUPS, *examples(), *own]
    raise KeyError(f"No model called '{name}'.{closest(key, known)} Choose one of: {', '.join(known)}")


def shelves(kinds: Sequence[Kind]) -> List[Tuple[str, str, List[Kind]]]:
    """The models in the order a menu should show them."""
    own = [k for k in kinds if k.file and k.file.parent != NETWORKS]
    rest = [k for k in kinds if k not in own]
    parts = [("Neurons", "fast, built in", [k for k in rest if k.id in MODELS]),
             ("More neurons", "from equations that you can read and copy", [k for k in rest if k.sort == "cell" and k.id not in MODELS]),
             ("Networks and the brain", "", [k for k in rest if k.sort in ("network", "brain")]),
             ("Networks from a file", "to run, to read and to copy", [k for k in rest if k.sort == "circuit"]),
             ("Your own", "in models/", own)]
    return [p for p in parts if p[2]]


def source_of(kind: Kind) -> str:
    """The model as a file that can be copied and changed."""
    if kind.sort in ("network", "brain"):
        raise ValueError(f"The {kind.id} is built in and has no file. For a network that you can change, see: lab models starter --equations")
    path = kind.file or shelf()[kind.id]
    return path.read_text(encoding="utf-8-sig")


def new_file(what: str, name: str, source: str, workspace: Path) -> Path:
    """Write a new model file into ``models/``. An existing file is never replaced."""
    from ..engine.runs import slug

    if ".." in Path(name).parts or Path(name).is_absolute():
        raise ValueError(f"'{name}' points outside models/. Use a plain name, such as my-{what}")
    stem = Path(name).stem if Path(name).suffix == ".toml" else Path(name).name
    if slug(stem) == "run" or key_of(stem) in (*MODELS, *shelf(), *GROUPS, *examples()):
        raise ValueError(f"'{stem}' is the name of a model that comes with NeuroLab, so choose another one")
    if what == "brain" or not source:
        text = (Path(__file__).resolve().parent.parent / "templates" / f"{what}.toml").read_text(encoding="utf-8")
    else:
        kind = find_kind(source, workspace)
        if (kind.sort == "circuit") != (what == "network"):
            raise ValueError(f"'{source}' is not a {what}. " + ("Try: lab new network NAME --from gamma" if what == "network" else "Try: lab new cell NAME --from adex"))
        text = source_of(kind)
    title = stem.replace("-", " ").replace("_", " ")
    text = re.sub(r'^name = .*$', lambda _: f'name = "{title[:1].upper()}{title[1:]}"', text, count=1, flags=re.M)
    text = re.sub(rf"\bmy-{what}\b", lambda _: stem, text)
    path = Path(workspace) / "models" / Path(name).parent / f"{stem}.toml"
    if path.exists():
        raise ValueError(f"{path.name} is there already. Choose another name")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def locate(name: str, workspace: Optional[Path] = None) -> Optional[Path]:
    """The model file that ``name`` means: a path, or the name of a file in ``models/``."""
    path = Path(str(name)).expanduser()
    tries = [path]
    if workspace:
        tries += [Path(workspace) / path, *[Path(workspace) / "models" / n for n in ((path,) if path.suffix else (f"{path}.toml", f"{path}.neuro"))]]
        packed = packs.find(str(name), workspace, "models")
        tries += [packed] if packed else []
    return next((p for p in tries if p.suffix in (".toml", ".neuro") and p.is_file()), None)


@dataclass
class Request:
    """A simulation someone asked for."""

    model: str
    preset: str = ""
    params: Dict[str, float] = field(default_factory=dict)
    sweep: Optional[Tuple[str, List[float]]] = None
    duration: Optional[float] = None
    seed: int = 1
    dt: Optional[float] = None
    stimulus: Stimulus = field(default_factory=Stimulus)
    inject: Optional[Path] = None
    pokes: Sequence[brain.Poke] = ()
    silence: Sequence[str] = ()
    overexcite: Sequence[str] = ()
    split: bool = False
    wiring: Optional[Path] = None
    workspace: Optional[Path] = None

    @property
    def kind(self) -> Kind:
        return find_kind(self.model, self.workspace)


def run_request(ask: Request, progress: Optional[Callable[[float], None]] = None) -> Recording:
    """Simulate it. Problems are raised as ValueError or KeyError, with advice in them."""
    kind = ask.kind
    if ask.preset and ask.preset not in {p.name for p in kind.presets}:
        raise KeyError(f"{kind.name} has no preset '{ask.preset}'." + (
            f" It has: {', '.join(p.name for p in kind.presets)}" if kind.presets else " A network from a file has no presets."))
    duration = ask.duration or kind.time
    if kind.sort != "cell":
        if ask.sweep:
            raise ValueError("Sweeps work for single neurons. To try many values in a network, use lab map.")
        if ask.inject or ask.stimulus != Stimulus():
            raise ValueError("A stimulus drives a single neuron. " + (
                "In a network file, add a [stimuli.name] part." if kind.sort == "circuit" else f"For the {kind.id}, change its parameters with -p."))
    if kind.sort != "brain" and (ask.pokes or ask.silence or ask.overexcite or ask.split or ask.wiring):
        raise ValueError("--poke, --silence, --overexcite, --split and --wiring are for the brain: lab sim brain")

    if kind.sort == "circuit":
        rec = circuit.simulate_circuit(circuit.read_circuit(kind.file), params=ask.params, duration=ask.duration, seed=ask.seed, dt=ask.dt,
                                       progress=progress)
    elif kind.sort == "network":
        rec = network.simulate_network(duration, preset=ask.preset, params=ask.params, seed=ask.seed,
                                       dt=ask.dt or 0.1, progress=progress)
    elif kind.sort == "brain":
        rec = brain.simulate_brain(
            duration, preset=ask.preset or "rest", params=ask.params, seed=ask.seed, dt=ask.dt or 1.0, pokes=ask.pokes,
            lesions=ask.silence, overexcited=ask.overexcite, split=ask.split,
            connectome=brain.read_connectome(ask.wiring) if ask.wiring else None, progress=progress)
        if ask.wiring:
            rec.meta["wiring_file"] = Path(ask.wiring).name
    else:
        rec = _cell(find_model(str(kind.file or kind.id)), ask, duration, progress)
    rec.name = title_of(ask)
    rec.meta["command"] = command_line(ask)
    return rec


def _cell(cell: CellModel, ask: Request, duration: float, progress: Optional[Callable[[float], None]]) -> Recording:
    params: Dict[str, Any] = dict(ask.params)
    labels: List[str] = []
    if ask.sweep:
        name, values = ask.sweep
        spec = cell.param(name)
        if name in params:
            raise ValueError(f"'{name}' is set with -p and swept at the same time. Keep one of them.")
        params[name] = values
        labels = [f"{name} = {v:g}" for v in values]
    wave = None
    if ask.inject:
        wave = recorded_current(ask.inject, cell)
        duration = ask.duration or min(wave.data.shape[1] * wave.dt, 600_000.0)
    rec = simulate(cell, duration, preset=ask.preset, params=params, stimulus=ask.stimulus, seed=ask.seed, dt=ask.dt,
                   waveform=wave, labels=labels or None, progress=progress)
    if wave is not None:
        rec.traces.append(Trace("injected", wave.data, wave.dt, wave.unit, start=wave.start))
    if ask.sweep:
        rec.meta["sweep"] = {"name": name, "unit": spec.unit, "values": list(values)}
    return rec


def recorded_current(path: Path, cell: CellModel) -> Trace:
    """The current from a recording, in the unit the model expects."""
    rec = open_recording(path)
    trace = rec.trace("current")
    if trace is None:
        raise ValueError(f"{Path(path).name} has no current in it. Name the column something like 'I (pA)'.")
    if cell.current_unit not in ("pA", trace.unit):
        raise ValueError(f"{cell.name} takes current in {cell.current_unit}, but {Path(path).name} is in {trace.unit}. "
                         f"Use lif or adex.")
    return Trace("injected", trace.data[:1], trace.dt, trace.unit)


def title_of(ask: Request) -> str:
    text = SHORT.get(ask.kind.id) or ask.kind.name
    if ask.preset:
        text += f", {ask.preset}"
    if ask.sweep:
        name, values = ask.sweep
        text += f", {name} from {min(values):g} to {max(values):g}"
    if ask.inject:
        text += f", driven by {Path(ask.inject).name}"
    changed = [f"{k} = {v:g}" for k, v in list(ask.params.items())[:3]]
    changed += [f"without {r}" for r in ask.silence] + [f"overexcited {r}" for r in ask.overexcite]
    changed += ["halves cut apart"] * ask.split + ["own wiring"] * bool(ask.wiring) + ["stimulated"] * bool(ask.pokes)
    return ", ".join([text, *changed])


def command_line(ask: Request) -> str:
    """The command that makes this run again, ready to paste."""
    s, plain = ask.stimulus, Stimulus()
    parts = ["lab", "sim", ask.kind.id] + ([ask.preset] if ask.preset else [])
    for k, v in ask.params.items():
        parts += ["-p", f"{k}={v:.12g}"]
    if ask.sweep:
        parts += ["--sweep", f"{ask.sweep[0]}=" + _short_range(ask.sweep[1])]
    if ask.duration:
        parts += ["--time", f"{ask.duration:.12g}"]
    if ask.dt:
        parts += ["--dt", f"{ask.dt:.12g}"]
    if ask.seed != 1:
        parts += ["--seed", str(ask.seed)]
    if s.shape != plain.shape:
        parts += ["--stimulus", s.shape]
    for flag, name in (("--start", "start"), ("--stop", "stop"), ("--frequency", "frequency"), ("--width", "width"),
                       ("--noise", "noise")):
        value = getattr(s, name)
        if value is not None and value != getattr(plain, name):
            parts += [flag, f"{value:.12g}"]
    if ask.inject:
        parts += ["--inject", str(ask.inject)]
    for p in ask.pokes:
        parts += ["--poke", f"{p.region}@{p.start:g}-{p.stop:g}" + (f":{p.strength:g}" if p.strength != 250 else "")]
    for flag, names in (("--silence", ask.silence), ("--overexcite", ask.overexcite)):
        for name in names:
            parts += [flag, name]
    if ask.split:
        parts.append("--split")
    if ask.wiring:
        parts += ["--wiring", str(ask.wiring)]
    return " ".join(shlex.quote(p) for p in parts)


def _short_range(values: Sequence[float]) -> str:
    if len(values) > 2 and np.allclose(np.linspace(values[0], values[-1], len(values)), values, rtol=1e-9):
        return f"{values[0]:.12g}:{values[-1]:.12g}:{len(values)}"
    return ",".join(f"{v:.12g}" for v in values)


# -- reading what people type ------------------------------------------------------


def read_number(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"'{text}' is not a number") from None
    if not np.isfinite(value):
        raise ValueError(f"'{text}' is not a usable number")
    return value


def read_setting(text: str) -> Tuple[str, float]:
    """``I=300``"""
    name, equals, value = text.partition("=")
    if not equals or not name.strip():
        raise ValueError(f"'{text}' should look like name=value, for example I=300")
    return name.strip(), read_number(value.strip())


def read_sweep(text: str) -> Tuple[str, List[float]]:
    """``I=0:500:11`` (from, to, how many) or ``I=100,200,400``"""
    name, equals, spec = text.partition("=")
    if not equals or not name.strip():
        raise ValueError(f"'{text}' should look like I=0:500:11 or I=100,200,400")
    if ":" in spec:
        parts = [read_number(p) for p in spec.split(":")]
        if len(parts) not in (2, 3):
            raise ValueError(f"'{spec}' should be from:to or from:to:how-many")
        count = int(parts[2]) if len(parts) == 3 else 11
        values = np.linspace(parts[0], parts[1], max(count, 1)).tolist()
    else:
        values = [read_number(p) for p in spec.split(",") if p.strip()]
    if not 2 <= len(values) <= 2000:
        raise ValueError("a sweep needs between 2 and 2,000 values")
    return name.strip(), [float(f"{v:.12g}") for v in values]


def read_time(text: str) -> float:
    """Milliseconds from ``500``, ``500ms`` or ``2s``."""
    clean = text.strip().lower().replace(" ", "")
    for ending, scale in (("ms", 1.0), ("min", 60_000.0), ("s", 1000.0), ("", 1.0)):
        if clean.endswith(ending) and (ending or clean):
            value = read_number(clean[: len(clean) - len(ending)] if ending else clean) * scale
            if value <= 0:
                raise ValueError("the time must be more than zero")
            return value
    raise ValueError(f"'{text}' is not a time. Use 500, 500ms or 2s")


def read_poke(text: str) -> brain.Poke:
    """``left precentral@1000-1200`` or ``left precentral@1000`` (100 ms long), with ``:strength`` if you like."""
    region, at, rest = text.partition("@")
    if not at:
        raise ValueError(f"'{text}' should look like 'left precentral@1000-1200'")
    when, _, strength = rest.partition(":")
    begin, dash, end = when.partition("-")
    start = read_number(begin)
    place = brain.find_region(region)  # raises a helpful error for a typo
    return brain.Poke(place.id, start, read_number(end) if dash else start + 100.0,
                      read_number(strength) if strength else 250.0)


# -- what to do next ----------------------------------------------------------------


def what_next(rec: Recording, name: str) -> List[str]:
    """Commands that fit what is in a recording, the most useful first. NAME is what the person would type."""
    from ..engine.analysis.analyze import has_steps

    kinds = [e[2] for e in rec.meta.get("events") or []]
    marks = ["analyze trigger"] * (len(kinds) > 4) + ["decode"] * (len({k for k in kinds if kinds.count(k) > 4}) > 1)
    if rec.spike_times.size:
        inside = any(t.unit == "mV" and t.data.shape[0] == rec.units for t in rec.traces)  # one neuron, or several sweeps of it
        looks = ["fit"] + ["analyze cell"] * has_steps(rec) if inside else ["analyze trains"] + ["analyze pairs"] * (rec.units > 1) + marks
    elif not rec.traces:
        return []
    elif rec.traces[0].dt < 0.2:  # sampled fast enough to see single spikes
        looks = ["sort"]
    else:
        looks = ["analyze rhythm", *marks]
    return [f"lab {look} {name}" for look in looks]


# -- trust -------------------------------------------------------------------------


def checks_for(rec: Recording, progress: Optional[Callable[..., None]] = None) -> List[Check]:
    """The checks that make sense for this result."""
    if rec.meta.get("kind") == "fit":
        return check_fit(rec, progress)
    if rec.meta.get("kind") == "analysis" and not rec.units:
        raise ValueError("This is an analysis, not a simulation. Check the run or the recording that it was made from.")
    if rec.meta.get("kind") in ("cell", "network", "brain", "circuit", "connectome"):
        try:
            return check_run(rec, rerun)
        except ValueError as error:
            return [Check("Repeat", False, str(error), level="warn")]
    return check_data(rec)


# -- fits --------------------------------------------------------------------------


def fit_as_run(fitted: Any, source: str) -> Tuple[Recording, Dict[str, Any]]:
    """Put the recorded and the fitted neuron side by side, ready to be saved."""
    cell = get_model(fitted.model)
    target, result = fitted.target, fitted.result
    traces: List[Trace] = []
    volts, model_volts = target.trace("voltage"), result.trace("voltage")
    if volts is not None and model_volts is not None:
        grid = model_volts.times
        real = np.interp(grid, volts.times, volts.data[0])
        traces.append(Trace("voltage", np.vstack([real, model_volts.data[0]]), model_volts.dt, "mV", ["recorded", "model"]))
        amps = target.trace("current")
        if amps is not None:
            traces.append(Trace("current", np.interp(grid, amps.times, amps.data[0]), model_volts.dt, amps.unit))
    times = np.concatenate([target.spike_times, result.spike_times])
    ids = np.concatenate([np.zeros(target.spike_times.size, int), np.ones(result.spike_times.size, int)])
    name = f"{SHORT.get(cell.id, cell.name)} fitted to {source}"
    rec = Recording(name, target.duration, times, ids, 2, traces, unit_labels=["recorded", "model"], meta={
        "kind": "fit", "model": cell.id, "params": fitted.params, "source": source, "reference": cell.reference,
        "command": f"lab fit {shlex.quote(source)} --model {cell.id}", "split": fitted.split,
    })
    names = {"exam": ("Spike timing, unseen part", ""), "train": ("Spike timing, fitted part", ""),
             "voltage_error_mv": ("Voltage error", "mV"), "interval_error": ("Interval error", ""),
             "spikes_data": ("Spikes recorded", ""), "spikes_model": ("Spikes in the model", "")}
    key = [[label, int(fitted.scores[k]) if k.startswith("spikes") else fitted.scores[k], unit]
           for k, (label, unit) in names.items() if k in fitted.scores]
    extra = {
        "fit": {"key": key, "verdict": fitted.verdict,
                "params": [[p.name, fitted.params[p.name], p.unit, p.help] for p in cell.params
                           if p.name in fitted.params and not (p.name == "I" and fitted.mode != "spikes only")]},
        "overlay": True, "split": fitted.split, "notes": fitted.notes, "headline": fitted.verdict,
        "summary": [f"{cell.name} was fitted to {source}, using {fitted.mode}.", *fitted.notes,
                    "The score judges spike times, not each value. To see which values the recording pins down, use lab check."],
    }
    return rec, extra


def use_fit_command(fitted: Any) -> str:
    """The command that simulates the fitted neuron."""
    shown = [f"-p {k}={v:.5g}" for k, v in fitted.params.items() if k != "I" or fitted.mode == "spikes only"]
    return f"lab sim {fitted.model} " + " ".join(shown)
