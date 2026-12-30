"""Networks described in a file: groups of neurons, the synapses between them, and what drives them.

The file is TOML, and reads like the methods section of a paper::

    [groups.E]
    neuron = "adex"
    count = 800

    [synapses.EE]
    from = "E"
    to = "E"
    receptor = "ampa"
    chance = 0.1
    weight = 1.5

Any neuron works in a group: a built-in one, one from the library, or your own
file of equations. Synapses can pass conductances, currents or plain kicks,
tire and recover, saturate, and learn from the timing of spikes.
"""

from __future__ import annotations

import copy
import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..neurons.cells import CellModel
from ..language.custom import CustomModel, a_number, check_keys, from_text, read_toml
from ..language.formula import closest
from ..language.library import find_model
from ..recording import Recording, Trace
from ..neurons.simulate import SHAPES, Stimulus, broadcast

TOP = ("name", "about", "reference", "time", "dt", "groups", "inputs", "background", "synapses", "stimuli", "record", "neurons")
GROUP = ("neuron", "preset", "count", "params", "spread", "each", "measured", "noise", "scatter")
INPUT = ("count", "rate", "start", "stop", "wave", "profile", "every", "file", "times")
BACKGROUND = ("to", "rate", "weight", "receptor", "kind", "decay", "rise", "reversal", "magnesium", "start", "stop", "profile", "every")
SYNAPSE = ("from", "to", "receptor", "kind", "chance", "each", "pattern", "near", "weight", "spread", "delay", "delay_spread",
           "decay", "rise", "reversal", "magnesium", "saturates", "fatigue", "learn")
STIMULUS = ("to", "current", "start", "stop", "shape", "frequency", "width", "part")
RECORD = ("voltage", "field", "weights")
KINDS = ("conductance", "current", "kick")
PATTERNS = ("random", "all", "one-to-one")
#: Usual numbers for the receptors of cortex. Everything can be changed in the file.
RECEPTORS: Dict[str, Dict[str, Any]] = {
    "ampa": {"kind": "conductance", "decay": 2.0, "rise": 0.0, "reversal": 0.0},
    "nmda": {"kind": "conductance", "decay": 100.0, "rise": 2.0, "reversal": 0.0, "magnesium": 1.0},
    "gaba": {"kind": "conductance", "decay": 8.0, "rise": 0.0, "reversal": -70.0},
    "gaba-b": {"kind": "conductance", "decay": 150.0, "rise": 60.0, "reversal": -90.0},
}
FATIGUE = ("use", "recover", "facilitate")
LEARN = {
    "stdp": {"up": 0.005, "down": 0.00525, "tau_up": 20.0, "tau_down": 20.0, "max": None, "soft": False},
    "balance": {"target": 5.0, "speed": 0.01, "tau": 20.0, "max": None},
}
MOST_SYNAPSES = 30_000_000


# -- reading the file ----------------------------------------------------------------


def read_circuit(path: Path) -> Dict[str, Any]:
    """Read a network file. The neurons it uses are copied in, so the result stands alone."""
    path = Path(path)
    if path.suffix.lower() == ".neuro":
        from ..language.neuro import compile_file

        return compile_file(path).spec
    return complete(read_toml(path.read_text(encoding="utf-8-sig"), path.name), path.name, path.parent)


def complete(data: Mapping[str, Any], name: str, folder: Optional[Path] = None) -> Dict[str, Any]:
    """Check a description and fill in everything it leaves out."""
    check_keys(data, TOP, name)
    spec: Dict[str, Any] = {
        "name": str(data.get("name") or Path(name).stem), "about": str(data.get("about") or ""),
        "reference": str(data.get("reference") or ""), "time": a_number(data.get("time", 1000), f"{name}: time"),
        "neurons": dict(data.get("neurons") or {}),
        "groups": {}, "inputs": {}, "background": {}, "synapses": {}, "stimuli": {},
    }
    if data.get("dt") is not None:
        spec["dt"] = a_number(data["dt"], f"{name}: dt")
    if not data.get("groups"):
        raise ValueError(f"{name}: there are no neurons. Add a group, such as [groups.E]")
    seen: Dict[str, str] = {}
    for part in ("groups", "inputs", "background", "synapses", "stimuli"):
        rows = data.get(part, {})
        if not isinstance(rows, Mapping) or not all(isinstance(r, Mapping) for r in rows.values()):
            raise ValueError(f"{name}: give every entry a name, such as [{part}.first]")
        for key in rows:
            if key in seen:
                raise ValueError(f"{name}: the name '{key}' is used in {seen[key]} and in {part}. Names have to differ")
            if "." in key or ">" in key:
                raise ValueError(f"{name}: '{key}' cannot be a name, because of its '.' or '>'")
            seen[key] = part
    for key, row in data["groups"].items():
        spec["groups"][key] = _group(key, row, spec, name, folder)
    for key, row in (data.get("inputs") or {}).items():
        spec["inputs"][key] = _input(key, row, name, folder)
    listeners = list(spec["groups"])
    for key, row in (data.get("background") or {}).items():
        where = f"{name}, background {key}"
        check_keys(row, BACKGROUND, where)
        out = _receptor(row, where)
        out.update(to=_names(row.get("to"), listeners, f"{where}: to"), rate=_positive(row.get("rate"), f"{where}: rate", zero=True),
                   weight=a_number(row.get("weight"), f"{where}: weight"), **_window(row, where), **_profile(row, where))
        spec["background"][key] = out
    for key, row in (data.get("synapses") or {}).items():
        spec["synapses"][key] = _synapse(key, row, spec, name)
    for key, row in (data.get("stimuli") or {}).items():
        where = f"{name}, stimulus {key}"
        check_keys(row, STIMULUS, where)
        shape = str(row.get("shape", "step"))
        if shape not in SHAPES:
            raise ValueError(f"{where}: the shape should be one of {', '.join(SHAPES)}")
        part = row.get("part", [0.0, 1.0])
        if not isinstance(part, list) or len(part) != 2 or not 0 <= a_number(part[0], where) < a_number(part[1], where) <= 1:
            raise ValueError(f"{where}: part says which share of the group, such as [0, 0.25]")
        spec["stimuli"][key] = {
            "to": _names(row.get("to"), listeners, f"{where}: to"), "current": a_number(row.get("current"), f"{where}: current"),
            "shape": shape, "frequency": _positive(row.get("frequency", 8), f"{where}: frequency"),
            "width": _positive(row.get("width", 5), f"{where}: width"), "part": [float(part[0]), float(part[1])], **_window(row, where)}
    record = dict(data.get("record") or {})
    check_keys(record, RECORD, f"{name}, record")
    spec["record"] = {"voltage": record.get("voltage", 2), "field": bool(record.get("field", True)),
                      "weights": bool(record.get("weights", True))}
    if not isinstance(spec["record"]["voltage"], int) or not 0 <= spec["record"]["voltage"] <= 100:
        raise ValueError(f"{name}, record: voltage is how many neurons of each group to watch, from 0 to 100")
    return spec


