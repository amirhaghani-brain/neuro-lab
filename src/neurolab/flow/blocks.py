"""The kinds of blocks: what each takes in, what it gives, its settings, and the work it does.

A kind is a function with a description. To add one, write the function and put ``@block`` above it.
Your own blocks are Python files in the ``blocks`` folder of a workspace: see :mod:`own`.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..engine.analysis import panels as P
from ..engine.recording import Recording
from . import cells as N
from . import equation as E
from . import learn as L
from .values import Answers, Examples, FlowError, Signal, Spikes, Table, Value, as_recording, of_recording, short

ANY = ("signal", "spikes", "table", "examples", "answers")


@dataclass(frozen=True)
class Port:
    key: str
    label: str
    takes: Tuple[str, ...] = ("signal",)
    many: bool = False
    need: bool = False
    into: str = ""                     # "cells" for a wire that has settings of its own

    def told(self) -> Dict[str, Any]:
        return {"key": self.key, "label": self.label, "takes": list(self.takes), "many": self.many, "need": self.need, "into": self.into}


@dataclass
class Arrived:
    value: Value
    wire: Mapping[str, Any]
    name: str                          # of the block it comes from


@dataclass
class World:
    duration: float = 1000.0
    seed: int = 1
    workspace: Optional[Path] = None
    scripts: bool = True               # whether Python of a stranger's file may run
    tell: Callable[[float, str], None] = lambda part, step="": None
    memo: Dict[str, Any] = field(default_factory=dict)                # what took long and may be needed again, such as a trained network


@dataclass
class Outcome:
    outs: Dict[str, Value] = field(default_factory=dict)
    say: str = ""
    panels: List[Dict[str, Any]] = field(default_factory=list)       # the first one is drawn on the block
    notes: List[str] = field(default_factory=list)
    text: str = ""                                                   # what a script printed
    scene: Optional[Recording] = None                                # neurons that can be looked at in 3D
    ports: Optional[Dict[str, List[Port]]] = None                    # when they are known only now
    big: str = ""                                                    # an answer to show in large letters
    glow: Optional[float] = None                                     # 0 to 1: how loudly the block says yes


Setting = Dict[str, Any]


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    group: str
    about: str
    settings: Tuple[Setting, ...]
    ports: Callable[[Mapping[str, Any]], Tuple[List[Port], List[Port]]]
    work: Callable[[Mapping[str, Any], Dict[str, List[Arrived]], World], Outcome]
    more: str = ""                     # an explanation in plain words
    sources: Callable[[Mapping[str, Any], World], Any] = lambda s, w: None       # what else it depends on, such as a file
    presets: Tuple[Tuple[str, Dict[str, Any]], ...] = ()               # ready-made settings, each with a name

    def told(self) -> Dict[str, Any]:
        ins, outs = _safely(self.ports, self.fill({}))
        return {"key": self.key, "name": self.name, "group": self.group, "about": self.about, "more": self.more, "settings": list(self.settings), "presets": [list(p) for p in self.presets],
                "in": [p.told() for p in ins], "out": [p.told() for p in outs]}

    def fill(self, given: Mapping[str, Any]) -> Dict[str, Any]:
        """The settings, complete and inside their limits."""
        out = {}
        for s in self.settings:
            v = given.get(s["key"], s["value"])
            if s["type"] == "number":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise FlowError(f"{s['label']} should be a number, not '{v}'.") from None
                if not math.isfinite(v) or v < s.get("least", -math.inf) or v > s.get("most", math.inf):
                    raise FlowError(f"{s['label']} goes from {s.get('least', '?')} to {s.get('most', '?')}.")
            elif s["type"] == "choice" and v not in [o[0] for o in s["options"]]:
                v = s["value"]
            elif s["type"] == "toggle":
                v = bool(v)
            elif s["type"] in ("text", "code", "source", "file", "drawing"):
                v = str(v)[:200_000]
            out[s["key"]] = v
        return out


KINDS: Dict[str, Kind] = {}


def _safely(ports: Any, settings: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    try:
        return ports(settings)
    except FlowError:
        return [], []


def number(key: str, label: str, value: float, low: float, high: float, unit: str = "", **more: Any) -> Setting:
    return {"type": "number", "key": key, "label": label, "value": value, "low": low, "high": high, "unit": unit, **more}


def choice(key: str, label: str, value: str, options: Sequence[Tuple[str, str]], **more: Any) -> Setting:
    return {"type": "choice", "key": key, "label": label, "value": value, "options": [list(o) for o in options], **more}


def block(key: str, name: str, group: str, about: str, *settings: Setting, takes: Any = (), gives: Any = (), more: str = "", sources: Any = None,
          presets: Sequence[Tuple[str, Dict[str, Any]]] = ()) -> Callable[..., Any]:
    """Make a kind of block from a function."""
    fixed = None if callable(takes) else ([p if isinstance(p, Port) else Port(*p) for p in takes], [p if isinstance(p, Port) else Port(*p) for p in gives])

    def wrap(work: Callable[..., Outcome]) -> Callable[..., Outcome]:
        KINDS[key] = Kind(key, name, group, about, tuple(settings), takes if fixed is None else (lambda s: fixed), work, more, sources or (lambda s, w: None), tuple(presets))
        return work

    return wrap


# -- drawing what a wire carries ------------------------------------------------------------------------------------------

def draw(value: Value, title: str = "", most: int = 6) -> Dict[str, Any]:
    if isinstance(value, Signal):
        t = value.times
        long = value.duration > 20_000
        rows = [P.line(value.names[i] or title, t / 1000 if long else t, value.values[i]) for i in range(min(most, len(value.values)))]
        more = len(value.values) - most
        return P.xy(title, rows, "s" if long else "ms", value.unit, note=f"The first {most} of {len(value.values)} channels." if more > 0 else "")
    if isinstance(value, Spikes):
        return raster(value, title)
    if isinstance(value, Examples):
        return show_examples(value, title)
    if isinstance(value, Answers):
        return P.bars(title, value.names, value.values.mean(axis=0), "average answer")
    names = value.numbers()
    if len(names) >= 2:
        return P.xy(title, [P.line("", value[names[0]], value[names[1]], style="dots")], names[0], names[1])
    return P.table(title, list(value.columns), [[_cell(value.columns[c][i]) for c in value.columns] for i in range(min(40, value.rows))])


def show_examples(value: Examples, title: str = "", most: int = 40, seed: int = 0) -> Dict[str, Any]:
    pick = np.sort(np.random.default_rng(seed).choice(len(value.x), min(most, len(value.x)), replace=False))
    said = [value.names[int(value.y[i])] if value.names else f"{float(value.y[i]):g}" for i in pick]
    if value.shape:
        return P.pictures(title, value.x[pick].reshape(-1, *value.shape), said, note=f"{len(pick)} of {len(value.x):,}." if len(pick) < len(value.x) else "")
    head = value.columns or [f"{i + 1}" for i in range(value.x.shape[1])]
    return P.table(title, [*head[:8], value.title or "answer"], [[*[_cell(v) for v in value.x[i][:8]], w] for i, w in zip(pick, said)])


def _cell(x: Any) -> Any:
    return float(x) if isinstance(x, (float, np.floating)) else int(x) if isinstance(x, (int, np.integer)) else str(x)


def raster(value: Spikes, title: str = "", most: int = 60) -> Dict[str, Any]:
    """Spikes of up to 60 neurons, and never more than can be seen."""
    pick = np.unique(np.linspace(0, len(value.trains) - 1, min(most, len(value.trains))).astype(int)) if value.trains else []
    end, total = value.duration, sum(len(value.trains[i]) for i in pick)
    if total > 6000:
        end = value.duration * 6000 / total
    said = [f"{len(pick)} of {len(value.trains)} neurons"] if len(pick) < len(value.trains) else []
    if end < value.duration:
        said.append(f"the first {end / 1000:.1f} s")
    return P.raster(title, [value.trains[i][value.trains[i] <= end] for i in pick], names=[value.names[i] for i in pick], span=(0, end), note="Shown: " + ", ".join(said) + "." if said else "")


def _hz(x: float) -> str:
    return f"{x:.0f}" if x >= 20 else f"{x:.1f}" if x >= 0.1 or x == 0 else f"{x:.2f}"


def _spikes_said(s: Spikes) -> str:
    return f"{s.count:,} spike{'s' if s.count != 1 else ''}" + (f", {_hz(s.rate)} per second{' each' if len(s.trains) > 1 else ''}" if s.count > 1 else "")


def _only(got: Dict[str, List[Arrived]], key: str) -> Value:
    if not got.get(key):
        raise FlowError("Connect something to its left side.")
    return got[key][0].value


def _one_signal(got: Dict[str, List[Arrived]], key: str = "in") -> Signal:
    value = _only(got, key)
    if not isinstance(value, Signal):
        raise FlowError("This needs a signal.")
    return value


# -- where things come from -------------------------------------------------------------------------------------------------

def _rows_of(path: Path) -> Table:
    import csv as reader

    text = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        style: Any = reader.Sniffer().sniff(text[:4000], delimiters=",;\t ")
    except csv.Error:
        style = reader.excel
    rows = [r for r in reader.reader(text.splitlines(), style) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise FlowError(f"{path.name} has no rows.")

    def is_number(c: str) -> bool:
        try:
            float(c)
            return True
        except ValueError:
            return c.strip().lower() in ("", "na", "nan")

    head = [f"column {i + 1}" for i in range(len(rows[0]))] if all(is_number(c) for c in rows[0]) else [c.strip() or f"column {i + 1}" for i, c in enumerate(rows.pop(0))]
    out: Dict[str, np.ndarray] = {}
    for i, name in enumerate(head):
        cells = [r[i].strip() if i < len(r) else "" for r in rows]
        while name in out:
            name += "'"
        out[name] = np.array([float(c) if c.strip().lower() not in ("", "na", "nan") else np.nan for c in cells]) if all(is_number(c) for c in cells) else np.array(cells)
    return Table(out)


def _place(text: str, world: World) -> Path:
    path = Path(text).expanduser()
    return path if path.is_absolute() else (world.workspace or Path(".")) / path


def _stamp_of(key: str) -> Callable[..., Any]:
    def look(s: Mapping[str, Any], world: World) -> Any:
        try:
            info = _place(s[key], world).stat()
            return [info.st_mtime_ns, info.st_size]
        except (OSError, ValueError):
            return None
    return look


@block("recording", "Recording", "Data", "A file, a kept result, or a practice recording",
       {"type": "source", "key": "from", "label": "What to open", "value": "practice/arm"},
       number("start", "Begin at", 0, 0, 60, "s", least=0), number("length", "Take", 60, 1, 300, "s", least=0.001),
       takes=lambda s: ([], []), sources=_stamp_of("from"),
       more="Reads spike times and signals from CSV, TXT, NPY, NPZ, EDF, NWB and other files, and the results that NeuroLab keeps. The practice recordings are made by NeuroLab, so the right answer is known.")
def recording(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    text = s["from"].strip()
    if not text:
        raise FlowError("Choose a recording.")
    try:
        if text.startswith("practice/"):
            from ..engine.files.practice import practice

            rec = practice(text)
        elif text.startswith("run/"):
            from ..engine.runs import find_run

            rec = find_run((world.workspace or Path(".")) / "results", text[4:]).load()
        else:
            from ..engine.files.importer import open_recording

            rec = open_recording(_place(text, world))
    except (ValueError, OSError, LookupError) as error:
        raise FlowError(str(error.args[0] if error.args else error)) from None
    a, b = s["start"] * 1000, min(rec.duration, (s["start"] + s["length"]) * 1000)
    if a >= rec.duration:
        raise FlowError(f"It is only {rec.duration / 1000:.1f} s long. Begin earlier.")
    outs: Dict[str, Value] = {}
    for key, value in of_recording(rec).items():
        if isinstance(value, Signal):
            i, j = int(round(a / value.dt)), max(int(round(a / value.dt)) + 1, int(round(b / value.dt)))
            outs[key] = Signal(value.values[:, i:j], value.dt, value.unit, value.names)
        elif isinstance(value, Spikes):
            outs[key] = Spikes([t[(t >= a) & (t < b)] - a for t in value.trains], b - a, value.names)
    shown = [draw(v, k) for k, v in outs.items()]
    return Outcome(outs, f"{(b - a) / 1000:.0f} s" + (f", {_spikes_said(outs['spikes'])}" if "spikes" in outs else f" at {outs[next(iter(outs))].rate:,.0f} samples per second"), shown,       # type: ignore[union-attr, arg-type]
                   [str(n) for n in rec.meta.get("notes", [])], ports={"out": [Port(k, k, (v.kind,)) for k, v in outs.items()]})


SHAPES = (("steps", "Step"), ("pulses", "Pulses"), ("wave", "Wave"), ("ramp", "Ramp"), ("sweep", "Sweep of rhythms"), ("noise", "Noise"))


@block("wave", "Signal", "Data", "A step, pulses, a wave or noise",
       choice("shape", "Shape", "wave", SHAPES), number("size", "Size", 1, -5, 5), number("base", "Level under it", 0, -5, 5),
       number("rate", "Rhythm", 5, 0.5, 80, "Hz", least=0.001, when={"shape": ["wave", "pulses"]}), number("width", "Each pulse lasts", 10, 1, 100, "ms", least=0.01, when={"shape": ["pulses"]}),
       number("tau", "It changes within", 10, 0, 100, "ms", least=0, when={"shape": ["noise"]}), number("start", "Begins at", 0, 0, 1000, "ms", least=0), number("stop", "Ends at (0 is never)", 0, 0, 1000, "ms", least=0),
       {"type": "text", "key": "unit", "label": "Unit", "value": ""}, gives=[("out", "signal", ("signal",))])
def wave(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    dt = max(0.1, world.duration / 100_000)
    t = np.arange(max(1, int(round(world.duration / dt)))) * dt
    stop = s["stop"] if s["stop"] > s["start"] else np.inf
    on, since = (t >= s["start"]) & (t < stop), t - s["start"]
    shape = s["shape"]
    if shape == "pulses":
        y = (np.mod(since, 1000 / s["rate"]) < s["width"]).astype(float)
    elif shape == "wave":
        y = np.sin(2 * np.pi * s["rate"] * since / 1000)
    elif shape == "ramp":
        y = since / max(min(stop, world.duration) - s["start"], dt)
    elif shape == "sweep":        # the rhythm climbs evenly from 0 to 100 a second
        y = np.sin(np.pi * 100 * since ** 2 / 1000 / max(world.duration - s["start"], dt))
    elif shape == "noise":
        x = np.random.default_rng(world.seed).standard_normal(len(t))
        if s["tau"] > dt:         # Ornstein-Uhlenbeck: it forgets with this time constant, and its spread stays 1
            keep = math.exp(-dt / s["tau"])
            push, y, now = math.sqrt(1 - keep ** 2), np.empty_like(x), float(x[0])
            for k, w in enumerate((x * push).tolist()):
                now = now * keep + w
                y[k] = now
        else:
            y = x
    else:
        y = np.ones_like(t)
    out = Signal(s["base"] + s["size"] * np.where(on, y, 0.0), dt, s["unit"].strip())
    return Outcome({"out": out}, dict(SHAPES)[shape] + (f", {s['rate']:g} per second" if shape in ("wave", "pulses") else ""), [draw(out, "Signal")])


@block("rain", "Random spikes", "Data", "Neurons that fire by chance",
       number("count", "Neurons", 20, 1, 200, step=1, least=1, most=5000), number("rate", "Rate", 10, 0, 100, "Hz", least=0, most=2000),
       takes=lambda s: ([Port("rate", "rate", ("signal",))], [Port("spikes", "spikes", ("spikes",))]),
       more="Poisson spikes: in every moment each neuron has the same small chance to fire. A signal on the left changes that chance over time and counts in spikes per second.")
def rain(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    rng, n = np.random.default_rng(world.seed), int(s["count"])
    if got.get("rate"):
        drive = _one_signal(got, "rate")
        if len(drive.values) not in (1, n):
            raise FlowError(f"The rate has {len(drive.values)} channels, for {n} neurons. Give one for each, or one for all.")
        expected = np.maximum(drive.values, 0) * drive.dt / 1000
        if expected.max() > 0.5:
            raise FlowError("That rate is too high for the steps of this signal: more than one spike in every second step.")
        expected = np.broadcast_to(expected, (n, expected.shape[1]))
        trains = []
        for row in expected:
            at = np.flatnonzero(rng.random(len(row)) < 1 - np.exp(-row))
            trains.append((at + rng.random(len(at))) * drive.dt)
        out = Spikes(trains, drive.duration)
    else:
        out = Spikes([np.sort(rng.uniform(0, world.duration, rng.poisson(s["rate"] * world.duration / 1000))) for _ in range(n)], world.duration)
    return Outcome({"spikes": out}, _spikes_said(out), [raster(out, "Spikes")])


@block("table", "Table", "Data", "Rows and columns from a CSV file", {"type": "file", "key": "file", "label": "File", "value": "", "ends": [".csv", ".tsv", ".txt"]},
       gives=[("table", "table", ("table",))], sources=_stamp_of("file"))
def table(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    if not s["file"].strip():
        raise FlowError("Choose a CSV file. You can drop one on this window.")
    path = _place(s["file"].strip(), world)
    if not path.is_file():
        raise FlowError(f"There is no file at {s['file']}.")
    if path.stat().st_size > 50_000_000:
        raise FlowError("That table is over 50 MB.")
    out = _rows_of(path)
    show = P.table(path.name, list(out.columns), [[_cell(out.columns[c][i]) for c in out.columns] for i in range(min(60, out.rows))], note=f"The first 60 of {out.rows:,} rows." if out.rows > 60 else "")
    return Outcome({"table": out}, out.said(), [draw(out, path.name), show] if len(out.numbers()) >= 2 else [show])


# -- calculating ----------------------------------------------------------------------------------------------------------------

def _equation_ports(s: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    e = E.read_block(s["text"])
    ins = [Port(name, name, ("signal",), need=True) for name in e.inputs]
    if e.free:
        ins.append(Port("match ", "match", ("signal",)))
    return ins, [Port(name, name, ("signal",)) for name in e.outputs]


@block("equation", "Equation", "Calculate", "Your own maths, applied at every moment",
       {"type": "code", "key": "text", "label": "Equations", "lang": "neuro", "value": "y' = (x - y) / tau\ntau = 20 ms\n"}, takes=_equation_ports,
       more="Every letter that you use and do not define becomes an input. y' = means how fast y changes. Put a ? after a number, and wire a recording to match: NeuroLab finds the number that fits it best.")
def equation(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    e = E.read_block(s["text"])
    missing = [n for n in e.inputs if not got.get(n)]
    if missing:
        raise FlowError(f"{' and '.join(missing)} {'comes' if len(missing) == 1 else 'come'} from outside. Connect a signal, or write a number for {'it' if len(missing) == 1 else 'them'}.")
    inputs = {n: _one_signal(got, n) for n in e.inputs}
    found: Dict[str, float] = {}
    say, notes, target = "", [], None
    if e.free and got.get("match "):
        target = _one_signal(got, "match ")
        found, unsure, score = E.fit(e, inputs, target, e.outputs[0], world.duration, lambda step: world.tell(0.0, step))
        parts = [f"{k} = {found[k]:.4g}" + (f" ± {unsure[k]:.2g}" if np.isfinite(unsure[k]) else "") + (f" {e.units[k]}" if e.units.get(k) else "") for k in found]
        say = ", ".join(parts) + f". Explains {max(score, 0) * 100:.0f}%"
        notes.append("± is one standard error. It is only right if the equation itself is.")
    got_all = E.solve(e, inputs, world.duration, found)
    dt, _ = E._clock(inputs, world.duration)
    first = next(iter(inputs.values()), None)
    same = {inputs[n].unit for n in e.inputs}
    unit = same.pop() if len(same) == 1 else ""
    names = max((v.names for v in inputs.values()), key=len) if inputs else []
    outs: Dict[str, Value] = {k: Signal(v, dt, unit, list(names) if len(names) == len(v) else []) for k, v in got_all.items()}
    rows = []
    for k, v in outs.items():
        rows.append(P.line(k, v.times, v.values[0]))                               # type: ignore[union-attr]
    if target is not None:
        rows.insert(0, P.line("to match", target.times, target.values[0]))
    elif first is not None and len(rows) == 1:
        rows.insert(0, P.line(e.inputs[0], first.times, first.values[0]))
    return Outcome(outs, say or ", ".join(f"{k} from {short(np.min(v.values))} to {short(np.max(v.values))}" for k, v in list(outs.items())[:2]), [P.xy("Result", rows, "ms", unit)], notes)      # type: ignore[union-attr]


def _script_ports(s: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    from .own import ports_of

    return ports_of(s["text"])


SCRIPT = '''import numpy as np

def block(x):
    """Whatever you like. x is a signal: x.values, x.dt, x.times"""
    return x ** 2
'''


@block("script", "Script", "Calculate", "Python between two wires", {"type": "code", "key": "text", "label": "Python", "lang": "python", "value": SCRIPT}, takes=_script_ports,
       more="Write a function called block. Its arguments become the inputs, and what it returns becomes the output. You can calculate with signals as with numpy arrays, and spikes are a list of arrays with times in ms.")
def script(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    from .own import run_script

    return run_script(s["text"], got, world)


@block("filter", "Filter", "Calculate", "Keep some rhythms, take out others",
       choice("way", "Keep", "band", (("low", "Slow ones"), ("high", "Fast ones"), ("band", "A band"), ("stop", "All but a band"))),
       number("low", "From", 5, 0.1, 500, "Hz", least=0.0001, log=True, when={"way": ["high", "band", "stop"]}), number("high", "To", 30, 0.1, 5000, "Hz", least=0.0001, log=True, when={"way": ["low", "band", "stop"]}),
       takes=[("in", "signal", ("signal",), False, True)], gives=[("out", "filtered", ("signal",))],
       more="Its curve is that of a Butterworth filter of order 4 on each side. It looks at the past and the future together, so nothing is shifted in time. A filter in a device cannot do that.")
def filtered(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x, way = _one_signal(got), s["way"]
    low, high, half = s["low"], s["high"], x.rate / 2
    if way in ("band", "stop") and low >= high:
        raise FlowError("The band has to begin below where it ends.")
    if (low if way != "low" else high) >= half:
        raise FlowError(f"This signal has {x.rate:g} samples per second, so it holds nothing above {half:g} Hz.")
    n = x.values.shape[1]
    side = min(n - 1, int(3000 / max(low if way != "low" else high, 0.05) / x.dt) + 8)
    padded = np.pad(x.values, [(0, 0), (side, side)], mode="reflect", reflect_type="odd") if side > 0 else x.values
    f = np.fft.rfftfreq(padded.shape[1], x.dt / 1000)
    up, down = 1 / np.sqrt(1 + (low / np.maximum(f, 1e-9)) ** 8), 1 / np.sqrt(1 + (f / high) ** 8)
    gain = {"low": down, "high": up, "band": up * down, "stop": 1 - up * down}[way]
    y = np.fft.irfft(np.fft.rfft(padded, axis=1) * gain, padded.shape[1], axis=1)[:, side:side + n]
    out = Signal(y, x.dt, x.unit, x.names)
    share = float(out.values.var(axis=1).sum() / max(x.values.var(axis=1).sum(), 1e-300))
    said = {"low": f"Below {high:g} Hz", "high": f"Above {low:g} Hz", "band": f"{low:g} to {high:g} Hz", "stop": f"Without {low:g} to {high:g} Hz"}[way]
    return Outcome({"out": out}, f"{said}: {share * 100:.0f}% of the ups and downs", [P.xy("Before and after", [P.line("before", x.times, x.values[0]), P.line("after", out.times, out.values[0])], "ms", x.unit)])


# -- neurons ------------------------------------------------------------------------------------------------------------------------

LEAKY = """neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 20 ms
  fire when v > -50, then v = rest, pause 2 ms

