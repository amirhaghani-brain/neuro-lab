"""Neurons written as equations in a small text file.

A model file is TOML. Its heart is a block of equations, written the way they
appear in a paper::

    equations = '''
    dv/dt = (g_L*(E_L - v) + g_L*D_T*exp((v - V_T)/D_T) - w + I) / C
    dw/dt = (a*(v - E_L) - w) / tau_w
    '''
    threshold = "v > 0"
    reset = "v = V_r; w += b"

    [parameters]
    I = { value = 500, range = [0, 1000], unit = "pA", help = "injected current" }

The result is a :class:`~neurolab.engine.neurons.cells.CellModel` like the built-in
ones. It can be swept, watched live, mapped, put into a network and exported.
Time is in milliseconds, voltage in millivolts, and ``I`` is the current.
"""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..neurons.cells import CellModel, Param, Params, Preset, State
from .formula import (Equations, Formula, FormulaError, as_javascript, check_known, check_name, closest, compile_python, needed,
                      read, read_equations, read_steps)

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - the same reader under its older name
    import tomli as tomllib

_NEVER = np.array([np.nan])
METHODS = ("rk4", "rk2", "euler")
TOP = ("name", "summary", "reference", "current_unit", "dt", "range", "method", "equations", "threshold", "reset", "rearm",
       "refractory", "slow", "start", "parameters", "presets")
LARGEST = 200_000  # bytes. A model file is a page of text.


def read_toml(text: str, name: str) -> Dict[str, Any]:
    if len(text) > LARGEST:
        raise ValueError(f"{name} is too long to be a model file")
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as error:
        raise ValueError(f"{name} is not written correctly: {error}") from None


def check_keys(table: Mapping[str, Any], allowed: Sequence[str], where: str) -> None:
    for key in table:
        if key not in allowed:
            raise ValueError(f"{where}: I do not know '{key}'.{closest(key, allowed)} It can have: {', '.join(allowed)}")


def a_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
        raise ValueError(f"{where} should be a number, not {value!r}")
    return float(value)


@dataclass(frozen=True)
class Definition:
    """A model file after reading, before it becomes something that runs."""

    text: str
    equations: Equations
    level: Optional[Formula]                    # what v has to pass to count as a spike
    reset: Tuple[Tuple[str, Formula], ...]
    rearm: Optional[Formula]
    refractory: Optional[Formula]
    start: Tuple[Tuple[str, Formula], ...]
    method: str


