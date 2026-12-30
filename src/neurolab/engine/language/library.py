"""Every neuron model NeuroLab can find: built in, in the library, or in your own files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ...core.packs import find, homes
from ..neurons.cells import ALIASES, MODELS, CellModel
from .custom import CustomModel, from_file, from_text
from .formula import closest

FOLDER = Path(__file__).resolve().parents[2] / "data" / "neurons"
MORE_NAMES = {"ml": "morris-lecar", "morrislecar": "morris-lecar", "fhn": "fitzhugh-nagumo", "fitzhugh": "fitzhugh-nagumo",
              "wb": "wang-buzsaki", "interneuron": "wang-buzsaki", "pyramidal": "cortical", "relay": "thalamic"}


@lru_cache(maxsize=1)
def shelf() -> Dict[str, Path]:
    """Model files that come with NeuroLab, by name. Those of the built-in models are for reading."""
    return {p.stem: p for p in sorted(FOLDER.glob("*.toml"))}


def key_of(name: str) -> str:
    key = str(name).strip().lower().replace("_", "-")
    return ALIASES.get(key) or MORE_NAMES.get(key) or key


def is_known(name: str) -> bool:
    return key_of(name) in MODELS or key_of(name) in shelf()


def names() -> List[str]:
    return [*MODELS, *[n for n in shelf() if n not in MODELS]]


def as_equations(name: str) -> CustomModel:
    """The model as a file of equations, also for the built-in ones."""
    path = shelf()[key_of(name)]
    return from_text(path.read_text(encoding="utf-8"), path.stem)


def own_files(workspace: Optional[Path], what: str = "neuron") -> List[Path]:
    """Your own model files in the workspace's ``models/``: TOML files with a neuron, a network or a brain, and programs in Neuro."""
    return [p for folder in homes(workspace, "models") for p in sorted([*folder.rglob("*.toml"), *folder.rglob("*.neuro")]) if what_is(p) == what]


def what_is(path: Path) -> str:
    """``neuron``, ``network``, ``brain`` or ``""``, from the words in the file."""
    if path.suffix.lower() == ".neuro":
        return "network"
    try:
        if path.stat().st_size > 2_000_000:
            return ""
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
    except OSError:
        return ""
    heads = {line.strip() for line in text.splitlines()}
    if any(line.startswith("equations") for line in heads):
        return "neuron"
    if any(line.startswith("[groups.") for line in heads):
        return "network"
    return "brain" if any(line.startswith("[wiring]") for line in heads) else ""


def find_model(name: str, workspace: Optional[Path] = None) -> CellModel:
    """A model by name, by the path of a file, or by the name of a file in ``models/``."""
    key = key_of(name)
    if key in MODELS:
        return MODELS[key]
    if key in shelf():
        return as_equations(key)
    path = Path(str(name)).expanduser()
    tries = [path]
    if workspace:
        stem = path if path.suffix else path.with_suffix(".toml")
        tries += [Path(workspace) / path, Path(workspace) / "models" / stem]
        packed = find(str(name), workspace, "models")
        tries += [packed] if packed else []
    for file in tries:
        if file.suffix == ".toml" and file.is_file():
            return from_file(file)
    if path.suffix:
        raise KeyError(f"There is no file called {name}")
    known = [*names(), *[p.stem for p in own_files(workspace)]]
    raise KeyError(f"No neuron model called '{name}'.{closest(key, known)} Available: {', '.join(known)}")


def model_of(meta: Mapping[str, Any]) -> CellModel:
    """The model a run was made with. A run keeps its own copy of the equations."""
    if meta.get("definition"):
        return from_text(str(meta["definition"]), str(meta["model"]))
    return find_model(str(meta["model"]))