cell A
"""
PAIR = """neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 20 ms
  fire when v > -50, then v = rest, pause 2 ms

cell E[40], I[10]
rain on E at 800 Hz strength 1.4
E -> I strength 0.6 chance 30%
I -| E strength 1.2 chance 50% fade 8 ms
"""


def cell_ports(s: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    p = N.program_of(s["text"])
    groups, senders = list(p.data["groups"]), list(p.data.get("inputs") or {})
    alone = len(groups) == 1 and not senders
    ins = [Port(g, "input" if alone else g, ("signal", "spikes"), True, into="cells") for g in groups]
    outs = [Port(g, "spikes" if alone else g, ("spikes",)) for g in [*groups, *senders]]
    return ins, [*outs, Port("voltage", "voltage", ("signal",))]


def _cells_said(rec: Recording, outs: Mapping[str, Value]) -> Outcome:
    volts = outs.get("voltage")
    trains = {k: v for k, v in outs.items() if isinstance(v, Spikes)}
    many = sum(len(v.trains) for v in trains.values())
    say = _spikes_said(next(iter(trains.values()))) if len(trains) == 1 else ", ".join(f"{k} {_hz(v.rate)}" for k, v in list(trains.items())[:4]) + " spikes per second"
    shown = []
    if volts is not None:
        shown.append(draw(volts, "Voltage", 3))
    if many > 1:
        rows = Spikes([t for v in trains.values() for t in v.trains], rec.duration, [n for v in trains.values() for n in v.names])
        shown.insert(0, raster(rows, "Spikes"))
    return Outcome(dict(outs), say, shown, scene=rec)


def cells_work(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    p = N.program_of(s["text"])
    entries = [N.Entry(group, a.value, a.wire) for group in p.data["groups"] for a in got.get(group, [])]
    span = max([e.value.duration for e in entries if not isinstance(e.value, Table)], default=world.duration)
    rec, outs = N.simulate({"x": p}, [], {"x": entries}, _span(span), world.seed, lambda u: world.tell(u, ""))
    return _cells_said(rec, outs["x"])


def _span(ms: float) -> float:
    if ms > 60_000:
        raise FlowError(f"That is {ms / 1000:.0f} s of neurons. Take at most 60 s, for example with a shorter piece of the recording.")
    return ms


CODE = {"type": "code", "key": "text", "label": "Program", "lang": "neuro"}
block("neuron", "Neuron", "Neurons", "One cell, described by its equations", {**CODE, "value": LEAKY}, takes=cell_ports,
      more="A program in Neuro. A signal that arrives acts as a current, and spikes act through a synapse. The wire says how strongly.")(cells_work)
block("network", "Network", "Neurons", "Groups of cells that talk to each other", {**CODE, "value": PAIR}, takes=cell_ports,
      more="A program in Neuro with several groups. Each group has its own input and output. Join two networks in a loop, and they are simulated together.")(cells_work)


def _brain_ports(s: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    return [Port("in", "input", ("signal",))], [Port("out", "activity", ("signal",))]


@block("brain", "Brain", "Neurons", "76 regions. Push one, listen to others",
       choice("state", "State", "rest", (("rest", "Rest"), ("alert", "Alert"), ("sleep", "Deep sleep"), ("seizure", "Seizure"))),
       {"type": "text", "key": "into", "label": "The signal goes into", "value": "left thalamus", "hint": "regions"}, number("gain", "How strongly", 100, 0, 400, least=-10000, most=10000),
       {"type": "text", "key": "listen", "label": "Listen to", "value": "left lateral occipital, left superior frontal", "hint": "regions"}, takes=_brain_ports,
       more="The living brain of NeuroLab: one neural mass (Jansen and Rit) for each region. Its wiring is a sketch, and its regions are averages of millions of cells.")
def brain(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    from ..engine.brains.program import Brain

    made = Brain(s["state"], seed=world.seed)
    try:
        listen = made._where([w for w in _words(s["listen"])])
        into = made._where(_words(s["into"])) if got.get("in") else []
    except (KeyError, ValueError) as error:
        raise FlowError(str(error.args[0])) from None
    if not listen:
        raise FlowError("Say which region to listen to.")
    span = world.duration
    if got.get("in"):
        x = _one_signal(got)
        span = _span(max(x.duration, 100.0))
        level = x.at(np.arange(int(span) + 2, dtype=float), fill=0.0)[0] * s["gain"]

        @made.every(1.0)
        def push() -> None:
            made._own["input"][into] = level[min(int(made.t), len(level) - 1)]
    rec = made.run(_span(max(span, 100.0)), progress=lambda u: world.tell(u, ""))
    trace = rec.traces[0]
    out = Signal(trace.data[listen], trace.dt, "mV", [trace.labels[i] for i in listen])
    return Outcome({"out": out}, f"{len(listen)} of 76 regions, {rec.duration / 1000:g} s", [draw(out, "Activity")], scene=rec)


def _words(text: str) -> List[str]:
    return [w.strip() for w in text.replace(";", ",").split(",") if w.strip()]


# -- from one thing to another ---------------------------------------------------------------------------------------------------------

@block("rate", "Firing rate", "Turn into", "Spikes become a smooth signal",
       number("width", "Smooth over", 20, 1, 200, "ms", least=0.1), choice("each", "Give", "all", (("all", "The average of all"), ("each", "One for each neuron"))),
       takes=[("in", "spikes", ("spikes",), False, True)], gives=[("out", "rate", ("signal",))],
       more="Every spike is spread out as a bell with this width. The result counts in spikes per second.")
def rate(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = _only(got, "in")
    assert isinstance(x, Spikes)
    dt = max(min(s["width"] / 8, 5.0), x.duration / 100_000)
    counts = x.binned(dt) if s["each"] == "each" else x.binned(dt).mean(axis=0, keepdims=True) if x.trains else np.zeros((1, 1))
    reach = int(math.ceil(4 * s["width"] / dt))
    bell = np.exp(-0.5 * (np.arange(-reach, reach + 1) * dt / s["width"]) ** 2)
    bell /= bell.sum()
    n = counts.shape[1]
    size = 1 << int(math.ceil(math.log2(n + 2 * reach + 1)))
    smooth = np.fft.irfft(np.fft.rfft(counts, size, axis=1) * np.fft.rfft(bell, size), size, axis=1)[:, reach:reach + n] * 1000 / dt
    edge = np.convolve(np.ones(n), bell)[reach:reach + n] if n < 200_000 else 1.0        # near the ends a part of the bell is missing
    out = Signal(np.maximum(smooth / edge, 0), dt, "Hz", list(x.names) if s["each"] == "each" else ["rate"])
    return Outcome({"out": out}, f"{_hz(float(out.values.mean()))} per second on average, at most {_hz(float(out.values.max()))}", [draw(out, "Firing rate")])


@block("current", "Synapse", "Turn into", "Spikes become a current",
       number("strength", "Strength", 1, 0, 10, least=-1e6, most=1e6), number("rise", "Rises within", 1, 0, 20, "ms", least=0), number("fade", "Fades within", 5, 1, 200, "ms", least=0.05),
       takes=[("in", "spikes", ("spikes",), False, True)], gives=[("out", "current", ("signal",))], more="Every spike adds the same small bump, and the bumps add up. This is a convolution.")
def current(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = _only(got, "in")
    assert isinstance(x, Spikes)
    dt = max(0.1, x.duration / 200_000)
    counts = x.binned(dt).sum(axis=0) if x.trains else np.zeros(1)
    t = np.arange(int(min(8 * s["fade"] + 8 * s["rise"], x.duration) / dt) + 1) * dt
    bump = np.exp(-t / s["fade"]) - (np.exp(-t / s["rise"]) if s["rise"] > 0.02 and s["rise"] != s["fade"] else 0.0)
    if s["rise"] == s["fade"]:
        bump = t / s["fade"] * np.exp(1 - t / s["fade"])
    bump = bump / (np.abs(bump).max() or 1) * s["strength"]
    size = 1 << int(math.ceil(math.log2(len(counts) + len(bump))))
    y = np.fft.irfft(np.fft.rfft(counts, size) * np.fft.rfft(bump, size), size)[: len(counts)]
    out = Signal(y, dt, "")
    return Outcome({"out": out}, f"{x.count:,} bumps added up", [draw(out, "Current")])


@block("find", "Find spikes", "Turn into", "A signal becomes spike times",
       choice("way", "A spike is where it goes", "up", (("up", "Up through a level"), ("down", "Down through a level"))),
       choice("by", "The level", "auto", (("auto", "Found by itself"), ("size", "A number"), ("noise", "So many times the noise"))), number("level", "Level", -20, -80, 80, when={"by": ["size", "noise"]}), number("dead", "Then nothing for", 1, 0, 20, "ms", least=0),
       takes=[("in", "signal", ("signal",), False, True)], gives=[("spikes", "spikes", ("spikes",))],
       more="Found by itself: halfway between the middle of the signal and its tip. So many times the noise: the noise is measured by the median, so that spikes do not count as noise.")
def find(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = _one_signal(got)
    trains, levels = [], []
    for row in x.values:
        level = s["level"]
        middle = float(np.median(row))
        if s["by"] == "auto":
            level = (middle + float(row.max() if s["way"] == "up" else row.min())) / 2
        elif s["by"] == "noise":
            level = middle + abs(s["level"]) * float(np.median(np.abs(row - middle))) / 0.6745 * (1 if s["way"] == "up" else -1)
        above = row > level if s["way"] == "up" else row < level
        at = np.flatnonzero(above[1:] & ~above[:-1])
        part = (level - row[at]) / np.where(row[at + 1] == row[at], 1, row[at + 1] - row[at])
        times, keep, last = (at + part) * x.dt, [], -np.inf
        for t in times.tolist():
            if t - last >= s["dead"]:
                keep.append(t)
                last = t
        trains.append(np.array(keep))
        levels.append(level)
    out = Spikes(trains, x.duration, list(x.names) if len(trains) > 1 else [])
    show = draw(x, "Signal and level", 1)
    show["marks"] = [{"y": levels[0], "label": "level"}]
    return Outcome({"spikes": out}, _spikes_said(out), [show, raster(out, "Spikes")])


@block("sort", "Sort spikes", "Turn into", "Which neuron fired which spike",
       number("level", "Count as a spike above", 4.5, 3, 8, "× noise", least=2, most=20), takes=[("in", "signal", ("signal",), False, True)], gives=[("spikes", "spikes", ("spikes",))],
       more="For recordings from outside the cells, with at least a few thousand samples per second. It takes some seconds.")
def sort(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    from ..engine.analysis.sorting import sort as work

    x = _one_signal(got)
    if x.rate < 5000:
        raise FlowError(f"This signal has {x.rate:g} samples per second. A spike lasts a millisecond, so sorting needs 5,000 or more.")
    try:
        rec = work(as_recording(x), level=s["level"], progress=lambda u: world.tell(u, ""))
    except ValueError as error:
        raise FlowError(str(error)) from None
    out = Spikes(rec.trains(), x.duration, [rec.label(i) for i in range(rec.units)])
    return Outcome({"spikes": out}, f"{len(out.trains)} neurons found, {out.count:,} spikes", list(rec.meta.get("panels", []))[:6], list(rec.meta.get("summary", []))[:4])


@block("series", "Columns to signal", "Turn into", "A table becomes a signal over time",
       {"type": "text", "key": "columns", "label": "Columns (empty is all)", "value": ""}, number("dt", "Time between two rows", 1, 0.1, 1000, "ms", least=1e-6),
       takes=[("in", "table", ("table",), False, True)], gives=[("out", "signal", ("signal",))])
def series(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = _only(got, "in")
    assert isinstance(x, Table)
    names = _words(s["columns"]) or x.numbers()
    rows = [x[n] for n in names]
    if not rows or any(r.dtype.kind not in "fiu" for r in rows):
        raise FlowError("Choose columns that hold numbers.")
    out = Signal(np.nan_to_num(np.array(rows, dtype=float)), s["dt"], "", names)
    return Outcome({"out": out}, out.said(), [draw(out, "Signal")])


# -- learning ------------------------------------------------------------------------------------------------------------------------------

@block("learn", "Learn", "Learn", "Find the rule from what goes in to what should come out",
       choice("way", "With", "line", (("line", "A straight-line map"), ("network", "A small neural network"))), number("hidden", "Cells in its hidden layer", 24, 2, 128, step=1, least=1, most=512, when={"way": ["network"]}),
       number("back", "Looks back", 100, 0, 1000, "ms", least=0), number("ahead", "Says it ahead by", 0, 0, 500, "ms", least=0), number("width", "In steps of (0 chooses)", 0, 0, 200, "ms", least=0),
       number("part", "Learns from the first", 70, 30, 90, "%", least=20, most=95), {"type": "text", "key": "column", "label": "For a table: the column to learn", "value": ""},
       takes=[Port("from", "from", ANY, True, True), Port("to", "to learn", ("signal",))], gives=[("guess", "guess", ("signal",))],
       more="It learns from the first part and is tested on the rest, which it has never seen. Only that second number counts. A table needs no second wire: say which column to learn.")
def learned(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    sources = got.get("from") or []
    if not sources:
        raise FlowError("Connect what it should learn from.")
    if isinstance(sources[0].value, Table):
        return _learn_table(s, sources[0].value, world)
    if not got.get("to"):
        raise FlowError("Connect to “to learn” the signal that it should be able to say.")
    names = [a.name for a in sources] if len(sources) > 1 else [""]
    done = L.over_time([(n, a.value) for n, a in zip(names, sources)], _one_signal(got, "to"), width=s["width"], back=s["back"], ahead=s["ahead"], way=s["way"], hidden=int(s["hidden"]), part=s["part"],
                       seed=world.seed, tell=lambda u: world.tell(u, ""))
    long, k = done.guess.duration > 20_000, 1000 if done.guess.duration > 20_000 else 1
    t, seen = done.guess.times, done.guess.times >= done.split
    shown = [P.xy("What it had never seen", [P.line("true", t[seen] / k, done.truth.values[0][seen]), P.line("guess", t[seen] / k, done.guess.values[0][seen])], "s" if long else "ms", done.guess.unit)]
    shown.append(P.bars("What it listens to", list(done.weight), [v * 100 for v in done.weight.values()], "% of the weight", note="From the straight-line map."))
    if done.story:
        shown.append(P.xy("While it learned", [P.line("miss on a held-back piece", np.arange(1, len(done.story) + 1), done.story)], "round", "squared miss", log_y=True))
    say = f"Explains {max(done.score, 0) * 100:.0f}% of the part it had not seen"
    notes = []
    if done.line is not None:
        better = done.score - done.line
        notes.append(f"A straight line explains {max(done.line, 0) * 100:.0f}%, so the network {'is worth it' if better > 0.02 else 'adds nothing here' if better > -0.02 else 'does worse: it has more to learn than the data can teach'}.")
    if done.score <= 0:
        notes.append("That is no better than always saying the average. There may be no such rule, or too little data.")
    if len(done.each) > 1:
        notes.append("Each channel: " + ", ".join(f"{n or i + 1} {max(v, 0) * 100:.0f}%" for i, (n, v) in enumerate(zip(done.guess.names, done.each))) + ".")
    return Outcome({"guess": done.guess}, say, shown, notes)


def _learn_table(s: Mapping[str, Any], x: Table, world: World) -> Outcome:
    column = s["column"].strip()
    if not column:
        raise FlowError(f"Say which column to learn. There are: {', '.join(list(x.columns)[:12])}")
    done = L.from_table(x, column, way=s["way"], hidden=int(s["hidden"]), seed=world.seed)
    listens = P.bars("What it listens to", list(done.weight), [v * 100 for v in done.weight.values()], "% of the weight")
    notes = ["Every row was guessed by a rule that had not seen it (five parts, each left out once)."]
    if done.kinds:
        grid = P.heat("Guessed for each true kind", done.grid, "guessed", "true", "%", x_names=done.kinds, y_names=done.kinds, limits=(0, 100))
        return Outcome({}, f"{done.score * 100:.0f}% right. Always saying the most common one gives {done.chance * 100:.0f}%", [grid, listens], notes)
    low, high = float(min(done.truth.min(), done.guess.min())), float(max(done.truth.max(), done.guess.max()))
    show = P.xy("True and guessed", [P.line("perfect", [low, high], [low, high], style="dash"), P.line("rows", done.truth, done.guess, style="dots")], f"true {column}", "guessed")
    return Outcome({}, f"Explains {max(done.score, 0) * 100:.0f}% of {column}", [show, listens], notes)


# -- looking ----------------------------------------------------------------------------------------------------------------------------------

@block("chart", "Chart", "Look", "Several things in one picture", choice("way", "Draw", "over", (("over", "Over each other"), ("under", "Under each other"))),
       number("start", "From", 0, 0, 10000, "ms", least=0), number("length", "Length (0 is all)", 0, 0, 10000, "ms", least=0), takes=[Port("in", "anything", ANY, True, True)])
def chart(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    things = got.get("in") or []
    if not things:
        raise FlowError("Connect what you want to see.")
    a, b = s["start"], s["start"] + s["length"] if s["length"] else np.inf
    rows: Dict[str, List[Dict[str, Any]]] = {}
    shown: List[Dict[str, Any]] = []
    for n, one in enumerate(things):
        v = one.value
        if isinstance(v, Signal):
            t = v.times
            use = (t >= a) & (t < b)
            if not use.any():
                continue
            for i in range(min(6, len(v.values))):
                name = one.name if len(v.values) == 1 else f"{one.name} {v.names[i]}".strip()
                rows.setdefault(v.unit if s["way"] == "over" else f"{n}", []).append({**P.line(name, t[use], v.values[i][use]), "unit": v.unit})
        elif isinstance(v, Spikes):
            shown.append(raster(Spikes([q[(q >= a) & (q < b)] for q in v.trains], min(v.duration, b), v.names), one.name))
        else:
            shown.append(draw(v, one.name))
    panels = [P.xy("Signals" if s["way"] == "over" else r[0]["name"], [{k: q for k, q in line.items() if k != "unit"} for line in r], "ms", r[0]["unit"]) for r in rows.values()]
    if not panels and not shown:
        raise FlowError("There is nothing in this stretch of time.")
    names = [one.name for one in things]
    return Outcome({}, names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if len(names) < 5 else f"{len(names)} of them", [*panels, *shown])


@block("spectrum", "Rhythms", "Look", "How strong every rhythm is", number("low", "From", 1, 0, 100, "Hz", least=0), number("high", "To", 100, 5, 1000, "Hz", least=0.01),
       takes=[("in", "signal", ("signal",), False, True)], gives=[("table", "spectrum", ("table",))], more="Welch's method: the signal is cut into overlapping stretches, and their spectra are averaged.")
def spectrum(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    from ..engine.analysis.measure import spectrum as work

    x = _one_signal(got)
    lines, best, outs = [], None, {}
    for i in range(min(6, len(x.values))):
        f, p = work(x.values[i], x.dt)
        use = (f >= max(s["low"], 1e-9)) & (f <= min(s["high"], x.rate / 2))
        if use.sum() < 3:
            raise FlowError("The signal is too short to tell these rhythms apart. Take a longer piece.")
        lines.append(P.line(x.names[i], f[use], p[use]))
        outs.setdefault("Hz", f[use])
        outs[x.names[i] or "power"] = p[use]
        if best is None or p[use].max() > best[1]:
            best = (float(f[use][p[use].argmax()]), float(p[use].max()))
    assert best is not None
    return Outcome({"table": Table(outs)}, f"Strongest at {best[0]:.3g} Hz", [P.xy("How strong every rhythm is", lines, "Hz", f"{x.unit or '1'}²/Hz")])


@block("compare", "Compare", "Look", "How alike two things are", number("window", "Spikes agree within", 4, 0.5, 50, "ms", least=0.01),
       takes=[Port("a", "one", ("signal", "spikes"), need=True), Port("b", "other", ("signal", "spikes"), need=True)],
       more="Signals: how much they go up and down together, at the best shift. Spikes: the coincidence factor of Kistler, Gerstner and van Hemmen (1997). 1 is a perfect match, and 0 is what chance gives.")
def compare(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    a, b = _only(got, "a"), _only(got, "b")
    names = (got["a"][0].name, got["b"][0].name)
    if a.kind != b.kind:
        raise FlowError("Two signals can be compared, or two sets of spikes, but not one with the other. Turn the spikes into a firing rate first.")
    if isinstance(a, Spikes) and isinstance(b, Spikes):
        x, y = np.sort(np.concatenate(a.trains or [np.empty(0)])), np.sort(np.concatenate(b.trains or [np.empty(0)]))
        if not len(x) or not len(y):
            raise FlowError("One of the two has no spikes.")
        d, span = s["window"], min(a.duration, b.duration)
        used, hits = np.zeros(len(y), dtype=bool), 0
        for t in x.tolist():
            i, j = np.searchsorted(y, [t - d, t + d])
            free = [k for k in range(i, j) if not used[k]]
            if free:
                used[min(free, key=lambda k: abs(y[k] - t))] = True
                hits += 1
        r = len(y) / span
        expected, scale = 2 * r * d * len(x), 1 - 2 * r * d
        if scale <= 0.05:
            raise FlowError("The window is as long as the time between two spikes, so everything would agree. Make it shorter.")
        factor = (hits - expected) / (0.5 * (len(x) + len(y))) / scale
        return Outcome({}, f"Match {factor:.2f}: {hits} of {len(x)} and {len(y)} spikes agree", [raster(Spikes([x, y], span, [names[0], names[1]]), "The two")])
    assert isinstance(a, Signal) and isinstance(b, Signal)
    dt, span = max(a.dt, b.dt), min(a.duration, b.duration)
    t = np.arange(max(2, int(span / dt))) * dt
    x, y = a.at(t)[0], b.at(t)[0]
    if x.std() == 0 or y.std() == 0:
        raise FlowError("One of the two is flat, so there is nothing to compare.")
    r = float(np.corrcoef(x, y)[0, 1])
    u, v = (x - x.mean()) / x.std(), (y - y.mean()) / y.std()
    n = 1 << int(math.ceil(math.log2(2 * len(t))))
    cross = np.fft.irfft(np.fft.rfft(v, n) * np.conj(np.fft.rfft(u, n)), n) / len(t)
    reach = min(len(t) // 4, int(2000 / dt))
    cross = np.concatenate([cross[-reach:], cross[: reach + 1]]) if reach else cross[:1]
    lag = float((int(cross.argmax()) - reach) * dt)
    said = f"Correlation {r:.2f}" + (f", and {cross.max():.2f} if {names[1]} is shifted by {abs(lag):.3g} ms {'back' if lag > 0 else 'forward'}" if abs(lag) >= dt and cross.max() > r + 0.02 else "")
    miss = f"They differ by {np.sqrt(((x - y) ** 2).mean()):.3g} {a.unit} on average." if a.unit == b.unit else ""
    return Outcome({}, said, [P.xy("The two", [P.line(names[0], t, x), P.line(names[1], t, y)], "ms", a.unit if a.unit == b.unit else ""),
                              P.xy("At every shift", [P.line("", (np.arange(len(cross)) - reach) * dt, cross)], f"{names[1]} comes later by (ms)", "correlation")], [miss] if miss else [])


@block("note", "Note", "Look", "Words on the canvas", {"type": "text", "key": "text", "label": "Text", "value": "", "long": True})
def note(s: Mapping[str, Any], got: Any, world: World) -> Outcome:
    return Outcome()
