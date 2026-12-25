"""Build a network in a script, line by line.

    from neurolab import Network

    net = Network("My first rhythm")
    e = net.group("E", 160, "cortical", I=3.0, g_M=0.03, noise=1.0)
    i = net.group("I", 40, "wang-buzsaki", noise=0.5)
    net.connect(e, i, 0.012, chance=0.5)
    net.connect(i, e, 0.02, "gaba", chance=0.6, decay=5, reversal=-80)
    result = net.run(600)

A script and a network file say the same things in the same words, so
``net.write("rhythm.toml")`` turns one into the other. ``Network("gamma")``
starts from a network of the library, which you can then change.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Union

import numpy as np

from . import circuit as C
from ..language.library import find_model
from ..recording import Recording

SHELF = Path(__file__).resolve().parents[2] / "data" / "networks"
_GROUP = ("noise", "scatter", "preset")
_SYNAPSE = ("delay", "delay_spread", "spread", "near", "each", "pattern", "decay", "rise", "reversal", "magnesium", "saturates", "fatigue", "learn", "kind")


class Group(str):
    """The name of a group of neurons. It works wherever a name does."""


class Network:
    """Groups of neurons and what joins them."""

    def __init__(self, start: str = "", workspace: Optional[Path] = None):
        self.workspace = workspace
        self.data: Dict[str, Any] = {"name": start or "Your network"}
        self._spec: Optional[Dict[str, Any]] = None
        path = Path(str(start))
        known = {p.stem: p for p in sorted(SHELF.glob("*.toml"))}
        if start.lower() in known:
            path = known[start.lower()]
        if path.suffix == ".toml":
            if not path.is_file():
                raise FileNotFoundError(f"There is no network file {start}")
            self.data = C.read_toml(path.read_text(encoding="utf-8-sig"), path.name)
            self._folder: Optional[Path] = path.parent
        else:
            self._folder = Path(workspace) if workspace else Path.cwd()

    def __repr__(self) -> str:
        groups = ", ".join(f"{k} ({g.get('count', 100)} {g.get('neuron', '')})" for k, g in self.data.get("groups", {}).items())
        return f"<Network '{self.data['name']}': {groups or 'empty'}>"

    def _add(self, table: str, name: str, row: Dict[str, Any]) -> None:
        rows = self.data.setdefault(table, {})
        key, k = name, 2
        while key in rows:
            key, k = f"{name}_{k}", k + 1
        rows[key] = {a: b for a, b in row.items() if b is not None}

    # -- parts -----------------------------------------------------------------------------------------

    def group(self, name: str, count: int = 100, neuron: str = "adex", *, spread: Optional[Mapping[str, float]] = None, **params: Any) -> Group:
        """A group of neurons of one kind. Any parameter of the neuron can be given by name."""
        row: Dict[str, Any] = {"neuron": str(neuron), "count": int(count)}
        row.update({k: params.pop(k) for k in _GROUP if k in params})
        cell = find_model(neuron, self.workspace)
        for key in params:
            cell.param(key)                      # a wrong name is told here, not when it runs
        if params:
            row["params"] = {k: float(v) for k, v in params.items()}
        if spread:
            row["spread"] = {k: float(v) for k, v in spread.items()}
        if name in self.data.get("groups", {}):
            raise ValueError(f"There is already a group called {name}")
        self.data.setdefault("groups", {})[name] = row
        return Group(name)

    def source(self, name: str, count: int = 100, rate: float = 10.0, **more: Any) -> Group:
        """Cells that only send random spikes, at ``rate`` per second each."""
        self.data.setdefault("inputs", {})[name] = {"count": int(count), "rate": float(rate), **more}
        return Group(name)

    def connect(self, sender: Union[str, Sequence[str]], listener: Union[str, Sequence[str]], weight: float = 1.0, receptor: str = "ampa", *,
                chance: Optional[float] = None, name: str = "", **more: Any) -> "Network":
        """Synapses from one group to another. ``receptor``: ampa, nmda, gaba, gaba-b."""
        wrong = [k for k in more if k not in _SYNAPSE]
        if wrong:
            raise TypeError(f"A connection has no '{wrong[0]}'. It has: chance, {', '.join(_SYNAPSE)}")
        a, b = _plain(sender), _plain(listener)
        row: Dict[str, Any] = {"from": a, "to": b, "receptor": receptor, "weight": float(weight), "chance": chance, **more}
        self._add("synapses", name or f"{_word(a)}_to_{_word(b)}", row)
        return self

    def background(self, to: Union[str, Sequence[str]], rate: float, weight: float, receptor: str = "ampa", **more: Any) -> "Network":
        """Random input from the rest of the brain: ``rate`` spikes per second reach every neuron."""
        self._add("background", f"to_{_word(_plain(to))}", {"to": _plain(to), "rate": float(rate), "weight": float(weight), "receptor": receptor, **more})
        return self

    def stimulate(self, to: Union[str, Sequence[str]], current: float, start: float = 0.0, stop: Optional[float] = None, **more: Any) -> "Network":
        """Current into a group for a while. ``part=[0.4, 0.6]`` reaches only some of it."""
        self._add("stimuli", "stimulus", {"to": _plain(to), "current": float(current), "start": float(start), "stop": stop, **more})
        return self

    def change(self, **numbers: float) -> "Network":
        """Change numbers by their path, with a double underline for the dot: ``net.change(EI__weight=0.02)``."""
        self._changes().update({k.replace("__", "."): float(v) for k, v in numbers.items()})
        C.change(self.spec(), self._changes())
        return self

    def _changes(self) -> Dict[str, float]:
        if not hasattr(self, "_changed"):
            self._changed: Dict[str, float] = {}
        return self._changed

    # -- the whole ---------------------------------------------------------------------------------------

    def spec(self) -> Dict[str, Any]:
        """The full description, checked and with everything filled in."""
        return C.complete(copy.deepcopy(self.data), self.data.get("name", "network"), self._folder)

    def run(self, duration: float = 1000.0, seed: int = 1, dt: Optional[float] = None, progress: Optional[Callable[[float], None]] = None) -> Recording:
        from .. import stage

        rec = C.simulate_circuit(self.spec(), params=self._changes(), duration=duration, seed=seed, dt=dt, progress=progress)
        stage.send(rec)
        return rec

    def write(self, path: Union[str, Path]) -> Path:
        """Save the network as a file that ``lab sim`` and the Studio can open."""
        path = Path(path)
        path.write_text(_toml(self.data), encoding="utf-8")
        return path


def _plain(x: Union[str, Sequence[str]]) -> Union[str, List[str]]:
    return str(x) if isinstance(x, str) else [str(v) for v in x]


def _word(x: Union[str, Sequence[str]]) -> str:
    return x if isinstance(x, str) else "_".join(x)


def _value(x: Any) -> str:
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if isinstance(x, (float, np.floating)):
        return repr(float(x))
    if isinstance(x, str):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(x, Mapping):
        return "{ " + ", ".join(f"{k} = {_value(v)}" for k, v in x.items()) + " }"
    return "[" + ", ".join(_value(v) for v in x) + "]"


def _toml(data: Mapping[str, Any]) -> str:
    out = [f"{k} = {_value(v)}" for k, v in data.items() if not isinstance(v, Mapping)]
    for table, rows in data.items():
        if isinstance(rows, Mapping):
            for name, row in rows.items():
                out += ["", f"[{table}.{name}]"] + [f"{k} = {_value(v)}" for k, v in row.items()]
    return "\n".join(out) + "\n"
