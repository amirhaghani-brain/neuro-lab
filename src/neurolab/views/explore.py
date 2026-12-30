"""One page to play with a neuron: move its parameters and see its phase plane, its voltage and its firing change."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict

from .. import __version__
from ..engine.neurons.cells import CellModel
from ..engine.analysis.dynamics import Setting
from .look import dressed
from .report import _escape, embed

HERE = Path(__file__).resolve().parent


def explorer_data(s: Setting, shown: CellModel) -> Dict[str, Any]:
    model = s.model
    params = [{"name": p.name, "low": min(p.low, s.params[p.name]), "high": max(p.high, s.params[p.name]), "unit": _unit(p.unit), "help": p.help,
               "now": s.params[p.name]} for p in model.params]
    presets = [{"name": p.name, "label": p.label, "about": p.blurb, "params": {k: float(v) for k, v in shown.resolve(p.name).items()}} for p in shown.presets]
    start = model.init({k: _one(v) for k, v in {**s.params, "I": 0.0}.items()}, 1)
    return {"version": __version__, "id": shown.id, "name": shown.name, "about": shown.summary, "reference": shown.reference, "unit": _unit(model.current_unit),
            "dt": model.dt, "range": list(model.v_range), "states": list(model.states), "second": model.slow_variable, "params": params, "presets": presets,
            "start": [float(start[n][0]) for n in model.states]}


def _unit(text: str) -> str:
    """As people print it: uA/cm2 becomes µA/cm²."""
    return re.sub(r"\bu(?=[A-Zm])", "µ", text).replace("cm2", "cm²").replace("um2", "µm²")


def _one(value: float) -> Any:
    import numpy as np

    return np.array([float(value)])


def write_explorer(path: Path, s: Setting, shown: CellModel) -> Path:
    js = s.model.javascript()
    body = {k: f"(x,p)=>{{{js[k]}}}" if js[k] else "null" for k in ("rates", "level", "rearm", "pause")}
    resets = ",".join(f"[{k},(x,p)=>{{{code}}}]" for k, code in js["reset"])
    source = "{" + ",".join(f"{k}:{v}" for k, v in body.items()) + f",reset:[{resets}]}}"
    page = dressed((HERE / "explore.html").read_text(encoding="utf-8")).replace("__VERSION__", _escape(__version__))
    page = page.replace("/*__MODEL__*/null", source).replace("__TITLE__", _escape(f"{shown.name} explorer")).replace("__DATA__", embed(explorer_data(s, shown)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
