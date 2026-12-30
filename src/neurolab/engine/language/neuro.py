"""Neuro: a small language in which equations become neurons, and neurons become networks.

    neuron leaky
      v' = (rest - v + R*I) / tau        # how the voltage changes, per ms
      rest = -65, R = 10, tau = 10 ms
      fire when v > -50, then v = rest

    cell A, B                            # two neurons of the kind described last
    cell leaky crowd[80]                 # the same with its kind, and eighty of them
    A -> B  strength 2  delay 3 ms       # A excites B
    B -| A  strength 1                   # B holds A back
    push A with 2 from 50 to 300 ms
    run 500 ms

    cell leaky N from feeding            # a neuron for every one in a wiring diagram
    N -> N wired  strength 0.3 mV        # joined as in the diagram, for each synapse
    A -- B  strength 0.5                 # a gap junction: current flows both ways
    push N[MN9] with 2                   # some neurons of a group, by name or number

A program says what there is, not what to do step by step, so the order of the
lines does not matter. It is turned into the same description as a network file
(see :mod:`circuit`), so everything that works on networks works on it, and the
same program runs in the terminal, in a script and live in the Studio.

Every mistake is reported with its line and a suggestion. Formulas pass the
checks of :mod:`formula`: a program from somebody else can compute, and do
nothing more.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..networks import circuit as C
from .custom import CustomModel, from_text
from .formula import CONSTANTS, FUNCTIONS, TAKEN, Formula, FormulaError, closest, read
from .grammar import ALSO, NAME, NUMBER, UNITS, Grammar, NeuroError
from .grammar import bare as _bare
from .grammar import pieces as _pieces
from .library import as_equations, find_model, is_known, key_of
from ..neurons.morph import GROWN

LARGEST = 100_000
CONDUCTANCE = ("nS", "uS", "mS", "mS/cm2", "S/cm2")
WORDS = ("neuron", "push", "rain", "source", "run", "seed", "step", "watch", "title", "with", "from", "to", "fire", "then", "pause", "start", "noise",
         "shape", "scatter", "again", "all", "at", "on", "for", "every", "strength", "delay", "chance")


@dataclass
class Quantity:
    value: float
    unit: str = ""
    spread: float = 0.0


@dataclass
class Program:
    """What a program says, ready to run."""

    text: str
    name: str
    data: Dict[str, Any]                               # the description before the engine completes it
    spec: Dict[str, Any]                               # and after
    lines: Dict[str, int] = field(default_factory=dict)       # where each neuron, connection and input is written
    shapes: Dict[str, str] = field(default_factory=dict)      # the shape a group is drawn with
    watch: List[str] = field(default_factory=list)
    equations: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    numbers: List[Dict[str, Any]] = field(default_factory=list)
    seed: int = 1
    origin: Dict[str, Dict[str, Any]] = field(default_factory=dict)       # groups that come from a wiring diagram: which one, and which of its neurons

    def run(self, duration: Optional[float] = None, seed: Optional[int] = None, progress: Any = None) -> Any:
        rec = C.simulate_circuit(self.spec, duration=duration, seed=self.seed if seed is None else seed, progress=progress)
        rec.meta["program"] = self.text
        return rec

    def told(self) -> Dict[str, Any]:
        """Everything a page needs to show the program."""
        return {"name": self.name, "spec": self.spec, "lines": self.lines, "shapes": self.shapes, "watch": self.watch, "equations": self.equations,
                "numbers": self.numbers, "seed": self.seed, "origin": self.origin}


def quantity(text: str, line: int, what: str = "") -> Quantity:
    """``10``, ``10 ms``, ``3 +- 0.4 nS`` or ``10%``."""
    m = re.fullmatch(rf"\s*({NUMBER})\s*(?:(?:±|\+-|\+/-)\s*({NUMBER}))?\s*([^\s\d].*)?\s*", text)
    if not m:
        raise NeuroError(line, f"{what or 'this'} should be a number, not '{text.strip()}'", text.strip())
    unit = (m.group(3) or "").strip()
    unit = ALSO.get(unit, unit).replace("µ", "u").replace("²", "2").replace("^2", "2")
    if unit and unit not in UNITS:
        raise NeuroError(line, f"I do not know the unit '{unit}'.{closest(unit, UNITS)}", unit)
    scale = UNITS.get(unit, 1)
    label = {"s": "ms", "us": "ms", "V": "mV", "kHz": "Hz", "%": ""}.get(unit, unit)
    return Quantity(float(m.group(1)) * scale, label, abs(float(m.group(2))) * scale if m.group(2) else 0.0)


def _names_in(text: str) -> List[str]:
    return [w for w in re.split(r"[,\s]+|\band\b", text.strip()) if w]


class _Neuron:
    """One ``neuron`` block while it is read."""

    def __init__(self, name: str, line: int, like: str = ""):
        self.name, self.line, self.like = name, line, like
        self.rates: List[Tuple[str, str, int]] = []
        self.helpers: List[Tuple[str, str, int]] = []
        self.params: Dict[str, Tuple[Quantity, int]] = {}
        self.fire: Optional[Tuple[str, int]] = None
        self.again: Optional[Tuple[str, int]] = None
        self.steps: List[Tuple[str, int]] = []
        self.pause: Optional[Tuple[str, int]] = None
        self.begin: List[Tuple[str, str, int]] = []
        self.group: Dict[str, Any] = {}
        self.shape = ""


class _Reader:
    def __init__(self, text: str, name: str, folder: Optional[Path]):
        self.text, self.name, self.folder = text, name, folder
        self.neurons: Dict[str, _Neuron] = {}
        self.models: Dict[str, str] = {}
        self.data: Dict[str, Any] = {"name": name, "groups": {}, "inputs": {}, "background": {}, "synapses": {}, "stimuli": {}, "neurons": {}}
        self.lines: Dict[str, int] = {}
        self.shapes: Dict[str, str] = {}
        self.kind_of: Dict[str, str] = {}               # group -> the neuron it is made of
        self.watch: List[Tuple[str, int]] = []
        self.numbers: List[Dict[str, Any]] = []
        self.seed = 1
        self.grammar = Grammar()
        self.origin: Dict[str, Tuple[str, Any, np.ndarray]] = {}   # group -> the wiring diagram it comes from, and which of its neurons
        self.rows: List[str] = text.replace("\r\n", "\n").replace("\t", "    ").split("\n")

    # -- lines and blocks --------------------------------------------------------------------------------

    def read(self) -> Program:
        if len(self.text) > LARGEST:
            raise NeuroError(1, "this program is too long")
        later: List[Tuple[str, int]] = []
        block: Optional[_Neuron] = None
        lines = self.grammar.unfold(self.rows)
        for name, number in self.grammar.where.items():
            self._number(number, self.grammar.values[name], "", name)
        for line, number in lines:
            inside = line[0] == " "
            said = line.strip() if inside else self._filled(line)
            head = re.fullmatch(rf"neuron\s+({NAME})\s*(?:like\s+([\w.:-]+))?\s*(:.*)?", said)
            if head and not inside:
                name = head.group(1)
                if name in ("v", "I"):
                    raise NeuroError(number, f"'{name}' has a meaning inside every neuron, so call this kind something else", name)
                self._fresh(name, number)
                block = self.neurons[name] = _Neuron(name, number, head.group(2) or "")
                if head.group(3) and head.group(3)[1:].strip():
                    self._inside(block, head.group(3)[1:].strip(), number)
                continue
            if said.startswith("neuron") and not head:
                raise NeuroError(number, "a neuron needs a name, such as: neuron cell", said)
            if inside:
                if block is None:
                    raise NeuroError(number, "this line is indented, but it does not belong to a neuron. Start it at the left edge", said)
                self._inside(block, said, number)
            else:
                later.append((said, number))
        for neuron in self.neurons.values():
            self._finish(neuron)
        # First everything that makes neurons, then what joins and drives them: the order in the text is free.
        rest = [item for item in later if not self._makes_cells(*item)]
        if not self.data["groups"]:
            if not self.neurons:
                raise NeuroError(0, "There is no neuron yet. Start with: neuron cell")
            only = list(self.neurons)[-1]            # a definition alone is one neuron of its kind
            self._make(only, f"{only}_1" if only in self.data["groups"] else "A", 1, {}, self.neurons[only].line)
        for said, number in rest:
            self._statement(said, number)
        if "time" not in self.data:
            self.data["time"] = 500.0
        return self._program()

    def _filled(self, said: str) -> str:
        """A line with the values that stand at the left edge put in: ``cell E[size]``."""
        values = self.grammar.values
        if not values:
            return said
        return re.sub(rf"\b(?:{'|'.join(values)})\b(?!\s*=)", lambda m: values[m.group(0)], said)

    def _fresh(self, name: str, line: int) -> None:
        if name in WORDS or name in TAKEN:
            raise NeuroError(line, f"'{name}' has a meaning of its own here, so it cannot be a name", name)
        for where in (self.neurons, self.data["groups"], self.data["inputs"], self.grammar.values):
            if name in where:
                raise NeuroError(line, f"there is already something called '{name}'", name)

    # -- inside a neuron -----------------------------------------------------------------------------------

    def _inside(self, n: _Neuron, said: str, line: int) -> None:
        low = said.lower()
        if re.match(r"fires?\b", low):
            m = re.fullmatch(r"fires?\s+(?:when|if|at)\s+(.+?)(?:\s*,?\s*\bthen\b\s*(.+))?", said, re.I)
            if not m:
                raise NeuroError(line, "say when it fires, such as: fire when v > -50, then v = -65", said)
            rule = m.group(1).rstrip(" ,")
            rule = _bare(rule)
            n.fire = (rule if re.search(r"[<>]", rule) else f"v > {rule}", line)
            for step in _pieces(m.group(2) or ""):
                self._step(n, step, line)
            return
        if low.startswith("then "):
            for step in _pieces(said[5:]):
                self._step(n, step, line)
            return
        if low.startswith("again "):
            m = re.fullmatch(r"again\s+(?:when|if)\s+(.+)", said, re.I)
            if not m:
                raise NeuroError(line, "say when it is ready again, such as: again when v < -30", said)
            n.again = (_bare(m.group(1)), line)
            return
        begins = low.startswith("start ")               # "start v = -65, u = -13" says where both begin
        for k, part in enumerate(_pieces(said)):
            self._part(n, f"start {part}" if begins and k and not part.startswith("start ") else part, line)

    def _step(self, n: _Neuron, step: str, line: int) -> None:
        m = re.fullmatch(r"pause\s+(?:for\s+)?(.+)", step)
        if m:
            n.pause = (self._deaf(n, m.group(1)), line)
            return
        if not re.fullmatch(rf"{NAME}\s*(?:[+\-*/]?=)\s*.+", step):
            raise NeuroError(line, f"after 'then' comes a change, such as v = -65 or w += 2, not '{step}'", step)
        n.steps.append((_bare(step), line))

    @staticmethod
    def _deaf(n: _Neuron, said: str) -> str:
        """``pause 2 ms deaf``: what arrives in the pause is lost."""
        plain = re.sub(r"\s+deaf$", "", said)
        if plain != said:
            n.group["deaf"] = True
        return plain

    def _part(self, n: _Neuron, part: str, line: int) -> None:
        m = re.fullmatch(rf"({NAME})\s*'\s*=\s*(.+)", part) or re.fullmatch(rf"d({NAME})\s*/\s*dt\s*=\s*(.+)", part)
        if m:
            if any(m.group(1) == r[0] for r in n.rates):
                raise NeuroError(line, f"{m.group(1)}' is already given above", part)
            n.rates.append((m.group(1), _bare(m.group(2)), line))
            return
        m = re.fullmatch(rf"start\s+(?:at\s+)?({NAME})\s*=\s*(.+)", part)
        if m:
            n.begin.append((m.group(1), m.group(2), line))
            return
        m = re.fullmatch(r"(pause|noise|scatter|shape)\s+(?:for\s+|of\s+)?(.+)", part)
        if m:
            word, rest = m.groups()
            if word == "pause":
                n.pause = (self._deaf(n, rest), line)
            elif word == "shape":
                n.shape = self._shape(rest, line)
            else:
                n.group[word] = quantity(rest, line, word).value
                self._number(line, rest, f"*{n.name}.{word}" if word == "noise" else "")
            return
        m = re.fullmatch(rf"({NAME})\s*=\s*(.+)", part)
        if not m:
            hint = " An equation is written with a prime: v' = ..." if re.match(rf"{NAME}\s*=?=", part) else ""
            raise NeuroError(line, f"I cannot read '{part}'.{hint or ' Inside a neuron come equations, values, and when it fires.'}", part)
        key, said = m.groups()
        if key in n.params or any(key == h[0] for h in n.helpers):
            raise NeuroError(line, f"{key} already has a value", part)
        if key in TAKEN:
            raise NeuroError(line, f"'{key}' has a meaning of its own, so it cannot be a name", key)
        if re.match(rf"\s*{NUMBER}\s*(?:(?:±|\+-|\+/-).*|[A-Za-zµMG%].*)?$", said) and not re.search(r"[*(^]|/(?!cm|-)", said):
            n.params[key] = (quantity(said, line, key), line)
            self._number(line, said, f"*{n.name}.{key}", key)
        else:
            n.helpers.append((key, _bare(said), line))

    def _shape(self, text: str, line: int) -> str:
        wanted = text.strip().lower().replace("_", " ").replace("-", " ")
        if wanted not in GROWN:
            raise NeuroError(line, f"I cannot draw the shape '{text.strip()}'.{closest(wanted, GROWN)} There is: {', '.join(GROWN)}", text.strip())
        return wanted

    def _number(self, line: int, said: str, path: str, name: str = "", factor: float = 1.0) -> None:
        """Remember where a number stands, so that it can be dragged."""
        m = re.search(NUMBER, said)
        raw = self.rows[line - 1]
        begin = -1
        for at in re.finditer(re.escape(said.strip()), raw):
            if not name or re.search(rf"\b{re.escape(name)}\s*=\s*$", raw[: at.start()]) or name in WORDS:
                begin = at.start()
                break
        if m and begin >= 0:
            a = raw.index(m.group(0), begin)
            unit = said[m.end():].strip()
            scale = UNITS.get(ALSO.get(unit, unit), 1)
            self.numbers.append({"line": line, "from": a, "to": a + len(m.group(0)), "value": float(m.group(0)), "path": path, "factor": factor * scale})

    def _formula(self, text: str, line: int, known: Sequence[str]) -> Formula:
        try:
            f = read(self.grammar.plain(text))
        except FormulaError as error:
            raise NeuroError(line, _lower(str(error)), text) from None
        for name in sorted(f.names):
            if name not in known:
                hint = closest(name, [*known, *FUNCTIONS])
                raise NeuroError(line, f"I do not know '{name}'.{hint or f' Give it a value, such as: {name} = 1'}", name)
        return f

    def _finish(self, n: _Neuron) -> None:
        if n.like:
            self._like(n)
            return
        if not n.rates and any(h[0] == "v" for h in n.helpers):
            _, said, line = next(h for h in n.helpers if h[0] == "v")
            raise NeuroError(line, f"v = ... would fix the voltage. To say how it changes, write it with a prime: v' = {said}", "v =")
        if not n.rates:
            raise NeuroError(n.line, f"'{n.name}' has no equation yet. Try: v' = (-65 - v + 10*I) / 10", n.name)
        states = [r[0] for r in n.rates]
        lone = next((h for h in n.helpers if h[0] == "v"), None)
        if lone:
            raise NeuroError(lone[2], f"v = ... would fix the voltage. To say how it changes, write it with a prime: v' = {lone[1]}", "v =")
        if "v" not in states:
            raise NeuroError(n.rates[0][2], "one equation has to be v', because v is the voltage that other neurons feel", n.rates[0][0])
        for key, (_, line) in n.params.items():
            if key in states:
                raise NeuroError(line, f"{key} has an equation, so it cannot also be fixed. For where it begins, write: start {key} = ...", key)
        params = dict(n.params)
        params.setdefault("I", (Quantity(0.0), n.line))
        order = [h[0] for h in n.helpers]
        everything = " ".join([*[r[1] for r in n.rates], *[h[1] for h in n.helpers], *[s[0] for s in n.steps], *[x[0] for x in (n.fire, n.again, n.pause) if x], *[b[1] for b in n.begin]])
        for key, said in self.grammar.values.items():       # a value from the left edge that this neuron uses and does not set itself
            if key not in params and key not in states and key not in order and re.search(rf"\b{re.escape(key)}\b", everything):
                params[key] = (quantity(said, self.grammar.where[key], key), self.grammar.where[key])
                n.params[key] = params[key]
        known = [*states, *params, *order, *CONSTANTS]
        used = set().union(*[self._formula(said, line, known).names for _, said, line in [*n.rates, *n.helpers]])
        if "I" not in used:
            raise NeuroError(next(r[2] for r in n.rates if r[0] == "v"), "v' never uses I, the current that arrives, so nothing could ever push this neuron. Add + I", "v'")
        plain = self.grammar.plain
        data: Dict[str, Any] = {"name": n.name, "equations": "\n".join([f"d{k}/dt = {_one(plain(f))}" for k, f, _ in n.rates] + [f"{k} = {_one(plain(f))}" for k, f, _ in self._sorted(n.helpers)])}
        if n.fire:
            self._formula(n.fire[0], n.fire[1], known)
            if not re.match(r"^\s*v\s*>=?\s*[^<>=]+$", n.fire[0]):
                raise NeuroError(n.fire[1], "a neuron fires when its voltage passes a level, so write it as v > something", n.fire[0])
            data["threshold"] = plain(n.fire[0])
        elif n.steps:
            raise NeuroError(n.steps[0][1], "this says what happens after a spike, but not when it fires. Add: fire when v > -50", n.steps[0][0])
        if n.steps:
            for step, line in n.steps:
                key, op, said = re.fullmatch(rf"({NAME})\s*([+\-*/]?=)\s*(.+)", step).groups()   # type: ignore[union-attr]
                if key not in states:
                    raise NeuroError(line, f"only something with an equation can change after a spike, and '{key}' has none.{closest(key, states)}", key)
                self._formula(said, line, known)
            data["reset"] = "\n".join(_one(re.sub(r"^(\s*\w+\s*[-+*/]?=\s*)(.+)$", lambda m: m.group(1) + plain(m.group(2)), s)) for s, _ in n.steps)
        if n.again:
            self._formula(n.again[0], n.again[1], known)
            data["rearm"] = plain(n.again[0])
        if n.pause:
            said, line = n.pause
            data["refractory"] = str(quantity(said, line, "pause").value) if re.match(rf"\s*{NUMBER}", said) else said
            if not n.steps:
                raise NeuroError(line, "a pause comes after a spike that resets the neuron. Add: fire when v > -50, then v = -65", said)
            if not re.match(rf"\s*{NUMBER}", said):
                self._formula(said, line, list(params))
        begin = {}
        for key, said, line in n.begin:
            if key not in states:
                raise NeuroError(line, f"'{key}' has no equation, so it does not start anywhere.{closest(key, states)}", key)
            q = re.fullmatch(rf"\s*({NUMBER})\s*([A-Za-zµ]+)?\s*", said)
            begin[key] = quantity(said, line).value if q else _one(plain(said))
            if not q:
                self._formula(said, line, list(params))
        if "v" not in begin:
            begin["v"] = self._resting(n, params)
        data["start"] = {k: v if isinstance(v, str) else repr(float(v)) for k, v in begin.items()}
        level = self._level(n, params)
        volts = [float(begin["v"])] if not isinstance(begin["v"], str) else []
        volts += [q.value for k, (q, _) in params.items() if q.unit == "mV" and abs(q.value) <= 200] + ([level] if level is not None else [])
        low, high = min([-80.0, *[v - 5 for v in volts]]) if volts and min(volts) < -20 else min([-1.0, *volts]), max([*volts, -40.0 if volts and min(volts) < -20 else 1.0])
        data["range"] = [low, high + max(10.0 if low < -20 else 0.5, 0.25 * (high - low))]
        data["parameters"] = {k: {"value": q.value, "unit": q.unit, **_range(q.value)} for k, (q, _) in params.items()}
        unit = params["I"][0].unit
        if unit:
            data["current_unit"] = unit
        text = _toml(data)
        try:
            model = from_text(text, n.name)
        except (ValueError, FormulaError) as error:
            raise NeuroError(n.line, _lower(re.sub(rf"^{re.escape(n.name)}[^:]*:\s*", "", str(error))), n.name) from None
        if _is_calm(model):
            # Straight-line equations are followed as well by half the work: steps of 0.1 ms, each with two looks.
            text = _toml({**data, "dt": 0.1, "method": "rk2"})
            model = from_text(text, n.name)
        self.data["neurons"][n.name] = text
        self.models[n.name] = n.name
        n.model = model                                                     # type: ignore[attr-defined]

    def _sorted(self, helpers: Sequence[Tuple[str, str, int]]) -> List[Tuple[str, str, int]]:
        """Lines so that each comes after the ones it needs. Their order in the text is free."""
        left, out = list(helpers), []
        while left:
            waits = {h[0] for h in left}
            ready = [h for h in left if not read(self.grammar.plain(h[1])).names & waits]
            if not ready:
                raise NeuroError(left[0][2], f"{left[0][0]} needs itself to be calculated. Give it a rate instead: {left[0][0]}' = ...", left[0][0])
            out += ready
            left = [h for h in left if h not in ready]
        return out

    def _like(self, n: _Neuron) -> None:
        base, preset = self._base(n.like, n.line)
        if n.rates or n.helpers or n.fire or n.steps:
            raise NeuroError(n.line, f"'{n.name}' is like {n.like}, so it already has equations. Change its values only, or leave 'like' out", n.name)
        cell = find_model(base)
        for key, (_, line) in n.params.items():
            try:
                cell.param(key)
            except KeyError as error:
                raise NeuroError(line, str(error.args[0]), key) from None
        self.models[n.name] = base
        n.preset = preset                                                   # type: ignore[attr-defined]

    def _base(self, name: str, line: int) -> Tuple[str, str]:
        base, _, preset = name.partition(":")
        if not is_known(base):
            from .library import names

            raise NeuroError(line, f"there is no neuron '{base}' in the library.{closest(base, names())} There is: {', '.join(names())}", base)
        if preset:
            try:
                find_model(base).preset(preset)
            except KeyError as error:
                raise NeuroError(line, str(error.args[0]), preset) from None
        return key_of(base), preset

    def _level(self, n: _Neuron, params: Mapping[str, Tuple[Quantity, int]]) -> Optional[float]:
        if not n.fire:
            return None
        said = re.sub(r"^\s*v\s*>=?\s*", "", n.fire[0])
        return _worth(said, params)

    def _resting(self, n: _Neuron, params: Mapping[str, Tuple[Quantity, int]]) -> Any:
        """Where v begins when nobody says so: at the value it returns to, or at something called rest."""
        for key in ("rest", "E_L", "E_rest", "v_rest", "EL", "vr", "v_r"):
            if key in params:
                return key
        for step, _ in n.steps:
            m = re.fullmatch(r"v\s*=\s*(.+)", step)
            if m and _worth(m.group(1), params) is not None:
                return float(_worth(m.group(1), params))                    # type: ignore[arg-type]
        return -65.0

    # -- outside ------------------------------------------------------------------------------------------

    def _makes_cells(self, said: str, line: int) -> bool:
        m = re.fullmatch(r"source\s+(.+?)\s+at\s+(.+)", said)
        if m:
            for name, count in self._crowd(m.group(1), line):
                self._fresh(name, line)
                self.data["inputs"][name] = {"count": count, "rate": quantity(m.group(2), line, "the rate").value}
                self.lines[name] = line
                self._number(line, m.group(2), f"{name}.rate")
            return True
        origin = None
        m = re.match(rf"(cells?\s+(?:[\w:-]+\s+)?{NAME})\s+from\s+([\w.-]+)\s*(\[[^\]]*\])?(.*)$", said)
        if m and not re.search(r"->|-\||<->|--", said):
            origin, said = (m.group(2), (m.group(3) or "")[1:-1].strip()), m.group(1) + m.group(4)
        # "cell A, B" makes neurons of the kind that was described last, "cell quick A" names the kind.
        m = re.fullmatch(r"cells?\s+(.+)", said)
        if m and not re.match(r"cells?\b", next(iter([k for k in self.neurons if k in ("cell", "cells")]), "")) and not re.search(r"->|-\||<->|--", said):
            first = re.match(rf"([\w-]+(?::[\w-]+)?)\s+(?!with\b|shape\b|x\b){NAME}", m.group(1))
            if first and (first.group(1) in self.neurons or is_known(first.group(1).partition(":")[0])):
                said = m.group(1)
            else:
                above = [n.name for n in self.neurons.values() if n.line < line] or list(self.neurons)
                if not above:
                    raise NeuroError(line, "say first what kind of neuron it is, with: neuron leaky. Or take a known one: cell adex A", said)
                said = f"{above[-1]} {m.group(1)}"
        m = re.fullmatch(rf"([\w-]+(?::[\w-]+)?)\s+({NAME}\s*(?:\[|,|$|\bx\b|\bwith\b|\bshape\b).*)", said)
        if not m or m.group(1) in WORDS or re.search(r"->|-\||<->|--", said):
            if origin:
                raise NeuroError(line, "write it as: cell leaky N from worm. The kind of neuron comes first, then a name", said)
            return False
        kind, rest = m.groups()
        if kind not in self.neurons and not is_known(kind.partition(":")[0]):
            if re.fullmatch(NAME, kind):
                from .library import names

                hint = closest(kind, ["cell", *WORDS[:9], *self.neurons, *names()])
                raise NeuroError(line, f"I do not know '{kind}'.{hint or f' Describe it first with: neuron {kind}'}", kind)
            return False
        shape = re.search(r"\bshape\s+([\w -]+?)\s*$", rest)
        if shape:
            rest = rest[: shape.start()].rstrip(" ,")
        who, _, given = rest.partition(" with ")
        values: Dict[str, Tuple[Quantity, str]] = {}
        for part in _pieces(given):
            q = re.fullmatch(rf"({NAME})\s*=?\s*(.+)", part)
            if not q:
                raise NeuroError(line, f"after 'with' come values, such as: with R = 12. I cannot read '{part}'", part)
            values[q.group(1)] = (quantity(q.group(2), line, q.group(1)), q.group(2))
        for name, count in self._crowd(who, line):
            self._fresh(name, line)
            if origin:
                count = self._from_diagram(name, *origin, line)
            self._make(kind, name, count, values, line)
            if origin:
                _, c, those = self.origin[name]
                row = self.data["groups"][name]
                row["names"], row["scatter"] = _different(c.names(those)), 0.0
                if c.place is not None and np.isfinite(c.place[those]).all():
                    row["places"] = np.round(c.place[those].astype(float), 2).tolist()
            if shape:
                self.shapes[name] = self._shape(shape.group(1), line)
        return True

    def _from_diagram(self, name: str, diagram: str, which: str, line: int) -> int:
        """Open a wiring diagram and take its neurons, or some of them."""
        from ..connectomes.shelf import open_connectome

        places = [p for p in (self.folder, self.folder.parent if self.folder else None) if p]
        c, trouble = None, ""
        for place in [*places, None]:
            try:
                c = open_connectome(diagram, place)
                break
            except LookupError as error:
                trouble = trouble or str(error.args[0])
            except (ValueError, OSError) as error:
                raise NeuroError(line, _lower(str(error)), diagram) from None
        if c is None:
            raise NeuroError(line, _lower(trouble), diagram)
        try:
            those = c.find(which) if which else np.arange(len(c))
        except KeyError as error:
            raise NeuroError(line, _lower(str(error.args[0])), which) from None
        if those.size > 20_000:
            raise NeuroError(line, f"that is {those.size:,} neurons, and a program can have 20,000. Cut out a circuit first, such as: "
                                   f'lab connectome edit {diagram} "around {next(iter(c.sets), "NAME")}, 2 steps, at least 5" --to circuit', diagram)
        self.origin[name] = (diagram, c, those)
        return int(those.size)

    def _crowd(self, text: str, line: int) -> List[Tuple[str, int]]:
        out = []
        for part in _pieces(text):
            m = re.fullmatch(rf"({NAME})\s*(?:\[\s*(\d+)\s*\]|x\s*(\d+))?", part)
            if not m:
                raise NeuroError(line, f"'{part}' is not a name. One neuron is written A, eighty are written E[80]", part)
            count = int(m.group(2) or m.group(3) or 1)
            if not 1 <= count <= 20_000:
                raise NeuroError(line, "a group can have 1 to 20,000 neurons", part)
            out.append((m.group(1), count))
        return out

    def _make(self, kind: str, name: str, count: int, values: Mapping[str, Tuple[Quantity, str]], line: int) -> None:
        n = self.neurons.get(kind)
        params: Dict[str, float] = {}
        spread: Dict[str, float] = {}
        preset = ""
        if n is not None:
            model, preset = self.models[kind], getattr(n, "preset", "")
            for key, (q, _) in n.params.items():
                params[key] = q.value
                if q.spread:
                    spread[key] = q.spread
        else:
            model, preset = self._base(kind, line)
        cell = getattr(n, "model", None) or find_model(model)
        for key, (q, said) in values.items():
            try:
                cell.param(key)
            except KeyError:
                raise NeuroError(line, f"'{kind}' has no value called '{key}'.{closest(key, [p.name for p in cell.params])}", key) from None
            params[key] = q.value
            spread.pop(key, None)
            if q.spread:
                spread[key] = q.spread
            self._number(line, said, f"{name}.{key}", key)
        row: Dict[str, Any] = {"neuron": model, "count": count, "params": params, "spread": spread, "scatter": 5.0 if count > 1 else 0.0, **(n.group if n else {})}
        if preset:
            row["preset"] = preset
        self.data["groups"][name] = row
        self.lines[name], self.kind_of[name] = line, kind
        if n is not None and n.shape:
            self.shapes[name] = n.shape
        for number in self.numbers:                       # a value in the definition reaches every group made from it
            if number["path"].startswith(f"*{kind}."):
                key = number["path"].split(".", 1)[1]
                if key not in values:
                    number.setdefault("paths", []).append(f"{name}.{key}")

    def _statement(self, said: str, line: int) -> None:
        m = re.fullmatch(r"(.+?)\s*(<->|->|--|-\||→|⊣)\s*(.+)", said)
        if m:
            self._join(*m.groups(), line)
            return
        word, _, rest = said.partition(" ")
        word, rest = word.lower(), rest.strip()
        if word == "push":
            self._push(rest, line)
        elif word == "rain":
            self._rain(rest, line)
        elif word == "run":
            self.data["time"] = quantity(re.sub(r"^for\s+", "", rest), line, "the time").value
            if not 0 < self.data["time"] <= 600_000:
                raise NeuroError(line, "the time must be between 0 and 600 seconds", rest)
        elif word == "step":
            self.data["dt"] = quantity(rest, line, "the step").value
            if not 0 < self.data["dt"] <= 1:
                raise NeuroError(line, "the step must be between 0 and 1 ms", rest)
        elif word == "seed":
            self.seed = int(quantity(rest, line, "the seed").value)
        elif word == "title":
            self.data["name"] = rest[:120]
        elif word == "watch":
            self.watch += [(w, line) for w in _names_in(rest)]
        else:
            hint = closest(word, [*WORDS[:9], *self.neurons, *self.data["groups"]])
            raise NeuroError(line, f"I cannot read '{said}'.{hint} A line can make neurons (cell A, B), join them (A -> B), "
                             "push them (push A with 2) or say how long to run (run 500 ms).", said)

    def _those(self, text: str, line: int, senders: bool = False) -> List[str]:
        known = [*self.data["groups"], *(self.data["inputs"] if senders else [])]
        names = _names_in(text)
        if names == ["all"]:
            return list(self.data["groups"])
        for name in names:
            if name not in known:
                if name in self.data["inputs"]:
                    raise NeuroError(line, f"'{name}' only sends spikes, so nothing can reach it", name)
                hint = f" '{name}' is a kind of neuron. Make one first: {name} A" if name in self.neurons else closest(name, known) or f" There is: {', '.join(known)}"
                raise NeuroError(line, f"there is no neuron called '{name}'.{hint}", name)
        return names

    def _some(self, text: str, line: int, senders: bool = False) -> Tuple[List[str], Dict[str, List[int]]]:
        """Groups, and which of their neurons: ``N[MN9], E[1-10]``. Neurons are counted from 1."""
        only: Dict[str, List[int]] = {}
        for name, which in re.findall(rf"({NAME})\s*\[([^\]]*)\]", text):
            self._those(name, line, senders)
            only[name] = sorted({*only.get(name, []), *self._which(name, which.strip(), line)})
        return self._those(re.sub(r"\s*\[[^\]]*\]", "", text), line, senders), only

    def _which(self, name: str, which: str, line: int) -> List[int]:
        count = (self.data["groups"].get(name) or self.data["inputs"][name])["count"]
        parts = [p.strip() for p in which.split(",") if p.strip()]
        if parts and all(re.fullmatch(r"\d{1,5}(\s*-\s*\d{1,5})?", p) for p in parts):
            out: List[int] = []
            for p in parts:
                a, _, b = p.partition("-")
                low, high = int(a), int(b or a)
                if not 1 <= low <= high <= count:
                    raise NeuroError(line, f"{name} has the neurons 1 to {count}", p)
                out += range(low, high + 1)
            return out
        if name not in self.origin:
            raise NeuroError(line, f"say which neurons of {name} by their number, such as {name}[1] or {name}[1-10]", which)
        _, c, those = self.origin[name]
        try:
            found = np.intersect1d(c.find(which), those)
        except KeyError as error:
            raise NeuroError(line, _lower(str(error.args[0])), which) from None
        if not found.size:
            raise NeuroError(line, f"none of these neurons is in {name}", which)
        return (np.searchsorted(those, found) + 1).tolist()  # type: ignore[no-any-return]

    def _wired(self, x: str, y: str, arrow: str, exciting: bool, row: Dict[str, Any], line: int) -> List[Dict[str, Any]]:
        """The connections of a diagram between two groups that were taken from it."""
        for g in (x, y):
            if g not in self.origin:
                raise NeuroError(line, f"'{g}' does not come from a wiring diagram, so I do not know how it is wired. Take its neurons from one: cell {g} from worm", g)
        if self.origin[x][0] != self.origin[y][0]:
            raise NeuroError(line, f"{x} comes from {self.origin[x][0]} and {y} from {self.origin[y][0]}, so no diagram says how they are joined", y)
        c = self.origin[x][1]
        ends = []
        for g in (x, y):
            at = np.zeros(len(c), dtype=np.int64)
            at[self.origin[g][2]] = np.arange(1, self.origin[g][2].size + 1)
            ends.append(at)
        links = c.electrical if arrow == "--" else c.chemical
        pre, post, many = links.pre, links.post, links.count.astype(float)
        if arrow == "--" and x != y:                         # a junction is listed once, from either end
            pre, post, many = np.r_[pre, post], np.r_[post, pre], np.r_[many, many]
        here = (ends[0][pre] > 0) & (ends[1][post] > 0) & (pre != post)
        pre, post, many = pre[here], post[here], many[here]
        calm = c.sign[pre] < 0
        if arrow == "--":
            parts = [(np.ones(pre.size, dtype=bool), 1.0, {})]
        elif arrow in ("-|", "⊣"):
            parts = [(calm, 1.0, {})]
        elif exciting:
            parts = [(~calm, 1.0, {})]
        elif row["kind"] == "conductance":
            parts = [(~calm, 1.0, {}), (calm, 1.0, {"reversal": -75.0, "decay": 8.0})]
        else:
            many = np.where(calm, -many, many)
            parts = [(np.ones(pre.size, dtype=bool), 1.0, {})]
        out = []
        for those, _, change in parts:
            if those.any():
                if int(those.sum()) > C.MOST_LISTED:
                    raise NeuroError(line, f"that is {int(those.sum()):,} connections, and a program can have {C.MOST_LISTED:,}. Cut out a smaller circuit, or leave out weak connections", x)
                out.append({**row, **change, "from": [x], "to": [y], "pattern": "list", "pairs": [(ends[0][pre[those]]).tolist(), (ends[1][post[those]]).tolist(), [float(v) for v in many[those]]]})
        if not out:
            raise NeuroError(line, f"in {self.origin[x][0]} nothing joins {x} to {y} this way", y)
        return out

    def _options(self, text: str, line: int, known: Mapping[str, str]) -> Dict[str, Any]:
        """Words and values in any order: ``strength 2 mV delay 3 ms chance 10%``."""
        out: Dict[str, Any] = {}
        text = text.replace(",", " ").strip()
        words = "|".join(sorted(known, key=len, reverse=True))
        while text:
            m = re.match(rf"({words})\b\s*", text)
            if not m:
                stray = text.split()[0]
                raise NeuroError(line, f"I cannot read '{stray}'.{closest(stray, known)} Here you can write: {', '.join(known)}", stray)
            word, text = m.group(1), text[m.end():]
            if known[word] == "flag":
                out[word] = True
                continue
            q = re.match(rf"({NUMBER}\s*(?:(?:±|\+-|\+/-)\s*{NUMBER})?\s*(?:%|(?!(?:{words})\b)[A-Za-zµ][\w/µ²Ω]*)?)\s*", text)
            if not q:
                raise NeuroError(line, f"'{word}' needs a number after it", word)
            out[word] = (quantity(q.group(1), line, word), q.group(1))
            text = text[q.end():]
        return out

    def _join(self, left: str, arrow: str, right: str, line: int) -> None:
        both, gap = arrow == "<->", arrow == "--"
        holds = arrow in ("-|", "⊣")
        one = rf"{NAME}(?:\s*\[[^\]]*\])?"
        found = re.match(rf"(all|{one}(?:\s*,\s*{one})*)\s*(.*)", right)
        if not found:
            raise NeuroError(line, f"after {arrow} comes the neuron it reaches", right)
        (a, a_only), (b, b_only) = self._some(left, line, not gap), self._some(found.group(1), line)
        known = {**{k: "value" for k in ("strength", "delay", "chance", "each", "near", "fade", "rise", "toward", "saturates")},
                 **{k: "flag" for k in ("learns", "tires", "slow", "one to one", "wired", "exciting")}}
        if gap:
            known = {k: v for k, v in known.items() if k in ("strength", "chance", "one to one", "wired")}
        given = self._options(found.group(2), line, known)
        wired = bool(given.get("wired"))
        if wired:
            odd = next((k for k in ("chance", "each", "near", "one to one") if k in given), "")
            if odd or both or a_only or b_only:
                raise NeuroError(line, f"the diagram says who is joined, so leave '{odd}' out" if odd else "write wired connections with -> or -|, between whole groups: N -> N wired", odd or right)
        elif given.get("exciting"):
            raise NeuroError(line, "'exciting' takes the exciting connections of a wiring diagram, so it goes with 'wired'", "exciting")
        pairs = [(a, b)] + ([(b, a)] if both else [])
        for x, y in pairs:
            row: Dict[str, Any] = {"from": x, "to": y}
            q, said = given.get("strength", (Quantity(0.275 if wired else 5.0, "mV") if not gap else Quantity(0.1), ""))
            size = abs(q.value) * (-1 if holds or q.value < 0 else 1)
            if gap:
                if q.unit and q.unit not in CONDUCTANCE:
                    raise NeuroError(line, f"a gap junction has a conductance, so its strength is not in {q.unit}. Write nS, mS/cm2 or no unit", said)
                row.update(kind="gap", weight=abs(q.value))
            elif q.unit in CONDUCTANCE:
                row.update(kind="conductance", weight=abs(q.value), reversal=-75.0 if holds else 0.0, decay=8.0 if holds else 4.0)
            elif q.unit == "mV":
                row.update(kind="kick", weight=size)
            else:
                row.update(kind="current", weight=size, decay=5.0)
            if q.spread:
                row["spread"] = q.spread
            if given.get("slow"):
                if q.unit in CONDUCTANCE:
                    # Slow excitation is NMDA with its magnesium block, slow inhibition is GABA-B.
                    row.update(**({"decay": 150.0, "rise": 60.0, "reversal": -90.0} if holds else {"decay": 100.0, "rise": 2.0, "magnesium": 1.0}))
                elif q.unit == "mV":
                    raise NeuroError(line, "a kick in mV is over at once, so it cannot be slow. Give the strength without mV", said)
                else:
                    row.update(decay=80.0, rise=3.0)
            for word, key in (("delay", "delay"), ("fade", "decay"), ("rise", "rise"), ("near", "near"), ("toward", "reversal"), ("saturates", "saturates")):
                if word in given:
                    row[key] = given[word][0].value
            if "fade" in given and row["kind"] == "kick":
                raise NeuroError(line, "a kick in mV is over at once, so it cannot fade. Give the strength without mV to send a current", "fade")
            if "toward" in given and row["kind"] != "conductance":
                raise NeuroError(line, "only a conductance pulls toward a voltage. Give the strength in nS or mS/cm2", "toward")
            if "chance" in given:
                chance = given["chance"][0].value
                if not 0 < chance <= 1:
                    raise NeuroError(line, "a chance goes from 0 to 1, or from 0% to 100%", "chance")
                row["chance"] = chance
            if "each" in given:
                row["each"] = int(given["each"][0].value)
            if given.get("one to one"):
                row["pattern"] = "one-to-one"
            if given.get("learns"):
                if row["weight"] < 0:
                    raise NeuroError(line, "a synapse that learns has to excite, or to be a conductance (nS)", "learns")
                row["learn"] = {"rule": "stdp"}
            if given.get("tires"):
                row["fatigue"] = {"use": 0.5, "recover": 800.0}
            first, second = (a_only, b_only) if x is a else (b_only, a_only)
            if first:
                row["only_from"] = first
            if second:
                row["only_to"] = second
            if x == y and len(x) == 1 and self.data["groups"].get(x[0], {}).get("count") == 1:
                raise NeuroError(line, f"{x[0]} is one neuron, and a neuron does not send to itself here", x[0])
            rows = [(x, y, row)] if not wired else [([g], [h], r) for g in x for h in y for r in self._wired(g, h, arrow, bool(given.get("exciting")), row, line)]
            for senders, listeners, one_row in rows:
                name = f"{'_'.join(senders)}_{'with' if gap else 'to'}_{'_'.join(listeners)}"
                key, k = name, 2
                while key in self.data["synapses"]:
                    key, k = f"{name}_{k}", k + 1
                self.data["synapses"][key] = one_row
                self.lines[key] = line
                if said:
                    self._number(line, said, f"{key}.weight", "", -1.0 if size < 0 else 1.0)
                for word, path in (("delay", "delay"), ("fade", "decay")):
                    if word in given:
                        self._number(line, given[word][1], f"{key}.{path}")

    def _moments(self, text: str, line: int) -> Tuple[str, Dict[str, float]]:
        """Take ``from 50 to 300 ms``, ``at 50 ms for 10 ms`` or ``every 100 ms for 5 ms`` out of a line."""
        out: Dict[str, float] = {}
        value = rf"({NUMBER}(?:\s*(?:ms|s)\b)?)(?![\d.\w])(?!\s*k?Hz)"
        m = re.search(rf"\bfrom\s+{value}(?:\s+(?:to|until)\s+{value})?", text)
        if m:
            a, b = m.group(1), m.group(2)
            if b and re.search(r"[a-z]", b) and not re.search(r"[a-z]", a):
                a += " " + re.search(r"[a-z]+", b).group(0)                 # type: ignore[union-attr]
            out["start"] = quantity(a, line).value
            if b:
                out["stop"] = quantity(b, line).value
                if out["stop"] <= out["start"]:
                    raise NeuroError(line, "this ends before it starts", m.group(0))
            text = text[: m.start()] + text[m.end():]
        m = re.search(rf"\bevery\s+{value}(?:\s+for\s+{value})?", text)
        if m:
            out["every"] = quantity(m.group(1), line).value
            out["width"] = quantity(m.group(2), line).value if m.group(2) else 5.0
            text = text[: m.start()] + text[m.end():]
        m = re.search(rf"\bat\s+{value}(?:\s+for\s+{value})?", text)
        if m:
            out["start"] = quantity(m.group(1), line).value
            out["stop"] = out["start"] + (quantity(m.group(2), line).value if m.group(2) else 5.0)
            text = text[: m.start()] + text[m.end():]
        return " ".join(text.split()), out

    def _push(self, text: str, line: int) -> None:
        rest, when = self._moments(text, line)
        m = re.fullmatch(rf"(.+?)\s+with\s+({NUMBER}\s*[A-Za-zµ][\w/µ]*|{NUMBER})(?:\s+as\s+(?:a\s+)?(ramp|wave|noise)(?:\s+(?:at|of)\s+(.+))?)?(?:\s+part\s+(.+?)\s+to\s+(.+))?", rest)
        if not m:
            raise NeuroError(line, "say whom to push and how strongly, such as: push A with 2 from 50 to 300 ms", text)
        q = quantity(m.group(2), line, "the push")
        to, only = self._some(m.group(1), line)
        row: Dict[str, Any] = {"to": to, **({"only": only} if only else {}), "current": q.value, "start": when.get("start", 0.0)}
        if "stop" in when:
            row["stop"] = when["stop"]
        if "every" in when:
            row.update(shape="pulses", frequency=1000.0 / max(when["every"], 1e-6), width=when["width"])
        elif m.group(3):
            row["shape"] = {"wave": "sine"}.get(m.group(3), m.group(3))
            if m.group(4):
                row["frequency"] = quantity(m.group(4), line, "the frequency").value
        if m.group(5):
            row["part"] = [quantity(m.group(5), line).value, quantity(m.group(6), line).value]
        key = f"push_{len(self.data['stimuli']) + 1}"
        self.data["stimuli"][key] = row
        self.lines[key] = line
        self._number(line, m.group(2), f"{key}.current")

    def _rain(self, text: str, line: int) -> None:
        rest, when = self._moments(text, line)
        m = re.fullmatch(rf"on\s+(.+?)\s+at\s+({NUMBER}\s*k?Hz|{NUMBER})\s*(.*)", rest)
        if not m:
            raise NeuroError(line, "write it as: rain on E at 800 Hz strength 0.5 mV", text)
        given = self._options(m.group(3), line, {"strength": "value", "fade": "value"})
        q, said = given.get("strength", (Quantity(1.0, "mV"), ""))
        to, only = self._some(m.group(1), line)
        row: Dict[str, Any] = {"to": to, **({"only": only} if only else {}), "rate": quantity(m.group(2), line).value, "weight": q.value, **when}
        row.update({"kind": "conductance", "reversal": 0.0 if q.value > 0 else -75.0, "decay": 5.0, "weight": abs(q.value)} if q.unit in CONDUCTANCE
                   else {"kind": "kick"} if q.unit == "mV" else {"kind": "current", "decay": 5.0})
        if "fade" in given:
            row["decay"] = given["fade"][0].value
        key = f"rain_{len(self.data['background']) + 1}"
        self.data["background"][key] = row
        self.lines[key] = line
        self._number(line, m.group(2), f"{key}.rate")
        if said:
            self._number(line, said, f"{key}.weight")

    # -- the end --------------------------------------------------------------------------------------------

    def _program(self) -> Program:
        total = sum(g["count"] for g in self.data["groups"].values()) + sum(g["count"] for g in self.data["inputs"].values())
        if total > 20_000:
            raise NeuroError(0, "That is over 20,000 neurons. A program is made for smaller networks.")
        data = {k: v for k, v in self.data.items() if v not in ({}, None)}
        data["record"] = {"voltage": 3 if total > 12 else 12}
        try:
            spec = C.complete(data, self.name, self.folder)
        except ValueError as error:
            text = re.sub(rf"^{re.escape(self.name)},?\s*", "", str(error))
            m = re.match(r"(?:synapses|stimulus|background|group|input)\s+(\w+)[^:]*:\s*(.*)", text)
            raise NeuroError(self.lines.get(m.group(1), 0) if m else 0, m.group(2) if m else text) from None
        equations = {}
        for kind in dict.fromkeys(self.kind_of.values()):
            equations[kind] = self._told(kind)
        watch = []
        for name, line in self.watch:
            group, _, state = name.partition(".")
            if group not in self.data["groups"]:
                raise NeuroError(line, f"there is no neuron called '{group}'.{closest(group, self.data['groups'])}", group)
            cell = C._cell_of(self.data["groups"][group]["neuron"], spec)
            states = list(getattr(cell, "states", ["v"]))
            if state and state not in states:
                raise NeuroError(line, f"{group} has no '{state}'.{closest(state, states)} It has: {', '.join(states)}", state)
            watch.append(f"{group}.{state or 'v'}")
        numbers: List[Dict[str, Any]] = []
        for n in self.numbers:
            paths = n.pop("paths", None) or ([] if n["path"].startswith("*") or not n["path"] else [n["path"]])
            same = next((q for q in numbers if (q["line"], q["from"]) == (n["line"], n["from"])), None)
            if same:                                                        # a line that is repeated reaches several places
                same["paths"] += paths
                continue
            numbers.append({**{k: v for k, v in n.items() if k != "path"}, "paths": paths})
        return Program(self.text, self.data["name"], data, spec, self.lines, self.shapes, watch, equations, numbers, self.seed,
                       {g: {"diagram": d, "rows": those.tolist()} for g, (d, _, those) in self.origin.items()})

    def _told(self, kind: str) -> List[Dict[str, Any]]:
        """The equations of a kind of neuron, line by line, for the page that writes them out."""
        n = self.neurons.get(kind)
        if n is not None and not n.like:
            out = [{"kind": "rate", "name": k, "text": _one(f), "line": line} for k, f, line in n.rates]
            out += [{"kind": "helper", "name": k, "text": _one(f), "line": line} for k, f, line in n.helpers]
            if n.fire:
                out.append({"kind": "fire", "name": "", "text": _one(n.fire[0]), "line": n.fire[1], "then": [_one(s) for s, _ in n.steps]})
            out += [{"kind": "value", "name": k, "text": f"{q.value:g}", "unit": q.unit, "line": line} for k, (q, line) in n.params.items()]
            return out
        d = as_equations(self.models.get(kind) or kind.partition(":")[0]).definition
        out = [{"kind": "rate", "name": k, "text": f.text, "line": 0} for k, f in d.equations.rates]
        out += [{"kind": "helper", "name": k, "text": f.text, "line": 0} for k, f in d.equations.helpers]
        if d.level is not None:
            out.append({"kind": "fire", "name": "", "text": f"v > {d.level.text}", "line": 0, "then": [f"{k} = {f.text}" for k, f in d.reset]})
        return out


def _different(names: Sequence[str]) -> List[str]:
    """Every neuron needs a name of its own. The second VA1 becomes VA1 (2)."""
    seen: Dict[str, int] = {}
    out = []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return out


def _one(text: str) -> str:
    return " ".join(text.split())


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:] if text[:2] != "I " else text


def _worth(said: str, params: Mapping[str, Tuple[Quantity, int]]) -> Optional[float]:
    said = said.strip()
    if said in params:
        return params[said][0].value
    try:
        return float(said)
    except ValueError:
        return None


def _is_calm(model: CustomModel) -> bool:
    """Whether all rates are straight lines in the variables, and none is faster than 2 ms."""
    n, rng = len(model.states), np.random.default_rng(1)
    p = {q.name: np.array([float(q.default)]) for q in model.params}

    def rates(x: np.ndarray) -> np.ndarray:
        return np.array([float(np.ravel(r)[0]) for r in model.rates([np.array([v]) for v in x], p, np.zeros(1))])

    with np.errstate(all="ignore"):
        zero = rates(np.zeros(n))
        slopes = np.array([rates(np.eye(n)[k]) - zero for k in range(n)]).T
        for _ in range(4):
            x = rng.uniform(-80, 80, n)
            if not np.allclose(rates(x), zero + slopes @ x, rtol=1e-9, atol=1e-9):
                return False
    return bool(np.isfinite(slopes).all() and np.abs(np.linalg.eigvals(slopes)).max() <= 0.5)


def _range(value: float) -> Dict[str, List[float]]:
    if value == 0:
        return {"range": [-10.0, 10.0]}
    low, high = sorted((0.0, 3.0 * value))
    return {"range": [low, high]}


def _toml(data: Mapping[str, Any]) -> str:
    from ..networks.wire import _value

    tables = {k: v for k, v in data.items() if isinstance(v, Mapping)}
    out = [f"{k} = {_value(v)}" for k, v in data.items() if k not in tables]
    for table, rows in tables.items():
        out += ["", f"[{table}]"] + [f"{k} = {_value(v)}" for k, v in rows.items()]
    return "\n".join(out) + "\n"


def _diagrams(text: str, folder: Optional[Path]) -> Tuple[Any, ...]:
    """When the wiring diagrams that a program names were last changed."""
    out = []
    for name in set(re.findall(r"^\s*cells?\s[^\n#]*?\sfrom\s+([\w.-]+)", text, re.M)):
        from ..connectomes.shelf import whereis

        for place in (folder, folder.parent if folder else None, None):
            try:
                stamp = whereis(name, place).stat()
                out.append((name, str(place), stamp.st_mtime_ns, stamp.st_size))
                break
            except (LookupError, OSError):
                continue
    return tuple(sorted(out))


@lru_cache(maxsize=32)
def _compiled(text: str, name: str, folder: str, diagrams: Tuple[Any, ...] = ()) -> Program:
    return _Reader(text, name, Path(folder) if folder else None).read()


def compile_text(text: str, name: str = "program", folder: Optional[Path] = None) -> Program:
    """Read a program. A mistake raises :class:`NeuroError` with the line it is on."""
    import copy

    return copy.deepcopy(_compiled(text, name, str(folder or ""), _diagrams(text, folder)))


def compile_file(path: Path) -> Program:
    path = Path(path)
    if path.stat().st_size > LARGEST:
        raise NeuroError(0, f"{path.name} is too long to be a program")
    return compile_text(path.read_text(encoding="utf-8-sig"), path.stem, path.parent)


def is_program(path: Path) -> bool:
    return Path(path).suffix.lower() == ".neuro"


__all__ = ["CustomModel", "NeuroError", "Program", "compile_file", "compile_text", "is_program"]