def _positive(value: Any, where: str, zero: bool = False) -> float:
    number = a_number(value, where)
    if number < 0 or (number == 0 and not zero):
        raise ValueError(f"{where} should be {'zero or more' if zero else 'more than zero'}")
    return number


def _whole_number(value: Any, where: str) -> int:
    number = a_number(value, where)
    if number < 1 or number != int(number):
        raise ValueError(f"{where} should be a whole number, at least 1")
    return int(number)


def _window(row: Mapping[str, Any], where: str) -> Dict[str, Any]:
    stop = row.get("stop")
    return {"start": _positive(row.get("start", 0), f"{where}: start", zero=True),
            "stop": None if stop is None else _positive(stop, f"{where}: stop")}


def _names(value: Any, known: Sequence[str], where: str) -> List[str]:
    if value == "all":
        return list(known)
    names = [value] if isinstance(value, str) else value
    if not isinstance(names, list) or not names:
        raise ValueError(f"{where} should name a group, or a list of them: {', '.join(known)}")
    for n in names:
        if n not in known:
            raise ValueError(f"{where}: there is no group '{n}'.{closest(str(n), known)} There is: {', '.join(known)}")
    return [str(n) for n in names]


def _group(key: str, row: Mapping[str, Any], spec: Dict[str, Any], name: str, folder: Optional[Path]) -> Dict[str, Any]:
    where = f"{name}, group {key}"
    check_keys(row, GROUP, where)
    model = str(row.get("neuron") or "")
    if not model:
        raise ValueError(f"{where}: say which neuron it is made of, such as neuron = \"adex\"")
    if model not in spec["neurons"]:
        try:
            cell = find_model(str(folder / model) if folder and model.endswith(".toml") and (folder / model).is_file() else model,
                              folder.parent if folder and folder.name == "models" else folder)
        except KeyError as error:
            raise ValueError(f"{where}: {error.args[0]}") from None
        if isinstance(cell, CustomModel):
            spec["neurons"][model] = cell.definition.text
    cell = _cell_of(model, spec)
    preset = str(row.get("preset") or "")
    params, spread = dict(row.get("params") or {}), dict(row.get("spread") or {})
    try:
        base = cell.resolve(preset, params)
        for p in spread:
            cell.param(p)
    except KeyError as error:
        raise ValueError(f"{where}: {error.args[0]}") from None
    # In a network the input comes from other neurons, so the current starts at zero.
    values = {k: a_number(v, f"{where}: {k}") for k, v in base.items()}
    values["I"] = a_number(params.get("I", 0), f"{where}: I")
    each = {}
    count = row.get("count")
    if row.get("measured"):
        if row.get("each"):
            raise ValueError(f"{where}: use either measured or each")
        row = {**row, "each": _measured(row["measured"], model, int(count or 100), where)}
    for k, column in dict(row.get("each") or {}).items():  # one measured value for every neuron
        if k not in values or not isinstance(column, list) or not column:
            raise ValueError(f"{where}, each: '{k}' should be a parameter with a list of values, one for every neuron")
        each[k] = [a_number(v, f"{where}, each: {k}") for v in column]
        count = count or len(column)
        if len(column) != count:
            raise ValueError(f"{where}, each: {k} has {len(column)} values for {count} neurons")
    return {"neuron": model, "preset": preset, "count": _whole_number(count or 100, f"{where}: count"), "params": values, "each": each,
            "spread": {k: _positive(v, f"{where}: the spread of {k}", zero=True) for k, v in spread.items()},
            "noise": _positive(row.get("noise", 0), f"{where}: noise", zero=True),
            "scatter": _positive(row.get("scatter", 5), f"{where}: scatter", zero=True)}


def _measured(choice: Any, model: str, count: int, where: str) -> Dict[str, List[float]]:
    """Give every neuron the values of a real one, drawn from the open recordings of human cortex."""
    from ..neurons.human import as_adex, draw

    choice = {"cells": choice} if isinstance(choice, str) else dict(choice)
    check_keys(choice, ("cells", "lobe"), f"{where}, measured")
    sort = str(choice.get("cells", "")).lower()
    if sort not in ("exciting", "inhibiting"):
        raise ValueError(f'{where}: measured should be "exciting" or "inhibiting", such as measured = {{ cells = "exciting", lobe = "Temporal" }}')
    if find_model(model).id != "adex":
        raise ValueError(f'{where}: measured values fit the adex neuron, so use neuron = "adex"')
    try:
        cells = draw(count, sort == "exciting", str(choice.get("lobe") or ""))
    except LookupError as error:
        raise ValueError(f"{where}: {error}") from None
    return as_adex(cells)


def _profile(row: Mapping[str, Any], where: str) -> Dict[str, Any]:
    """A rate that changes over time: a list of factors, one for every ``every`` ms."""
    if row.get("profile") is None:
        return {}
    values = row["profile"]
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError(f"{where}: profile should be a list of factors for the rate, such as [1, 2, 0.5]")
    return {"profile": [_positive(v, f"{where}: profile", zero=True) for v in values], "every": _positive(row.get("every", 10), f"{where}: every")}


