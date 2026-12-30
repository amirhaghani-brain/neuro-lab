"""The neuron models as JavaScript, so that a page can run the same equations live.

Every part of a formula passed the checks of :mod:`neurolab.engine.language.formula`, which knows
only numbers, names of the model, and a short list of functions. The text written here is
therefore arithmetic and nothing else, also for a model file that somebody else wrote.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from ..neurons.cells import MODELS, CellModel
from ..language.custom import CustomModel
from ..language.formula import JAVASCRIPT, Formula, needed
from ..language.library import as_equations, find_model, key_of, names


def describe_cell(name: str, shown: CellModel, model: CustomModel) -> Dict[str, Any]:
    """What a page has to know about a model to show it: its knobs, its presets and where it starts."""
    def start(preset: str = "") -> List[float]:
        state = model.init({k: np.array([float(v)]) for k, v in shown.resolve(preset).items()}, 1)
        return [float(state[n][0]) for n in model.states]

    return {
        "id": name, "name": shown.name, "about": shown.summary, "reference": shown.reference, "unit": model.current_unit, "dt": model.dt,
        "range": [float(v) for v in model.v_range], "states": list(model.states), "second": model.slow_variable, "method": model.definition.method,
        "params": [{"name": p.name, "low": p.low, "high": p.high, "unit": p.unit, "help": p.help, "value": float(p.default)} for p in shown.params],
        "presets": [{"name": p.name, "label": p.label, "about": p.blurb, "start": start(p.name), "params": {k: float(v) for k, v in shown.resolve(p.name).items()}} for p in shown.presets],
        "start": start(),
    }


def kernel(model: CustomModel) -> str:
    """One time step for many neurons at once, in typed arrays.

    ``(n, S, P, I, h, armed, hold, out)`` moves every neuron on and returns how many need care:
    those that fired, listed in ``out``, still stand where they were before a reset.
    """
    d = model.definition
    states, resets = list(model.states), bool(d.reset)
    at = states.index("v")
    helpers = d.equations.helpers
    results = [f for _, f in d.equations.rates]

    def names_in(found: Sequence[Formula]) -> set:
        return set().union(*[f.names for f in found], *[f.names for _, f in needed(found, helpers)])

    def block(found: Sequence[Formula], values: Sequence[str], targets: Sequence[str]) -> str:
        """Compute formulas of the variables in VALUES and put them into TARGETS."""
        used = names_in(found)
        out = [f"const q_{s}={values[k]};" for k, s in enumerate(states) if s in used]
        out += [f"const q_{n}={f.write(JAVASCRIPT)};" for n, f in needed(found, helpers)]
        return "{" + "".join(out) + "".join(f"{t}={f.write(JAVASCRIPT)};" for t, f in zip(targets, found)) + "}"

    n = len(states)
    everything = names_in([*results, *[f for f in (d.level, d.rearm) if f is not None]])
    lines = ["".join(f"const S{k}=S[{k}];" for k in range(n)) + "".join(f"const P{k}=P[{k}];" for k, p in enumerate(model.params) if p.name in everything and p.name != "I"),
             "let c=0;for(let i=0;i<n;i++){"]
    lines.append("".join(f"const q_{p.name}=" + ("I[i];" if p.name == "I" else f"P{k}[i];") for k, p in enumerate(model.params) if p.name in everything))
    lines.append("".join(f"const x{k}=S{k}[i];" for k in range(n)))
    if d.level is not None:
        lines.append("let line;" + block([d.level], [f"x{k}" for k in range(n)], ["line"]))
    if d.refractory is not None:
        lines.append("const share=hold[i]>0?Math.max(0,1-hold[i]/h):1;if(hold[i]>0)hold[i]=Math.max(0,hold[i]-h);")
    stages = {"rk4": 4, "rk2": 2, "euler": 1}[d.method]

    def stage(number: int, step: str) -> None:
        values = [f"x{k}" if number == 1 else f"(x{k}+{step}*k{number - 1}_{k})" for k in range(n)]
        if resets:
            values[at] = f"Math.min({values[at]},line)"
        lines.append("let " + ",".join(f"k{number}_{k}" for k in range(n)) + ";" + block(results, values, [f"k{number}_{k}" for k in range(n)]))
        if d.refractory is not None:
            lines.append(f"k{number}_{at}*=share;")

    stage(1, "")
    if stages >= 2:
        stage(2, "0.5*h")
    if stages == 4:
        stage(3, "0.5*h")
        stage(4, "h")
    for k in range(n):
        change = {1: f"h*k1_{k}", 2: f"h*k2_{k}", 4: f"h/6*(k1_{k}+2*(k2_{k}+k3_{k})+k4_{k})"}[stages]
        lines.append(f"const y{k}=x{k}+{change};")
    if d.level is not None:
        lines.append("let above;" + block([d.level], [f"y{k}" for k in range(n)], ["above"]))
        if resets:
            lines.append(f"if(!(y{at}<above)){{out[c++]=i;continue}}")
        else:
            ready = block([d.rearm], [f"y{k}" for k in range(n)], ["ready"]) if d.rearm is not None else f"ready=y{at}<above;"
            lines.append(f"if(armed[i]){{if(x{at}<line&&y{at}>=above){{armed[i]=0;out[c++]=i}}}}else{{let ready;{ready}if(ready)armed[i]=1}}")
    lines.append("".join(f"S{k}[i]=y{k};" for k in range(n)) + "}return c")
    return "(n,S,P,I,h,armed,hold,out)=>{" + "".join(lines) + "}"


def cell_script(name: str, workspace: Optional[Path] = None, shown: Optional[CellModel] = None) -> str:
    """The model as one JavaScript object: its description, and the functions that run it."""
    shown = shown or find_model(name, workspace)
    model = as_equations(key_of(name)) if not isinstance(shown, CustomModel) and key_of(name) in MODELS else shown
    if not isinstance(model, CustomModel):
        raise ValueError(f"{shown.name} has no equations to run")
    js = model.javascript()
    parts: List[str] = [json.dumps(k) + ":" + json.dumps(v, ensure_ascii=True).replace("<", "\\u003c") for k, v in describe_cell(name, shown, model).items()]
    parts += [f"{k}:" + (f"(x,p)=>{{{js[k]}}}" if js[k] else "null") for k in ("rates", "level", "rearm", "pause")]
    parts.append("reset:[" + ",".join(f"[{k},(x,p)=>{{{code}}}]" for k, code in js["reset"]) + "]")
    parts.append("kernel:" + kernel(model))
    return "{" + ",".join(parts) + "}"


def library_script(extra: Optional[Mapping[str, str]] = None) -> str:
    """Every neuron that comes with NeuroLab, for the browser."""
    ready: Dict[str, str] = {name: cell_script(name) for name in names()}
    ready.update(extra or {})
    return "\"use strict\";(F=>{" + "".join(f"NL.cells[{json.dumps(k)}]={v};\n" for k, v in ready.items()) + "})(NL.F);\n"
