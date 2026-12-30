"""A part of the Studio as one file that opens anywhere: the living brain, or what a script shows.

The page uses the Studio's own pictures and pages. Everything that the Studio's
server would answer is packed into the file, so it needs neither NeuroLab nor a
network.
"""

from __future__ import annotations

import base64
import gzip
import json
import webbrowser
from html import escape
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

import numpy as np

from .. import __version__
from ..engine.brains import brain
from ..engine.recording import Recording, plain
from .look import dressed
from .report import embed

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "studio" / "static"
PARTS = ("core/kit.js", "core/math.js", "scene/cells.js", "scene/circuit.js", "scene/lens.js", "scene/neuron3d.js", "scene/scenes3d.js", "scene/brain3d.js",
         "core/panels.js", "core/shell.js", "scene/stage.js", "scene/track.js", "scene/charts.js", "scene/brain_engine.js", "scene/brainlive.js", "core/result.js", "pages/brain.js")


# -- the brain, as the page wants it ----------------------------------------------------------------------------

def brain_head(connectome: Optional[np.ndarray] = None, story: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """What there is to draw and to choose: regions, wires, tracts, states and knobs."""
    head = dict(brain.anatomy())
    roles, regions = brain.roles(), brain.regions()
    head["regions"] = [{**r, "title": regions[i].title, "role": roles.get(r["name"], "")} for i, r in enumerate(head["regions"])]
    wires = brain.sketch_connectome() if connectome is None else np.asarray(connectome, dtype=float)
    least = 0.0 if connectome is None else 0.02 * float(wires.max())      # measured wiring joins nearly everything a little
    head["wires"] = [[int(j), int(i), round(float(wires[i, j]), 4)] for i, j in np.argwhere(wires > least)]
    head["tracts"] = [[name, brain.find_region(f"{side} {a}").index, brain.find_region(f"{side} {b}").index, strength]
                      for name, strength, pairs in brain.TRACTS for a, b in pairs for side in ("left", "right")]
    head["states"] = [{"name": p.name, "label": p.label, "about": p.blurb, "params": brain.resolve(p.name)} for p in brain.PRESETS]
    head["knobs"] = [{"name": p.name, "low": p.low, "high": p.high, "unit": p.unit, "help": p.help, "value": p.default} for p in brain.PARAMS]
    head["back"] = brain.back_to_front().round(5).tolist()
    if connectome is not None:
        head["own"] = True
    if story:
        head["story"] = story
    return head


def brain_model(connectome: Optional[np.ndarray] = None, story: Optional[Dict[str, Any]] = None, speed: float = 7.0) -> Dict[str, Any]:
    """Everything the browser version of the model needs, taken from the Python one."""
    rs = brain.regions()
    wiring = brain.balance(brain.sketch_connectome() if connectome is None else connectome)
    presets = [{"name": p.name, "label": p.label, "blurb": p.blurb, "params": brain.resolve(p.name)} for p in brain.PRESETS]
    if story:  # this brain was built from a recipe, so its first state is the one that was tested
        first = brain.preset(story["state"])
        presets = [{"name": first.name, "label": first.label, "blurb": first.blurb + " This is the state that was tested.", "params": story["params"]},
                   *[p for p in presets if p["name"] != first.name]]
    return {
        "wiring": np.round(wiring, 5).ravel().tolist(),
        "lag": np.rint(brain.distances() / speed).astype(int).ravel().tolist(),
        "back": brain.back_to_front().tolist(), "side": [r.side for r in rs], "alive": [1] * len(rs),
        "rateE": brain.RATE_E, "rateI": brain.RATE_I, "hot": brain.HOT, "presets": presets,
    }


# -- one file ---------------------------------------------------------------------------------------------------

def _text(data: Any) -> bytes:
    return json.dumps(plain(data), separators=(",", ":"), ensure_ascii=False).encode()


def _page(title: str, files: Mapping[str, bytes], packed: Mapping[str, bytes] = {}, **more: Any) -> str:
    """``files`` are packed here. ``packed`` already are."""
    held = {name: base64.b64encode(gzip.compress(data, 6, mtime=0)).decode("ascii") for name, data in files.items()}
    held.update({name: base64.b64encode(data).decode("ascii") for name, data in packed.items()})
    style = "\n".join((STATIC / name).read_text(encoding="utf-8") for name in ("studio.css",))
    parts = "\n".join((STATIC / name).read_text(encoding="utf-8") for name in PARTS)
    page = dressed((HERE / "alone.html").read_text(encoding="utf-8"), maths=True)
    for mark, text in (("__TITLE__", escape(title)), ("__VERSION__", escape(__version__)), ("__STYLE__", style), ("__PARTS__", parts),
                       ("__GIVEN__", embed({"files": held, **more}))):
        page = page.replace(mark, text)
    return page


def _anatomy() -> Dict[str, bytes]:
    return {"/brain/mesh": (brain.DATA / "brain.mesh.gz").read_bytes(), "/brain/scan": (brain.DATA / "brain.scan.gz").read_bytes()}


def render_brain(connectome: Optional[np.ndarray] = None, story: Optional[Dict[str, Any]] = None) -> str:
    files = {"/brain/head.json": _text(brain_head(connectome, story)), "/brain/model.json": _text(brain_model(connectome, story))}
    return _page(story["title"] if story else "The living brain", files, _anatomy(), page="brain")


def write_brain(path: Path, connectome: Optional[np.ndarray] = None, story: Optional[Dict[str, Any]] = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_brain(connectome, story), encoding="utf-8")
    return path


def shape_data(name: str, seed: int) -> Dict[str, Any]:
    """The branches of a grown neuron, for drawing."""
    from ..engine.neurons.morph import grow

    s = grow(name, seed)
    return {"x": s.points.round(1).tolist(), "r": s.radius.round(2).tolist(), "up": s.parent.tolist(), "part": s.part.tolist(), "path": s.path.round(1).tolist()}


def render_shown(recs: Sequence[Recording], charts: Sequence[Mapping[str, Any]] = (), title: str = "") -> str:
    """Moving pictures and charts of a script as one page."""
    from ..engine import stage
    from ..engine.analysis.panels import of_recording
    from ..engine.neurons.morph import GROWN

    files: Dict[str, bytes] = {}
    packed: Dict[str, bytes] = {}
    tracks, drawn = [], [dict(c) for c in charts]
    for rec in recs:
        if not stage.can_show(rec):
            drawn += of_recording(rec)
            continue
        head, frames, tail = stage.scene(rec)
        at = f"/shown/{len(tracks) + 1}"
        files.update({f"{at}.json": _text(head), f"{at}.bin": frames, f"{at}.end": _text(tail)})
        name = str(head.get("title") or rec.name)
        tracks.append([name if name not in [t[0] for t in tracks] else f"{name} ({len(tracks) + 1})", at])
        if head["kind"] == "brain":
            files["/brain/head.json"] = _text(brain_head())
            packed.update(_anatomy())
        if head["kind"] == "network":
            files.update({f"/shape/{kind.replace(' ', '%20')}/{seed}": _text(shape_data(kind, seed)) for kind in GROWN for seed in (1, 2, 3)})
    if not tracks and not drawn:
        raise ValueError("There is nothing to show. Give a result, or make a chart with neurolab.plot first")
    return _page(title or (recs[0].name if recs else "Charts"), files, packed, tracks=tracks, charts=plain(drawn))


def open_page(recs: Sequence[Recording], charts: Sequence[Mapping[str, Any]] = (), title: str = "", browser: bool = True) -> Path:
    """Write the page into the results folder and open it."""
    from ..core.workspace import find_workspace

    folder = find_workspace().path / "results"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "shown.html"
    path.write_text(render_shown(recs, charts, title), encoding="utf-8")
    if browser:
        webbrowser.open(path.as_uri())
    return path
