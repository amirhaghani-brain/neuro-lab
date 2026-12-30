"""How NeuroLab was installed, and how it starts itself again."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import List

PACKAGE = Path(__file__).resolve().parents[1]


def packed() -> str:
    """The AppImage that this NeuroLab runs from, or nothing."""
    return os.environ.get("NEUROLAB_APP", "")


def pip(*packages: str) -> str:
    """What to type to add a package to this NeuroLab."""
    names = " ".join(f'"{p}"' if "[" in p else p for p in packages)
    return f"{shlex.quote(packed())} pip install {names}" if packed() else f"pip install {names}"


def ourselves(*words: str) -> List[str]:
    """The words that start NeuroLab's own command line in a process of its own."""
    return [sys.executable, str(PACKAGE / "__main__.py"), *words]


def only_neurolab(scratch: Path) -> str:
    """A folder that holds NeuroLab and nothing else, for ``PYTHONPATH``.

    The folder NeuroLab is installed in holds other packages as well. On the path
    of another Python they would take the place of that Python's own NumPy.
    """
    folder = scratch / "path"
    if not folder.is_dir():
        folder.mkdir(parents=True)
        (folder / PACKAGE.name).symlink_to(PACKAGE, target_is_directory=True)
    return str(folder)


__all__ = ["PACKAGE", "only_neurolab", "ourselves", "packed", "pip"]