class CustomModel(CellModel):
    """A neuron made from a :class:`Definition`."""

    def __init__(self, name: str, data: Mapping[str, Any], text: str, origin: str = "") -> None:
        check_keys(data, TOP, name)
        if "equations" not in data:
            raise ValueError(f"{name}: there are no equations. Write them as equations = \"\"\" ... \"\"\"")
        self.id = name
        self.origin = origin
        self.name = str(data.get("name") or name)
        self.summary = str(data.get("summary") or "Your own model.")
        self.reference = str(data.get("reference") or "")
        self.current_unit = str(data.get("current_unit") or "a.u.")
        self.dt = a_number(data.get("dt", 0.05), f"{name}: dt")
        if not 0 < self.dt <= 1:
            raise ValueError(f"{name}: dt must be between 0 and 1 ms")
        window = data.get("range", [-90, 50])
        if not isinstance(window, list) or len(window) != 2 or not a_number(window[0], "range") < a_number(window[1], "range"):
            raise ValueError(f"{name}: range should be two numbers, such as [-90, 50]")
        self.v_range = (float(window[0]), float(window[1]))
        self.params = self._read_params(data.get("parameters", {}), name)
        self.presets = self._read_presets(data.get("presets", {}), name)
        self.definition = self._read_equations(data, text, name)
        self.states = self.definition.equations.states
        self.resets = bool(self.definition.reset)
        known = [n for n in self.states if n != "v"]
        self.slow_variable = str(data.get("slow") or (known[-1] if known else ""))
        if self.slow_variable and self.slow_variable not in known:
            raise ValueError(f"{name}: slow = \"{self.slow_variable}\" is not one of its variables ({', '.join(known) or 'only v'})")
        self.slow_name = (self.slow_variable, "")
        self._compile()

    # -- reading ---------------------------------------------------------------

    @staticmethod
    def _read_params(table: Any, name: str) -> Tuple[Param, ...]:
        if not isinstance(table, dict) or "I" not in table:
            raise ValueError(f"{name}: [parameters] needs an I, the injected current. Without it the neuron cannot be driven")
        out = []
        for key, given in table.items():
            check_name(key, f"{name}, parameters")
            if key == "v":
                raise ValueError(f"{name}: v is the voltage, so a parameter cannot be called v")
            row = given if isinstance(given, dict) else {"value": given}
            check_keys(row, ("value", "range", "unit", "help"), f"{name}, parameter {key}")
            value = a_number(row.get("value"), f"{name}: the value of {key}")
            span = row.get("range")
            if span is None:
                low, high = (0.0, 2.0 * value) if value > 0 else (2.0 * value, 0.0) if value < 0 else (0.0, 1.0)
            else:
                if not isinstance(span, list) or len(span) != 2:
                    raise ValueError(f"{name}: the range of {key} should be two numbers, such as [0, 10]")
                low, high = (a_number(x, f"{name}: the range of {key}") for x in span)
                if not low < high:
                    raise ValueError(f"{name}: the range of {key} should go from low to high")
            out.append(Param(key, value, low, high, str(row.get("unit", "")), str(row.get("help", ""))))
        # The current comes first, as in the built-in models.
        return tuple(sorted(out, key=lambda p: p.name != "I"))

    def _read_presets(self, table: Any, name: str) -> Tuple[Preset, ...]:
        if not isinstance(table, dict):
            raise ValueError(f"{name}: write presets as [presets.some-name]")
        out = []
        for key, row in table.items():
            if not isinstance(row, dict) or not re.match(r"^[A-Za-z0-9][\w-]*$", key):
                raise ValueError(f"{name}: write presets as [presets.some-name]")
            known = [p.name for p in self.params]
            check_keys(row, ("label", "about", *known), f"{name}, preset {key}")
            values = {k: a_number(v, f"{name}, preset {key}: {k}") for k, v in row.items() if k in known}
            out.append(Preset(key, str(row.get("label") or key.replace("-", " ").capitalize()), str(row.get("about", "")), values))
        return tuple(out) or (Preset("default", "As written", self.summary, {}),)

    def _read_equations(self, data: Mapping[str, Any], text: str, name: str) -> Definition:
        eqs = read_equations(str(data["equations"]), f"{name}, equations")
        params = [p.name for p in self.params]
        if "v" not in eqs.states:
            raise FormulaError(f"{name}: one of the equations must be dv/dt, the voltage")
        for key in [*eqs.states, *[h for h, _ in eqs.helpers]]:
            if key in params:
                raise FormulaError(f"{name}: '{key}' is a parameter and also has an equation. Rename one of them")
        base = [*params, *eqs.states]
        check_known(eqs.helpers, base, f"{name}, equations", grow=True)
        everything = [*base, *[h for h, _ in eqs.helpers]]
        check_known(eqs.rates, everything, f"{name}, equations")
        if "I" not in set().union(*[f.names for _, f in (*eqs.rates, *eqs.helpers)]):
            raise FormulaError(f"{name}: the equations never use I, so the injected current would do nothing")

        level = None
        if data.get("threshold"):
            condition = read(str(data["threshold"]), f"{name}, threshold")
            match = re.match(r"^\s*v\s*>=?\s*([^<>=]+)$", condition.text)
            if not match:
                raise FormulaError(f"{name}, threshold: write it as v > something, such as v > -50")
            level = read(match.group(1), f"{name}, threshold")
            check_known([("threshold", level)], everything, f"{name}, threshold")
        reset = read_steps(str(data["reset"]), eqs.states, f"{name}, reset") if data.get("reset") else ()
        check_known(reset, everything, f"{name}, reset")
        if reset and level is None:
            raise FormulaError(f"{name}: there is a reset but no threshold, so it would never happen")
        rearm = read(str(data["rearm"]), f"{name}, rearm") if data.get("rearm") else None
        if rearm is not None:
            if not rearm.is_condition:
                raise FormulaError(f"{name}, rearm: write a condition, such as v < -30")
            check_known([("rearm", rearm)], everything, f"{name}, rearm")
        rest = data.get("refractory")
        refractory = read(str(rest), f"{name}, refractory") if rest not in (None, "", 0) else None
        if refractory is not None:
            check_known([("refractory", refractory)], params, f"{name}, refractory")
            if not reset:
                raise FormulaError(f"{name}: a refractory pause needs a reset")
        start_table = data.get("start", {})
        if not isinstance(start_table, dict):
            raise ValueError(f"{name}: write the starting values under [start], such as v = -65")
        start = []
        for key, value in start_table.items():
            if key not in eqs.states:
                raise FormulaError(f"{name}, start: '{key}' has no equation.{closest(key, eqs.states)}")
            start.append((key, read(str(value), f"{name}, start")))
        start.sort(key=lambda item: item[0] != "v")
        check_known(start, params, f"{name}, start", grow=True)
        method = str(data.get("method", "rk4"))
        if method not in METHODS:
            raise ValueError(f"{name}: method should be one of {', '.join(METHODS)}")
        return Definition(text, eqs, level, reset, rearm, refractory, tuple(start), method)

    # -- running ---------------------------------------------------------------

    def _compile(self) -> None:
        d, params = self.definition, [p.name for p in self.params]
        helpers, inputs = d.equations.helpers, [*self.states, *params]

        def make(what: str, results: Sequence[Formula]) -> Callable[..., tuple]:
            return compile_python(what, inputs, needed(results, helpers), results)

        self._rates = make("rates", [f for _, f in d.equations.rates])
        self._one = {
            "rates": compile_python("rates", inputs, needed([f for _, f in d.equations.rates], helpers),
                                    [f for _, f in d.equations.rates], one=True),
            "level": compile_python("level", inputs, needed([d.level], helpers), [d.level], one=True) if d.level else None,
            "rearm": compile_python("rearm", inputs, needed([d.rearm], helpers), [d.rearm], one=True) if d.rearm else None,
        }
        self._level = make("level", [d.level]) if d.level else None
        self._rearm = make("rearm", [d.rearm]) if d.rearm else None
        self._pause = compile_python("pause", params, [], [d.refractory]) if d.refractory else None
        # Each reset line sees what the lines before it changed.
        self._reset_steps = [(name, make("reset", [f])) for name, f in d.reset]
        self._start = [(name, compile_python("start", [*params, *[n for n, _ in d.start[:k]]], [], [f]))
                       for k, (name, f) in enumerate(d.start)]

    def rates(self, x: Sequence[np.ndarray], p: Params, current: Any) -> Tuple[np.ndarray, ...]:
        """How fast every variable changes, per ms. This is the whole model."""
        values = [current if q.name == "I" else p[q.name] for q in self.params]
        return self._rates(*x, *values)

    def init(self, p: Params, n: int) -> State:
        given: Dict[str, np.ndarray] = {}
        values = [p[q.name] for q in self.params]
        with np.errstate(all="ignore"):
            for name, rule in self._start:
                given[name] = np.broadcast_to(np.asarray(rule(*values, *given.values())[0], dtype=float), (n,)).copy()
            given.setdefault("v", np.full(n, -65.0))
            missing = [name for name in self.states if name not in given]
            if missing:
                given.update(self.settle(given, missing, p, np.zeros(n)))
        s: State = {name: given[name] for name in self.states}
        s["_armed"] = np.ones(n, dtype=bool)
        s["_hold"] = np.zeros(n)
        return s

    def settle(self, known: Mapping[str, np.ndarray], missing: Sequence[str], p: Params, current: np.ndarray) -> Dict[str, np.ndarray]:
        """Where the ``missing`` variables come to rest while the known ones are held still.

        A gate relaxes towards one value, and its equation is a straight line in
        itself, so two evaluations give the answer. Variables that depend on each
        other are repeated until they agree.
        """
        n = max((np.size(v) for v in known.values()), default=1)
        x = {**known, **{name: np.zeros(n) for name in missing}}
        for _ in range(60):
            worst = 0.0
            for name in missing:
                k = self.states.index(name)
                here = x[name]
                f0 = self._one_rate(x, name, k, here, p, current)
                f1 = self._one_rate(x, name, k, here + 1e-3, p, current)
                slope = (f1 - f0) / 1e-3
                with np.errstate(all="ignore"):
                    there = np.where(slope < 0, here - f0 / slope, here)
                there = np.where(np.isfinite(there), there, here)
                worst = max(worst, float(np.max(np.abs(there - here) / (1.0 + np.abs(here)))))
                x[name] = there
            if worst < 1e-9:
                break
        return {name: x[name] for name in missing}

    def _one_rate(self, x: Mapping[str, np.ndarray], name: str, k: int, value: np.ndarray, p: Params, current: np.ndarray) -> np.ndarray:
        row = [value if s == name else x[s] for s in self.states]
        return np.broadcast_to(np.asarray(self.rates(row, p, current)[k], dtype=float), np.shape(value))

    def _step(self, x: List[np.ndarray], p: Params, current: Any, h: Any, share: Any, cap: Optional[np.ndarray]) -> List[np.ndarray]:
        """One step of length ``h``. ``share`` is the part of it during which the voltage is free to move."""
        at = self.states.index("v")

        def slope(y: List[np.ndarray]) -> List[np.ndarray]:
            # Past the threshold nothing is real any more, so an exponential must not run away there.
            if cap is not None:
                y = [np.minimum(v, cap) if k == at else v for k, v in enumerate(y)]
            out = list(self.rates(y, p, current))
            if share is not None:
                out[at] = out[at] * share
            return out

        k1 = slope(x)
        method = self.definition.method
        if method == "euler":
            return [a + h * b for a, b in zip(x, k1)]
        k2 = slope([a + 0.5 * h * b for a, b in zip(x, k1)])
        if method == "rk2":
            return [a + h * b for a, b in zip(x, k2)]
        k3 = slope([a + 0.5 * h * b for a, b in zip(x, k2)])
        k4 = slope([a + h * b for a, b in zip(x, k3)])
        return [a + h / 6.0 * (b + 2.0 * (c + d) + e) for a, b, c, d, e in zip(x, k1, k2, k3, k4)]

    def advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        if s["v"].size == 1:
            try:
                quick = self._advance_one(s, p, float(np.ravel(current)[0]), dt)
            except (ArithmeticError, ValueError):
                quick = None  # something ran off to infinity: the careful way below knows what to do
            if quick is not None:
                return quick
        with np.errstate(all="ignore"):
            return self._advance(s, p, current, dt)

    def _advance_one(self, s: State, p: Params, current: float, dt: float) -> Optional[np.ndarray]:
        """The same step for one neuron, in plain numbers. None when it fires: a spike takes the careful way."""
        names, at, rates, level = self.states, self.states.index("v"), self._one["rates"], self._one["level"]
        values = [current if q.name == "I" else float(p[q.name][0]) for q in self.params]
        x = [float(s[name][0]) for name in names]
        hold = float(s["_hold"][0])
        share = 1.0 if hold <= 0 else min(max(1.0 - hold / dt, 0.0), 1.0)
        line = level(*x, *values)[0] if level else math.inf
        cap = line if self.resets else math.inf

        def slope(y: List[float]) -> Tuple[float, ...]:
            if y[at] > cap:
                y[at] = cap
            out = rates(*y, *values)
            return out if share == 1.0 else (*out[:at], out[at] * share, *out[at + 1:])

        k1, method, half = slope(list(x)), self.definition.method, 0.5 * dt
        if method == "euler":
            after = [a + dt * b for a, b in zip(x, k1)]
        else:
            k2 = slope([a + half * b for a, b in zip(x, k1)])
            if method == "rk2":
                after = [a + dt * b for a, b in zip(x, k2)]
            else:
                k3 = slope([a + half * b for a, b in zip(x, k2)])
                k4 = slope([a + dt * b for a, b in zip(x, k3)])
                after = [a + dt / 6.0 * (b + 2.0 * (c + d) + e) for a, b, c, d, e in zip(x, k1, k2, k3, k4)]
        if not all(map(math.isfinite, after)):
            return None
        if level:
            above = after[at] - level(*after, *values)[0]
            if above >= 0 and (self.resets or (x[at] < line and s["_armed"][0])):
                return None
            if not self.resets and not s["_armed"][0]:
                rearm = self._one["rearm"]
                s["_armed"][0] = bool(rearm(*after, *values)[0]) if rearm else above < 0
        if hold > 0:
            s["_hold"][0] = max(hold - dt, 0.0)
        for name, value in zip(names, after):
            s[name] = np.array([value])
        return _NEVER

    def _advance(self, s: State, p: Params, current: np.ndarray, dt: float) -> np.ndarray:
        names, at = self.states, self.states.index("v")
        before = [s[name] for name in names]
        if self._level is None:
            for name, value in zip(names, self._step(before, p, current, dt, None, None)):
                s[name] = value
            return np.full(before[at].shape, np.nan)
        values = [p[q.name] for q in self.params]
        level = np.broadcast_to(self._level(*before, *values)[0], before[at].shape)
        share = None
        hold = s["_hold"]
        if self._pause is not None and hold.any():
            share = np.minimum(np.maximum(1.0 - hold / dt, 0.0), 1.0)
            s["_hold"] = np.maximum(hold - dt, 0.0)
        after = self._step(before, p, current, dt, share, level if self.resets else None)
        above = np.broadcast_to(self._level(*after, *values)[0], level.shape)
        gap0, gap1 = before[at] - level, after[at] - above
        up = (gap1 >= 0) | np.isnan(gap1) & np.isfinite(before[at])
        if not self.resets:
            up = up & (gap0 < 0) & s["_armed"]
        fired = np.flatnonzero(up)
        when = np.full(level.shape, np.nan)
        if fired.size:
            rise = gap1[fired] - gap0[fired]
            part = np.where(np.isfinite(rise) & (rise > 0), -gap0[fired] / np.where(rise > 0, rise, 1.0), 1.0)
            part = np.minimum(np.maximum(np.where(np.isnan(part), 1.0, part), 1e-9), 1.0)
            when[fired] = part
            if self.resets:
                self._land(after, before, fired, part, level, p, values, current, dt, s)
            else:
                s["_armed"][fired] = False
        for name, value in zip(names, after):
            s[name] = value
        if not self.resets:
            ready = self._rearm(*after, *values)[0] if self._rearm else gap1 < 0
            s["_armed"] = s["_armed"] | ready
        return when

    def _land(self, after: List[np.ndarray], before: List[np.ndarray], fired: np.ndarray, part: np.ndarray, level: np.ndarray,
              p: Params, values: List[np.ndarray], current: Any, dt: float, s: State) -> None:
        """Reset the neurons that fired, at the moment they fired, and let them live the rest of the step."""
        at = self.states.index("v")
        mine = [np.broadcast_to(v, level.shape)[fired] for v in values]
        x = [b[fired] + part * (np.nan_to_num(a[fired], posinf=0.0, neginf=0.0) - b[fired]) for a, b in zip(after, before)]
        x[at] = level[fired].copy()
        for name, rule in self._reset_steps:
            k = self.states.index(name)
            x[k] = np.broadcast_to(np.asarray(rule(*x, *mine)[0], dtype=float), fired.shape).copy()
        left = (1.0 - part) * dt
        share = None
        if self._pause is not None:
            pause = np.broadcast_to(self._pause(*mine)[0], fired.shape)
            s["_hold"][fired] = np.maximum(pause - left, 0.0)
            share = np.minimum(np.maximum(1.0 - pause / np.maximum(left, 1e-12), 0.0), 1.0)
        few = {q.name: v for q, v in zip(self.params, mine)}
        drive = np.broadcast_to(current, level.shape)[fired]
        x = self._step(x, few, drive, left, share, level[fired])
        x[at] = np.minimum(x[at], level[fired] - 1e-9)  # one spike per step at most
        for a, new in zip(after, x):
            a[fired] = new

    def slow(self, s: State) -> Optional[np.ndarray]:
        return s[self.slow_variable] if self.slow_variable else None

    # -- the same model for a web page --------------------------------------------

    def javascript(self) -> Dict[str, Any]:
        """The model as small JavaScript functions of ``x`` (variables) and ``p`` (parameters)."""
        d = self.definition
        inputs = {**{n: f"x[{k}]" for k, n in enumerate(self.states)}, **{q.name: f"p[{k}]" for k, q in enumerate(self.params)}}
        helpers = d.equations.helpers

        def make(results: Sequence[Formula]) -> str:
            wanted = needed(results, helpers)
            used = set().union(*[f.names for f in results], *[f.names for _, f in wanted])
            return as_javascript({k: v for k, v in inputs.items() if k in used}, wanted, results)

        return {"states": list(self.states), "rates": make([f for _, f in d.equations.rates]),
                "level": make([d.level]) if d.level else None,
                "reset": [[self.states.index(n), make([f])] for n, f in d.reset],
                "rearm": make([d.rearm]) if d.rearm else None,
                "pause": make([d.refractory]) if d.refractory else None}


def slug_of(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", Path(path).stem).strip("-").lower() or "model"


@lru_cache(maxsize=64)
def from_text(text: str, name: str, origin: str = "") -> CustomModel:
    """Build a model from the text of a model file."""
    return CustomModel(name, read_toml(text, origin or name), text, origin)


def from_file(path: Path) -> CustomModel:
    path = Path(path)
    if path.stat().st_size > LARGEST:
        raise ValueError(f"{path.name} is too long to be a model file")
    return from_text(path.read_text(encoding="utf-8-sig"), slug_of(path), path.name)