def _along(row: Mapping[str, Any], clock: np.ndarray) -> np.ndarray:
    """The factor at each moment. After the last value it stays where it was."""
    if not row.get("profile"):
        return np.ones(clock.size)
    return np.interp(clock, np.arange(len(row["profile"])) * row["every"], row["profile"])


def _cell_of(model: str, spec: Mapping[str, Any]) -> CellModel:
    if model in spec["neurons"]:
        return from_text(spec["neurons"][model], Path(model).stem)
    return find_model(model)


def _input(key: str, row: Mapping[str, Any], name: str, folder: Optional[Path]) -> Dict[str, Any]:
    where = f"{name}, input {key}"
    check_keys(row, INPUT, where)
    out: Dict[str, Any] = {**_window(row, where)}
    if row.get("file") or row.get("times"):
        if row.get("file"):
            from ..files.importer import open_recording

            path = Path(str(row["file"])).expanduser()
            options = [path, (folder or Path(".")) / path, (folder or Path(".")).parent / path]
            file = next((p for p in options if p.is_file()), None)
            if file is None:
                raise ValueError(f"{where}: there is no file at {row['file']}")
            rec = open_recording(file)
            if not rec.spike_times.size:
                raise ValueError(f"{where}: {path.name} has no spikes in it")
            times = [t.tolist() for t in rec.trains()]
        else:
            times = row["times"]
            if not isinstance(times, list) or not times:
                raise ValueError(f"{where}: times should be a list of spike times in ms, or a list of such lists")
            times = times if isinstance(times[0], list) else [times]
            times = [[_positive(t, f"{where}: times", zero=True) for t in one] for one in times]
        out.update(times=[[round(t, 4) for t in one] for one in times], count=len(times))
        return out
    out.update(count=_whole_number(row.get("count", 100), f"{where}: count"),
               rate=_positive(row.get("rate"), f"{where}: rate (in Hz)", zero=True))
    out.update(_profile(row, where))
    if row.get("wave"):
        check_keys(row["wave"], ("frequency", "depth"), f"{where}, wave")
        depth = _positive(row["wave"].get("depth", 1), f"{where}, wave: depth", zero=True)
        if depth > 1:
            raise ValueError(f"{where}, wave: depth goes from 0 (steady) to 1 (silent in between)")
        out["wave"] = {"frequency": _positive(row["wave"].get("frequency"), f"{where}, wave: frequency"), "depth": depth}
    return out


def _receptor(row: Mapping[str, Any], where: str) -> Dict[str, Any]:
    name = row.get("receptor")
    if name is not None and name not in RECEPTORS:
        raise ValueError(f"{where}: the receptor should be one of {', '.join(RECEPTORS)}")
    base = dict(RECEPTORS[name]) if name else {"kind": row.get("kind") or "conductance", "decay": 5.0, "rise": 0.0, "reversal": 0.0}
    base.setdefault("magnesium", 0.0)
    for key in ("kind", "decay", "rise", "reversal", "magnesium"):
        if row.get(key) is not None:
            base[key] = row[key]
    if base["kind"] not in KINDS:
        raise ValueError(f"{where}: the kind should be one of {', '.join(KINDS)}")
    base["decay"] = _positive(base["decay"], f"{where}: decay")
    base["rise"] = _positive(base["rise"], f"{where}: rise", zero=True)
    base["reversal"] = a_number(base["reversal"], f"{where}: reversal")
    base["magnesium"] = _positive(base["magnesium"], f"{where}: magnesium", zero=True)
    if base["rise"] >= base["decay"]:
        raise ValueError(f"{where}: the rise has to be faster than the decay")
    return base


def _synapse(key: str, row: Mapping[str, Any], spec: Mapping[str, Any], name: str) -> Dict[str, Any]:
    where = f"{name}, synapses {key}"
    check_keys(row, SYNAPSE, where)
    groups = list(spec["groups"])
    out = _receptor(row, where)
    out["from"] = _names(row.get("from"), [*groups, *spec["inputs"]], f"{where}: from")
    out["to"] = _names(row.get("to"), groups, f"{where}: to")
    pattern = str(row.get("pattern", "random" if "chance" in row or "each" in row else "all"))
    if pattern not in PATTERNS:
        raise ValueError(f"{where}: the pattern should be one of {', '.join(PATTERNS)}")
    out["pattern"] = pattern
    if pattern == "random":
        if ("chance" in row) == ("each" in row):
            raise ValueError(f"{where}: give either chance (0 to 1) or each (how many inputs every neuron gets)")
        if "chance" in row:
            out["chance"] = _positive(row["chance"], f"{where}: chance")
            if out["chance"] > 1:
                raise ValueError(f"{where}: chance goes from 0 to 1")
        else:
            out["each"] = _whole_number(row["each"], f"{where}: each")
    if row.get("near") is not None:
        out["near"] = _positive(row["near"], f"{where}: near")
        if pattern == "one-to-one" or "each" in out:
            raise ValueError(f"{where}: near works with chance, or with pattern = \"all\"")
    out["weight"] = a_number(row.get("weight"), f"{where}: weight")
    out["spread"] = _positive(row.get("spread", 0), f"{where}: spread", zero=True)
    out["delay"] = _positive(row.get("delay", 1), f"{where}: delay", zero=True)
    out["delay_spread"] = _positive(row.get("delay_spread", 0), f"{where}: delay_spread", zero=True)
    out["saturates"] = _positive(row.get("saturates", 0), f"{where}: saturates", zero=True)
    if out["saturates"] > 1:
        raise ValueError(f"{where}: saturates goes from 0 to 1")
    if row.get("fatigue"):
        check_keys(row["fatigue"], FATIGUE, f"{where}, fatigue")
        use = _positive(row["fatigue"].get("use", 0.5), f"{where}, fatigue: use")
        if use > 1:
            raise ValueError(f"{where}, fatigue: use goes from 0 to 1")
        out["fatigue"] = {"use": use, "recover": _positive(row["fatigue"].get("recover", 800), f"{where}, fatigue: recover", zero=True),
                          "facilitate": _positive(row["fatigue"].get("facilitate", 0), f"{where}, fatigue: facilitate", zero=True)}
    if row.get("learn"):
        given = dict(row["learn"])
        rule = str(given.pop("rule", "stdp"))
        if rule not in LEARN:
            raise ValueError(f"{where}, learn: the rule should be one of {', '.join(LEARN)}")
        check_keys(given, tuple(LEARN[rule]), f"{where}, learn")
        learn = {**LEARN[rule], **given}
        learn["max"] = _positive(learn["max"] if learn["max"] is not None else 2 * abs(out["weight"]) or 1.0, f"{where}, learn: max")
        for k, v in learn.items():
            if k != "soft":
                learn[k] = _positive(v, f"{where}, learn: {k}", zero=True)
        out["learn"] = {"rule": rule, **learn}
        if out["delay_spread"]:
            raise ValueError(f"{where}: synapses that learn need one delay, so leave delay_spread out")
        if out["weight"] < 0:
            raise ValueError(f"{where}: synapses that learn need a positive weight. Use a reversal voltage to make them inhibit")
    return out


