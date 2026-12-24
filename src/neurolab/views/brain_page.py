"""Build the 3D brain page: one file that runs the whole-brain model live."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from .. import __version__
from ..engine import brain
from .report import embed

HERE = Path(__file__).resolve().parent


def model_data(connectome: Optional[np.ndarray] = None, speed: float = 7.0) -> Dict[str, Any]:
    """Everything the browser version of the model needs, taken from the Python one."""
    rs = brain.regions()
    wiring = brain.balance(brain.sketch_connectome() if connectome is None else connectome)
    return {
        "wiring": np.round(wiring, 5).ravel().tolist(),
        "lag": np.rint(brain.distances() / speed).astype(int).ravel().tolist(),
        "back": brain.back_to_front().tolist(), "side": [r.side for r in rs], "alive": [1] * len(rs),
        "rateE": brain.RATE_E, "rateI": brain.RATE_I, "hot": brain.HOT,
        "presets": [{"name": p.name, "label": p.label, "blurb": p.blurb, "params": brain.resolve(p.name)}
                    for p in brain.PRESETS],
    }


def page_data(connectome: Optional[np.ndarray] = None) -> Dict[str, Any]:
    anatomy = brain.anatomy()
    rs = brain.regions()
    where = {(r.name, r.side): r.index for r in rs}
    tracts = [[name, where[(a, s)], where[(b, s)]] for name, _, pairs in brain.TRACTS for a, b in pairs for s in "LR"]
    tracts += [["Corpus callosum", r.index, where[(r.name, "R")]] for r in rs if r.side == "L" and r.lobe != "Deep"]
    return {
        "version": __version__, "own_wiring": connectome is not None, "model": model_data(connectome),
        "regions": [{"id": r.id, "name": r.title, "lobe": r.lobe, "side": r.side, "at": r.center,
                     "role": brain.roles()[r.name]} for r in rs],
        "tracts": tracts, "meshes": anatomy["meshes"], "low": anatomy["low"], "high": anatomy["high"],
        "knobs": [{"name": p.name, "low": p.low, "high": p.high, "step": p.step, "help": p.help, "unit": p.unit}
                  for p in brain.PARAMS if p.name in ("coupling", "drive", "noise", "excite", "inhibit", "tempo")],
    }


def render_brain(connectome: Optional[np.ndarray] = None) -> str:
    page = (HERE / "brain.html").read_text(encoding="utf-8")
    mesh = base64.b64encode((brain.DATA / "brain.mesh.gz").read_bytes()).decode("ascii")
    engine = (HERE / "brain_engine.js").read_text(encoding="utf-8")
    return page.replace("/*__ENGINE__*/", engine).replace("__MESH__", mesh).replace("__DATA__", embed(page_data(connectome)))


def write_brain(path: Path, connectome: Optional[np.ndarray] = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_brain(connectome), encoding="utf-8")
    return path
