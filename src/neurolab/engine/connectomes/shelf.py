"""Where wiring diagrams are: your own in ``connectomes/`` of a project, published ones once for all projects."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional

from ...core.packs import homes
from ..language.formula import closest
from .diagram import Connectome
from .sources import PUBLISHED
from .tables import ENDINGS, open_diagram

FOLDER = "connectomes"
_open: Dict[str, Any] = {}               # the last few, because the brain of the fly takes a second to read


def home(workspace: Optional[Path]) -> Path:
    return Path(workspace or Path.cwd()) / FOLDER


def own(workspace: Optional[Path]) -> List[Path]:
    """Your own diagrams, and those of the packs in the project."""
    return [p for folder in homes(Path(workspace or Path.cwd()), FOLDER) for p in sorted(folder.glob("*.npz"))]


def whereis(name: str, workspace: Optional[Path] = None) -> Path:
    """The file that a name stands for: a file, a diagram of the project, or a published one that was fetched."""
    path = Path(name).expanduser()
    for p in (path, *([Path(workspace) / name] if workspace else [])):
        if p.suffix.lower() in ENDINGS and p.is_file():
            return p
    key = name.strip()
    mine = {p.stem.lower(): p for p in reversed(own(workspace))}
    if key.lower() in mine:
        return mine[key.lower()]
    if key.lower() in PUBLISHED:
        found = PUBLISHED[key.lower()]
        if not found.here:
            raise LookupError(f"'{found.name}' has not been fetched yet. Get it with: lab connectome get {found.name}")
        return found.path
    if path.suffix:
        raise LookupError(f"There is no file at {name}")
    raise LookupError(f"There is no wiring diagram called '{name}'.{closest(key, [*mine, *PUBLISHED])} Run `lab connectome` to list them.")


def open_connectome(name: str, workspace: Optional[Path] = None) -> Connectome:
    path = whereis(name, workspace)
    stamp = path.stat()
    key = str(path.resolve())
    mark = (stamp.st_mtime_ns, stamp.st_size)
    if key in _open and _open[key][0] == mark:
        _open[key] = _open.pop(key)
        return _open[key][1]  # type: ignore[no-any-return]
    got = open_diagram(path)
    if path.suffix == ".npz" and got.name != path.stem:
        got = replace(got, name=path.stem)
    _open[key] = (mark, got)
    while len(_open) > 3:
        _open.pop(next(iter(_open)))
    return got


def named(name: str) -> str:
    """A name that is safe as a file and in every command."""
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z][\w-]{0,59}", name):
        raise ValueError(f"'{name}' cannot be the name of a diagram. Use letters, digits, - and _, beginning with a letter")
    if name.lower() in PUBLISHED:
        raise ValueError(f"'{name}' is the name of a published diagram. Choose another, so nobody mixes them up")
    return name


def keep_own(c: Connectome, name: str, workspace: Optional[Path], force: bool = False) -> Path:
    """Save a diagram in the project."""
    name = named(name)
    path = home(workspace) / f"{name}.npz"
    if path.exists() and not force:
        raise ValueError(f"You already have a diagram called '{name}'. Choose another name, or add --force to replace it")
    return replace(c, name=name).save(path)


__all__ = ["FOLDER", "home", "keep_own", "named", "open_connectome", "own", "whereis"]