# -- changing one number from outside ---------------------------------------------------


def numbers_of(spec: Mapping[str, Any]) -> Dict[str, float]:
    """Every number that can be changed with ``-p``, by its short name: ``E.count``, ``EE.weight``."""
    out: Dict[str, float] = {}
    for key, g in spec["groups"].items():
        out[f"{key}.count"] = g["count"]
        out.update({f"{key}.{k}": v for k, v in g["params"].items()})
        out.update({f"{key}.{k}.spread": v for k, v in g["spread"].items()})
        out[f"{key}.noise"] = g["noise"]
    for part in ("inputs", "background", "synapses", "stimuli"):
        for key, row in spec[part].items():
            for k, v in row.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out[f"{key}.{k}"] = v
                elif isinstance(v, Mapping):
                    out.update({f"{key}.{k}.{q}": w for q, w in v.items() if isinstance(w, (int, float)) and not isinstance(w, bool)})
    return out


def change(spec: Mapping[str, Any], changes: Mapping[str, float]) -> Dict[str, Any]:
    """A copy with some numbers replaced."""
    out = copy.deepcopy(dict(spec))
    known = numbers_of(spec)
    for path, value in changes.items():
        if path not in known:
            first = path.split(".")[0]
            near = [k for k in known if k.split(".")[0] == first]
            raise KeyError(f"This network has no '{path}'.{closest(path, known)} "
                           + (f"{first} has: {', '.join(k.split('.', 1)[1] for k in near)}" if near else
                              f"Its parts are: {', '.join(dict.fromkeys(k.split('.')[0] for k in known))}"))
        head, *rest = path.split(".")
        value = float(value)
        if head in out["groups"]:
            row = out["groups"][head]
            if rest == ["count"]:
                if row.get("each"):
                    raise ValueError(f"{head} has one measured value for each neuron, so its count cannot change")
                row["count"] = _whole_number(value, path)
            elif rest == ["noise"]:
                row["noise"] = _positive(value, path, zero=True)
            elif rest[-1] == "spread":
                row["spread"][rest[0]] = _positive(value, path, zero=True)
            else:
                row["params"][rest[0]] = value
            continue
        row = next(out[part][head] for part in ("inputs", "background", "synapses", "stimuli") if head in out[part])
        for k in rest[:-1]:
            row = row[k]
        last = rest[-1]
        if last not in ("weight", "current", "reversal"):
            _positive(value, path, zero=True)
        row[last] = _whole_number(value, path) if last in ("count", "each") else value
    return out


# -- running it ---------------------------------------------------------------------------


@dataclass
class _Channel:
    """All synapses of one kind on one group share their conductance: what arrives simply adds up."""

    kind: str
    decay: float
    rise: float
    reversal: float
    magnesium: float
    size: int
    depth: int = 2
    ring: Any = None
    slow: Any = None
    fast: Any = None
    peak: float = 1.0
    used: Any = None

    def prepare(self, dt: float) -> None:
        self.ring = np.zeros((self.depth, self.size))
        self.used = np.zeros(self.depth, dtype=bool)
        self.slow = np.zeros(self.size)
        self.fade = math.exp(-dt / self.decay)
        # The average over the coming step, rather than the value at its start.
        self.mean = (1.0 - self.fade) * self.decay / dt
        if self.rise > 0:
            self.fast = np.zeros(self.size)
            self.fade2 = math.exp(-dt / self.rise)
            self.mean2 = (1.0 - self.fade2) * self.rise / dt
            top = math.log(self.decay / self.rise) * self.decay * self.rise / (self.decay - self.rise)
            self.peak = 1.0 / (math.exp(-top / self.decay) - math.exp(-top / self.rise))
        self.quiet = True

    def arrive(self, slot: int) -> Optional[np.ndarray]:
        """Take in what arrives now. Kicks are handed back, because they act on the voltage."""
        if not self.used[slot]:
            return None
        row = self.ring[slot]
        self.used[slot] = False
        if self.kind == "kick":
            out = row.copy()
            row[:] = 0.0
            return out
        self.slow += row
        if self.fast is not None:
            self.fast += row
        row[:] = 0.0
        self.quiet = False
        return None

    def level(self) -> np.ndarray:
        """Mean conductance (or current) during the coming step. Then it fades."""
        if self.fast is None:
            out = self.slow * self.mean
        else:
            out = (self.slow * self.mean - self.fast * self.mean2) * self.peak
            self.fast *= self.fade2
        self.slow *= self.fade
        return out


@dataclass
class _Path:
    """The synapses from one group to another."""

    name: str
    row: Mapping[str, Any]
    source: str
    target: str
    senders: int
    listeners: int
    channel: _Channel
    steps: int
    uniform: bool = False
    target_of: Any = None      # listener of every synapse, sorted by sender
    first: Any = None          # where each sender's synapses begin
    weight: Any = None
    late: Any = None           # extra delay of each synapse, in steps
    count: int = 0
    marks: Dict[str, Any] = field(default_factory=dict)


