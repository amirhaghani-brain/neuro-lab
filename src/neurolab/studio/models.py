"""Models of the library and of the workspace, ready to run live in the page, with a knob for every number that matters."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ..core.actions import catalogue, locate
from ..engine.networks import circuit as C
from ..engine.networks.circuit import _cell_of
from ..engine.language.custom import CustomModel
from ..engine.language.library import as_equations, find_model
from ..engine.language.neuro import compile_text


def listing(workspace: Path) -> List[Dict[str, Any]]:
    """Every neuron and network, in the order in which they are offered."""
    out = []
    for k in catalogue(workspace):
        if k.sort not in ("cell", "circuit"):
            continue
        mine = bool(k.file) and "neurolab/data" not in Path(str(k.file)).as_posix()
        out.append({"id": k.id, "name": k.name, "about": k.summary, "reference": k.reference, "sort": k.sort, "mine": mine})
    return out


def _written(model: Any) -> Any:
    """The model as equations. A few built-in ones run on faster code, and have their equations in a file beside it."""
    return model if isinstance(model, CustomModel) else as_equations(model.id)


def told_of(model: Any) -> List[Dict[str, Any]]:
    """The equations of a model, line by line, as Neuro would say them."""
    d = _written(model).definition
    out = [{"kind": "rate", "name": k, "text": f.text, "line": 0} for k, f in d.equations.rates]
    out += [{"kind": "helper", "name": k, "text": f.text, "line": 0} for k, f in d.equations.helpers]
    if d.level is not None:
        out.append({"kind": "fire", "name": "", "text": f"v > {d.level.text}", "line": 0, "then": [f"{k} = {f.text}" for k, f in d.reset]})
    return out


def in_neuro(name: str, model: Any, params: Mapping[str, float], push: Optional[float]) -> str:
    """The model as a program that can be read and changed."""
    rows, out = told_of(model), []
    clean = "".join(c if c.isalnum() or c == "_" else "_" for c in name) or "mine"
    rows = [{**r, "text": r["text"].replace("**", "^"), **({"then": [t.replace("**", "^") for t in r["then"]]} if "then" in r else {})} for r in rows]
    out.append(f"neuron {clean}")
    out += [f"  {r['name']}' = {r['text']}" for r in rows if r["kind"] == "rate"]
    out += [f"  {r['name']} = {r['text']}" for r in rows if r["kind"] == "helper"]
    hold = _written(model).definition.refractory
    values = [f"{k} = {v:.6g}" for k, v in params.items() if k != "I"]
    out += ["  " + ", ".join(values[i:i + 4]) for i in range(0, len(values), 4)]
    fire = next((r for r in rows if r["kind"] == "fire"), None)
    if fire:
        pause = f", pause {hold.text}" if hold else ""
        out.append(f"  fire when {fire['text']}" + (f", then {', '.join(fire['then'])}" if fire["then"] else "") + pause)
    else:
        out.append("  fire when v > 0")
    out += ["", "cell A"] + ([f"push A with {push:.6g}"] if push is not None else [])
    return "\n".join(out) + "\n"


def _knob(path: str, label: str, value: float, low: float, high: float, unit: str = "", help: str = "", part: str = "") -> Dict[str, Any]:
    return {"path": path, "label": label, "value": float(value), "low": float(low), "high": float(high), "unit": unit, "help": help, "part": part}


def _around(value: float) -> List[float]:
    if value == 0:
        return [0.0, 1.0]
    return sorted((0.0, 3.0 * value))


def one(workspace: Path, name: str) -> Dict[str, Any]:
    """One model: the program that runs, its knobs, its presets, and its text in Neuro."""
    row = next((m for m in listing(workspace) if m["id"] == name), None)
    if row is None:
        raise KeyError(f"There is no model called '{name}'.")
    if row["sort"] == "cell":
        file = locate(name, workspace)
        model = find_model(str(file) if file else name)
        first = model.resolve(model.presets[0].name) if model.presets else {p.name: p.default for p in model.params}
        program = compile_text(f"cell {name} A\npush A with {first['I']:.6g}", row["name"], workspace / "models")
        told = program.told()
        for key, value in first.items():
            told["spec"]["groups"]["A"]["params"][key] = 0.0 if key == "I" else float(value)
        drive = next(p for p in model.params if p.name == "I")
        knobs = [_knob("push_1.current", "Input current", first["I"], drive.low, drive.high, drive.unit, drive.help, "")]
        knobs += [_knob(f"A.{p.name}", p.name, first[p.name], p.low, p.high, p.unit, p.help, "Its numbers") for p in model.params if p.name != "I"]
        knobs.append(_knob("A.noise", "Noise", 0.0, 0.0, max(1.0, abs(drive.high) / 8), drive.unit, "Random input, like the many small inputs a neuron in the brain gets all the time.", "Its numbers"))
        presets = [{"name": p.name, "label": p.label, "about": p.blurb, "params": {k: float(v) for k, v in model.resolve(p.name).items()}} for p in model.presets]
        return {**row, "program": told, "knobs": knobs, "presets": presets, "neuro": in_neuro(name, model, first, first["I"]), "unit": drive.unit, "states": list(_written(model).states)}
    file = locate(name, workspace) or next(Path(str(k.file)) for k in catalogue(workspace) if k.id == name)
    text = file.read_text(encoding="utf-8")
    if file.suffix == ".neuro":
        told = compile_text(text, row["name"], file.parent).told()
        spec, neuro = told["spec"], text
    else:
        spec, neuro = C.read_circuit(file), ""
        told = {"name": row["name"], "spec": spec, "lines": {}, "shapes": {}, "watch": [], "numbers": [], "seed": 1,
                "equations": {g["neuron"]: told_of(_cell_of(g["neuron"], spec)) for g in spec["groups"].values()}}
    return {**row, "program": told, "knobs": _network_knobs(spec), "presets": [], "neuro": neuro, "file": text, "unit": "", "states": []}


def _network_knobs(spec: Mapping[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for key, g in spec["groups"].items():
        p = next((q for q in _cell_of(g["neuron"], spec).params if q.name == "I"), None)
        if p is not None and not g["each"].get("I"):
            low, high = _around(g["params"].get("I", 0.0))
            out.append(_knob(f"{key}.I", f"Input to {key}", g["params"].get("I", 0.0), min(p.low, low), min(p.high, max(high, (p.high - p.low) * .2)), p.unit, "Steady current into every neuron of this group.", "What drives it"))
    for key, row in spec["background"].items():
        out.append(_knob(f"{key}.rate", f"Background onto {', '.join(row['to'])}", row["rate"], *_around(row["rate"]), "Hz", "Random spikes from outside the network.", "What drives it"))
    for key, row in spec["inputs"].items():
        if isinstance(row.get("rate"), (int, float)):
            out.append(_knob(f"{key}.rate", f"Rate of {key}", row["rate"], *_around(row["rate"]), "Hz", "How often each of these inputs fires.", "What drives it"))
    for key, row in spec["stimuli"].items():
        out.append(_knob(f"{key}.current", f"Push on {', '.join(row['to'])}", row["current"], *_around(row["current"]), "", "A current that you switch on.", "What drives it"))
    for key, row in spec["synapses"].items():
        out.append(_knob(f"{key}.weight", f"{', '.join(row['from'])} to {', '.join(row['to'])}", row["weight"], *_around(row["weight"]), "", "How strong each of these synapses is.", "Its synapses"))
    return out[:24]