def _wire(rng: np.random.Generator, row: Mapping[str, Any], senders: int, listeners: int, same: bool, where: str) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    """Pairs of (sender, listener), sorted by sender, with a factor for the weight when distance matters."""
    if row["pattern"] == "one-to-one":
        if senders != listeners:
            raise ValueError(f"{where}: one-to-one needs two groups of the same size, not {senders} and {listeners}")
        both = np.arange(senders)
        return both, both.copy(), None
    if "each" in row:
        each = int(row["each"])
        if each > senders - same:
            raise ValueError(f"{where}: every neuron wants {each} inputs, but there are only {senders - same} neurons to send them")
        if listeners * each > MOST_SYNAPSES:
            raise ValueError(f"{where}: that is over {MOST_SYNAPSES // 1_000_000} million synapses")
        rows = []
        for j in range(listeners):  # different senders for every listener, and never the neuron itself
            pick = rng.choice(senders - same, size=each, replace=False)
            rows.append(pick + (pick >= j) if same else pick)
        source, target = np.concatenate(rows), np.repeat(np.arange(listeners), each)
        order = np.argsort(source, kind="stable")
        return source[order], target[order], None
    chance = row.get("chance", 1.0)
    if chance * senders * listeners > MOST_SYNAPSES:
        raise ValueError(f"{where}: that is over {MOST_SYNAPSES // 1_000_000} million synapses. Use fewer neurons or a lower chance")
    near = row.get("near")
    sources, targets, factors = [], [], []
    block = max(1, 2_000_000 // listeners)
    place = (np.arange(listeners) + 0.5) / listeners
    for begin in range(0, senders, block):
        who = np.arange(begin, min(senders, begin + block))
        shape = np.ones((who.size, listeners))
        if near:
            away = np.abs((who[:, None] + 0.5) / senders - place[None])
            away = np.minimum(away, 1.0 - away)  # the group is a ring, so there is no edge
            shape = np.exp(-0.5 * (away / near) ** 2)
        if row["pattern"] == "random":
            hit = rng.random(shape.shape) < chance * shape
        else:
            hit = shape > 1e-3
        if same:
            hit[np.arange(who.size), who] = False
        i, j = np.nonzero(hit)
        sources.append(i + begin)
        targets.append(j)
        if near and row["pattern"] == "all":
            factors.append(shape[i, j])
    return np.concatenate(sources), np.concatenate(targets), np.concatenate(factors) if factors else None


def _spread_params(cell: CellModel, group: Mapping[str, Any], rng: np.random.Generator) -> Dict[str, np.ndarray]:
    n = group["count"]
    values: Dict[str, Any] = dict(group["params"])
    for key, width in group["spread"].items():
        spec = cell.param(key)
        base = float(values[key])
        drawn = base + width * rng.standard_normal(n)
        low, high = min(spec.low, base), max(spec.high, base)
        values[key] = drawn if key == "I" else np.clip(drawn, low, high)
    for key, each in (group.get("each") or {}).items():  # one measured value per neuron
        values[key] = np.asarray(each, dtype=float)
    values = {k: np.broadcast_to(np.asarray(v, dtype=float), (n,)).copy() for k, v in values.items()}
    out, _ = broadcast(values)
    return out


def simulate_circuit(spec: Mapping[str, Any], *, params: Optional[Mapping[str, float]] = None, duration: Optional[float] = None,
                     seed: int = 1, dt: Optional[float] = None, progress: Optional[Callable[[float], None]] = None, stimulator: Any = None,
                     feeds: Optional[Mapping[str, Sequence[Callable[[np.ndarray], np.ndarray]]]] = None) -> Recording:
    """Run a network that :func:`read_circuit` or :func:`complete` described.

    A ``stimulator`` listens while the network runs. It has the names of the groups it reads and
    drives (``reads``, ``into``), ``begin(dt, steps)``, and ``step(k, heard)``, which gets the mean
    synaptic current that the first ones receive and answers with the current to inject next.

    ``feeds`` are currents that come from outside, for each group: functions that get the times of
    all steps and give one current for each, or one row for every neuron.
    """
    spec = change(spec, params or {})
    duration = float(duration or spec["time"])
    if not (np.isfinite(duration) and 0 < duration <= 600_000):
        raise ValueError("the time must be between 0 and 600,000 ms")
    cells = {key: _cell_of(g["neuron"], spec) for key, g in spec["groups"].items()}
    dt = float(dt or spec.get("dt") or min([0.1, *[c.dt for c in cells.values()]]))
    if not 0 < dt <= 1:
        raise ValueError("dt must be between 0 and 1 ms")
    steps = int(round(duration / dt))
    total = sum(g["count"] for g in spec["groups"].values()) + sum(g["count"] for g in spec["inputs"].values())
    if total > 100_000:
        raise ValueError("that is over 100,000 neurons. This engine is made for smaller networks")
    # Wiring, parameters, inputs and noise each have their own random numbers, so that changing one leaves the others alone.
    lots = {name: np.random.default_rng([seed, k]) for k, name in enumerate(("wiring", "cells", "inputs", "noise"))}

    states, values = {}, {}
    for key, g in spec["groups"].items():
        cell, n = cells[key], g["count"]
        values[key] = _spread_params(cell, g, lots["cells"])
        states[key] = cell.init(values[key], n)
        if g["scatter"]:
            states[key]["v"] = states[key]["v"] + lots["cells"].uniform(0, g["scatter"], n)

    channels: Dict[Tuple[Any, ...], _Channel] = {}

    def channel(to: str, row: Mapping[str, Any]) -> _Channel:
        tag = (to, "kick") if row["kind"] == "kick" else (
            to, row["kind"], row["decay"], row["rise"], row["reversal"], row["magnesium"])
        if tag not in channels:
            channels[tag] = _Channel(row["kind"], row["decay"], row["rise"], row["reversal"], row["magnesium"], spec["groups"][to]["count"])
        return channels[tag]

    paths = _paths(spec, channel, lots["wiring"], dt)
    drips = []
    for key, row in spec["background"].items():
        for to in row["to"]:
            drips.append((row, channel(to, row), spec["groups"][to]["count"], row["rate"] * dt / 1000.0 * _along(row, np.arange(steps) * dt)))
    for c in channels.values():
        c.prepare(dt)
    mine = {key: [c for tag, c in channels.items() if tag[0] == key] for key in cells}
    leaving = {key: [q for q in paths if q.source == key] for key in [*cells, *spec["inputs"]]}
    learners = [q for q in paths if q.row.get("learn")]
    entering = {key: [q for q in learners if q.target == key] for key in cells}

    clock = np.arange(steps) * dt
    pushes = {key: [] for key in cells}
    for row in spec["stimuli"].values():
        shape = Stimulus(row["shape"], row["start"], row["stop"], row["frequency"], row["width"]).envelope(clock, duration) * row["current"]
        for to in row["to"]:
            n = spec["groups"][to]["count"]
            part = slice(int(round(row["part"][0] * n)), max(int(round(row["part"][0] * n)) + 1, int(round(row["part"][1] * n))))
            pushes[to].append((shape, None if part == slice(0, n) else part))
    fed: Dict[str, List[np.ndarray]] = {key: [] for key in cells}
    for to, sources in (feeds or {}).items():
        for source in sources:
            flow = np.asarray(source(clock), dtype=float)
            if flow.ndim > 1 and len(flow) not in (1, spec["groups"][to]["count"]):
                raise ValueError(f"{to} has {spec['groups'][to]['count']} neurons and the current has {len(flow)} rows. Give one row for each neuron, or one for all")
            fed[to].append(flow.ravel() if flow.ndim == 1 or len(flow) == 1 else flow.T)
    senders = {key: _Sender(row, dt, steps, duration, lots["inputs"]) for key, row in spec["inputs"].items()}

    order = [*cells, *senders]
    sizes = [spec["groups"][k]["count"] if k in cells else spec["inputs"][k]["count"] for k in order]
    offset = dict(zip(order, np.cumsum([0, *sizes[:-1]]).tolist()))
    every = max(1, int(round(max(0.2, duration / 25_000) / dt)))
    samples = (steps + every - 1) // every
    watch = {k: min(int(spec["record"]["voltage"]), spec["groups"][k]["count"]) for k in cells}
    volts = {k: np.empty((w, samples)) for k, w in watch.items() if w}
    marked = {k: np.zeros(w, dtype=bool) for k, w in watch.items()}
    want_field = spec["record"]["field"] and any(c.kind != "kick" for c in channels.values())
    fields = np.zeros((len(cells), samples)) if want_field else None
    slow_every = max(1, int(round(max(10.0, duration / 1000) / dt)))
    drift = np.empty((len(learners), (steps + slow_every - 1) // slow_every)) if learners else None
    before = [np.histogram(q.weight, bins=40, range=(0, q.row["learn"]["max"]))[0].tolist() for q in learners]
    jitter = {k: spec["groups"][k]["noise"] / math.sqrt(dt) for k in cells}
    out_t: List[np.ndarray] = []
    out_i: List[np.ndarray] = []
    names = list(cells)
    if stimulator is not None:
        stimulator.begin(dt, steps)
    shock = 0.0

    def note(key: str, who: np.ndarray, when: np.ndarray) -> None:
        out_t.append(when)
        out_i.append(who + offset[key])

    for k in range(steps):
        listened = 0.0
        for row, c, n, expected in drips:
            if row["start"] <= clock[k] < (duration if row["stop"] is None else row["stop"]) and expected[k]:
                slot = k % c.depth
                c.ring[slot] += row["weight"] * lots["inputs"].poisson(expected[k], n)
                c.used[slot] = True
        for q in learners:
            _learn_arrivals(q, k)
        for at, key in enumerate(names):
            cell, state, p = cells[key], states[key], values[key]
            v = cell.voltage(state)
            if k % every == 0 and watch[key]:
                w = watch[key]
                shown = v[:w].copy()
                if cell.resets:
                    shown[marked[key]] = cell.peak
                    marked[key][:] = False
                volts[key][:, k // every] = shown
            current: Any = p["I"]
            heard = 0.0
            for c in mine[key]:
                kick = c.arrive(k % c.depth)
                if c.kind == "kick":
                    if kick is not None:
                        hold = state.get("hold", state.get("_hold"))
                        state["v"] = v = v + (kick if hold is None else np.where(hold > 0, 0.0, kick))
                    continue
                if c.quiet:
                    continue
                push = c.level()
                if c.kind == "conductance":
                    if c.magnesium:  # Jahr & Stevens 1990: magnesium blocks the channel until the voltage rises
                        push = push / (1.0 + c.magnesium / 3.57 * np.exp(np.clip(-0.062 * v, -50, 50)))
                    push = push * (c.reversal - v)
                current = current + push
                if fields is not None or stimulator is not None:
                    heard += float(np.abs(push).mean())
            if stimulator is not None:
                if key in stimulator.reads:
                    listened += heard
                if shock and key in stimulator.into:
                    current = current + shock
            if fields is not None and k % every == 0:
                fields[at, k // every] = heard
            for shape, part in pushes[key]:
                if shape[k]:
                    if part is None:
                        current = current + shape[k]
                    else:
                        current = np.array(np.broadcast_to(current, v.shape))
                        current[part] += shape[k]
            for flow in fed[key]:
                current = current + flow[k]
            if jitter[key]:
                current = current + jitter[key] * lots["noise"].standard_normal(v.size)
            when = cell.advance(state, p, np.asarray(current), dt)
            fired = np.flatnonzero(~np.isnan(when))
            if fired.size:
                note(key, fired, (k + when[fired]) * dt)
                marked[key][fired[fired < watch[key]]] = True
                for q in entering[key]:
                    _learn_firing(q, fired)
                for q in leaving[key]:
                    _send(q, fired, k, dt)
        for key, sender in senders.items():
            fired, when = sender.fire(k)
            if fired.size:
                note(key, fired, when)
                for q in leaving[key]:
                    _send(q, fired, k, dt)
        if stimulator is not None:
            shock = stimulator.step(k, listened)
        if drift is not None and k % slow_every == 0:
            drift[:, k // slow_every] = [q.weight.mean() if q.count else 0.0 for q in learners]
        if progress is not None and k % 200 == 0:
            progress(k / steps)
    for key, cell in cells.items():
        if not np.isfinite(cell.voltage(states[key])).all():
            raise FloatingPointError(f"The neurons of {key} ran off to infinity. Try smaller weights or a smaller dt.")

    traces: List[Trace] = []
    if volts:
        traces.append(Trace("voltage", np.vstack(list(volts.values())), every * dt, "mV", [f"{key} {i + 1}" for key, row in volts.items() for i in range(len(row))]))
    if fields is not None:
        units = {cells[key].current_unit for key in cells}
        traces.append(Trace("synaptic current", fields, every * dt, units.pop() if len(units) == 1 else "", names))
    if drift is not None and spec["record"]["weights"]:
        traces.append(Trace("mean weight", drift, slow_every * dt, "", [q.name for q in learners]))
    count = sum(sizes)
    return Recording(
        spec["name"], duration, np.concatenate(out_t) if out_t else np.empty(0),
        np.concatenate(out_i) if out_i else np.empty(0, dtype=int), count, traces,
        [(key, offset[key], offset[key] + size) for key, size in zip(order, sizes)],
        [f"{key} {i + 1}" for key, size in zip(order, sizes) for i in range(size)] if count <= 200 else [],
        meta={**({"driven": True} if stimulator is not None or feeds else {}), "kind": "circuit", "model": spec["name"], "seed": seed, "dt": dt, "circuit": spec, "params": numbers_of(spec),
              "reference": spec["reference"], "synapses": [{"name": q.name, "from": q.source, "to": q.target, "count": q.count} for q in paths],
              "learned": [{"name": q.name, "max": q.row["learn"]["max"], "before": b, "after": np.histogram(
                  q.weight, bins=40, range=(0, q.row["learn"]["max"]))[0].tolist()} for q, b in zip(learners, before)]},
    )


class _Sender:
    """A group of cells that only send: random spikes at a set rate, or spikes from a list."""

    def __init__(self, row: Mapping[str, Any], dt: float, steps: int, duration: float, rng: np.random.Generator) -> None:
        self.dt, self.rng, self.count = dt, rng, row["count"]
        self.listed = None
        if "times" in row:
            who = np.concatenate([np.full(len(t), i) for i, t in enumerate(row["times"])]).astype(int)
            when = np.concatenate([np.asarray(t, dtype=float) for t in row["times"]]) + row["start"]
            stop = duration if row["stop"] is None else row["stop"]
            keep = (when < stop) & (when < duration)
            step = np.floor(when[keep] / dt).astype(int)
            at = np.argsort(step, kind="stable")
            self.listed = (who[keep][at], when[keep][at], np.searchsorted(step[at], np.arange(steps + 1)))
            return
        clock = np.arange(steps) * dt
        level = Stimulus("step", row["start"], row["stop"]).envelope(clock, duration) * _along(row, clock)
        if row.get("wave"):
            level = level * (1.0 + row["wave"]["depth"] * np.sin(2 * np.pi * row["wave"]["frequency"] * clock / 1000.0))
        self.chance = np.clip(1.0 - np.exp(-row["rate"] * dt / 1000.0 * level), 0.0, 1.0)

    def fire(self, k: int) -> Tuple[np.ndarray, np.ndarray]:
        if self.listed is not None:
            who, when, first = self.listed
            return who[first[k]:first[k + 1]], when[first[k]:first[k + 1]]
        fired = np.flatnonzero(self.rng.random(self.count) < self.chance[k])
        return fired, (k + self.rng.random(fired.size)) * self.dt


def _paths(spec: Mapping[str, Any], channel: Callable[..., _Channel], rng: np.random.Generator, dt: float) -> List[_Path]:
    paths = []
    amount = 0
    for name, row in spec["synapses"].items():
        for source in row["from"]:
            for target in row["to"]:
                many = len(row["from"]) * len(row["to"]) > 1
                senders = (spec["groups"].get(source) or spec["inputs"].get(source))["count"]
                listeners = spec["groups"][target]["count"]
                q = _Path(f"{name} {source}>{target}" if many else name, row, source, target, senders, listeners, channel(target, row),
                          max(1, int(round(row["delay"] / dt))))
                same = source == target
                q.uniform = row["pattern"] == "all" and not row.get("near") and not row["spread"] and not row["delay_spread"] and not row.get("learn")
                if q.uniform:
                    q.count = senders * listeners - (senders if same else 0)
                    q.marks["same"] = same
                    longest = q.steps
                else:
                    src, q.target_of, factor = _wire(rng, row, senders, listeners, same, name)
                    q.first = np.searchsorted(src, np.arange(senders + 1))
                    q.count = int(src.size)
                    weight = np.full(src.size, float(row["weight"]))
                    if factor is not None:
                        weight *= factor
                    if row["spread"]:
                        drawn = weight + row["spread"] * rng.standard_normal(src.size)
                        weight = np.maximum(drawn, 0.0) if row["weight"] >= 0 else np.minimum(drawn, 0.0)
                    q.weight = weight
                    longest = q.steps
                    if row["delay_spread"]:
                        late = np.maximum(1, np.rint((row["delay"] + row["delay_spread"] * rng.standard_normal(src.size)) / dt).astype(int))
                        q.late = late
                        longest = int(late.max(initial=1))
                    if row.get("learn"):
                        q.weight = np.clip(q.weight, 0.0, row["learn"]["max"])
                        order = np.argsort(q.target_of, kind="stable")
                        q.marks.update(
                            source=src, into=order, first_in=np.searchsorted(q.target_of[order], np.arange(listeners + 1)),
                            waiting=deque([None] * (q.steps - 1)), pre=np.zeros(senders), post=np.zeros(listeners),
                            pre_at=np.full(senders, -10 ** 9), post_at=np.full(listeners, -10 ** 9), now=0, dt=dt)
                amount += 0 if q.uniform else q.count
                if amount > MOST_SYNAPSES:
                    raise ValueError(f"that is over {MOST_SYNAPSES // 1_000_000} million synapses. Use fewer neurons or a lower chance")
                q.channel.depth = max(q.channel.depth, longest + 1)
                if row.get("fatigue"):
                    q.marks.update(x=np.ones(senders), u=np.zeros(senders), last=np.full(senders, -np.inf))
                if row["saturates"]:
                    q.marks.update(open=np.zeros(senders), open_at=np.full(senders, -np.inf))
                paths.append(q)
    return paths


def _reach(first: np.ndarray, who: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The numbers of all synapses that belong to ``who``, and how many each of them has."""
    lengths = first[who + 1] - first[who]
    offsets = np.repeat(first[who] - np.concatenate([[0], np.cumsum(lengths)[:-1]]), lengths)
    return offsets + np.arange(lengths.sum()), lengths


def _strength(q: _Path, fired: np.ndarray, now: float) -> Optional[np.ndarray]:
    """How strongly each sender's synapses act this time: they tire, and they saturate."""
    out = None
    row = q.row
    if "x" in q.marks:
        use, recover, helped = row["fatigue"]["use"], row["fatigue"]["recover"], row["fatigue"]["facilitate"]
        x, u, last = q.marks["x"], q.marks["u"], q.marks["last"]
        gap = now - last[fired]
        full = 1.0 - (1.0 - x[fired]) * np.exp(-gap / recover) if recover else np.ones(fired.size)
        ready = u[fired] * np.exp(-gap / helped) if helped else np.zeros(fired.size)
        ready = ready + use * (1.0 - ready)
        out = ready * full
        x[fired], u[fired], last[fired] = full - out, ready, now
    if "open" in q.marks:
        was, last = q.marks["open"], q.marks["open_at"]
        still = was[fired] * np.exp(-(now - last[fired]) / row["decay"])
        gain = row["saturates"] * (1.0 - still)
        was[fired], last[fired] = still + gain, now
        out = gain if out is None else out * gain
    return out


def _send(q: _Path, fired: np.ndarray, k: int, dt: float) -> None:
    """Put the effect of these spikes on its way."""
    if q.row.get("learn"):
        q.marks["waiting"][-1] = fired
        return
    c = q.channel
    strength = _strength(q, fired, k * dt)
    slot = (k + q.steps) % c.depth
    if q.uniform:
        weight = q.row["weight"]
        each = np.full(fired.size, weight) if strength is None else weight * strength
        c.ring[slot] += each.sum()
        if q.marks["same"]:
            c.ring[slot, fired] -= each
        c.used[slot] = True
        return
    which, lengths = _reach(q.first, fired)
    if not which.size:
        return
    amount = q.weight[which] if strength is None else q.weight[which] * np.repeat(strength, lengths)
    if q.late is None:
        c.ring[slot] += np.bincount(q.target_of[which], amount, minlength=q.listeners)
        c.used[slot] = True
    else:
        slots = (k + q.late[which]) % c.depth
        np.add.at(c.ring, (slots, q.target_of[which]), amount)
        c.used[np.unique(slots)] = True


# -- learning ---------------------------------------------------------------------------------


def _faded(level: np.ndarray, at: np.ndarray, who: np.ndarray, now: int, dt: float, tau: float) -> np.ndarray:
    return level[who] * np.exp(-(now - at[who]) * dt / tau)


def _learn_arrivals(q: _Path, k: int) -> None:
    """Spikes that reach learning synapses now: they act, and the weights change."""
    m = q.marks
    m["now"] = k
    waiting: Deque[Any] = m["waiting"]
    fired = None
    if len(waiting) >= q.steps:
        fired = waiting.popleft()
    waiting.append(None)
    if fired is None:
        return
    rule, dt = q.row["learn"], m["dt"]
    which, lengths = _reach(q.first, fired)
    if which.size:
        strength = _strength(q, fired, k * dt)
        amount = q.weight[which] if strength is None else q.weight[which] * np.repeat(strength, lengths)
        slot = k % q.channel.depth
        listeners = q.target_of[which]
        q.channel.ring[slot] += np.bincount(listeners, amount, minlength=q.listeners)
        q.channel.used[slot] = True
        tau = rule["tau"] if rule["rule"] == "balance" else rule["tau_down"]
        post = _faded(m["post"], m["post_at"], listeners, k, dt, tau)
        if rule["rule"] == "balance":
            goal = 2.0 * rule["target"] * rule["tau"] / 1000.0
            q.weight[which] = np.clip(q.weight[which] + rule["speed"] * (post - goal), 0.0, rule["max"])
        else:
            step = rule["down"] * post * (q.weight[which] if rule["soft"] else rule["max"])
            q.weight[which] = np.clip(q.weight[which] - step, 0.0, rule["max"])
    tau = rule["tau"] if rule["rule"] == "balance" else rule["tau_up"]
    m["pre"][fired] = _faded(m["pre"], m["pre_at"], fired, k, dt, tau) + 1.0
    m["pre_at"][fired] = k


def _learn_firing(q: _Path, fired: np.ndarray) -> None:
    """The listeners fired: synapses that spoke just before get stronger."""
    m, rule = q.marks, q.row["learn"]
    k, dt = m["now"], m["dt"]
    which, _ = _reach(m["first_in"], fired)
    if which.size:
        which = m["into"][which]
        balance = rule["rule"] == "balance"
        pre = _faded(m["pre"], m["pre_at"], m["source"][which], k, dt, rule["tau"] if balance else rule["tau_up"])
        step = rule["speed"] * pre if balance else rule["up"] * pre * (rule["max"] - q.weight[which] if rule["soft"] else rule["max"])
        q.weight[which] = np.clip(q.weight[which] + step, 0.0, rule["max"])
    tau = rule["tau"] if rule["rule"] == "balance" else rule["tau_down"]
    m["post"][fired] = _faded(m["post"], m["post_at"], fired, k, dt, tau) + 1.0
    m["post_at"][fired] = k
