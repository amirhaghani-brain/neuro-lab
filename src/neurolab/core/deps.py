"""Detect missing imports for a script before running it.

Running a model whose framework is not installed used to surface a raw
``ModuleNotFoundError`` traceback. This module parses a script's imports and
reports which ones are not importable, together with an install hint, so
``neurolab run`` can explain the problem instead of crashing.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .package import pip

# Import name -> pip package name, for packages this field commonly uses.
PACKAGE_HINTS: Dict[str, str] = {
    "neurolab": "neurolab-cli",
    "brian2": "brian2",
    "neuron": "neuron",
    "hoc": "neuron",
    "nengo": "nengo",
    "nengo_gui": "nengo-gui",
    "snntorch": "snntorch",
    "torch": "torch",
    "torchvision": "torchvision",
    "neo": "neo",
    "elephant": "elephant",
    "quantities": "quantities",
    "jupyterlab": "jupyterlab",
    "matplotlib": "matplotlib",
    "numpy": "numpy",
    "scipy": "scipy",
    "sympy": "sympy",
    "pandas": "pandas",
    "seaborn": "seaborn",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "h5py": "h5py",
    "numba": "numba",
    "networkx": "networkx",
    "tqdm": "tqdm",
    "yaml": "PyYAML",
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "pyabf": "pyabf",
    "pynwb": "pynwb",
    "spikeinterface": "spikeinterface",
    "mne": "mne",
    "nibabel": "nibabel",
    "nilearn": "nilearn",
    "pyNN": "PyNN",
    "netpyne": "netpyne",
    "norse": "norse",
    "bindsnet": "bindsnet",
}

# Frameworks that ship with the package's optional "all" extra.
NEURO_FRAMEWORKS = {
    "brian2", "neuron", "nengo", "nengo_gui", "snntorch",
    "neo", "elephant", "jupyterlab",
}

_CATCHES_IMPORT = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


def _required(nodes: List[ast.stmt]) -> Iterator[ast.stmt]:
    """Walk statements, leaving out imports the script can do without."""
    for node in nodes:
        if isinstance(node, ast.Try):
            names = {n.id for h in node.handlers if h.type for n in ast.walk(h.type) if isinstance(n, ast.Name)}
            optional = any(h.type is None for h in node.handlers) or bool(names & _CATCHES_IMPORT)
            if not optional:
                yield from _required(node.body)
            yield from _required(node.orelse + node.finalbody)
        elif isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
            yield from _required(node.orelse)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        else:
            for name in ("body", "orelse", "finalbody", "handlers", "cases"):
                inner = getattr(node, name, None)
                if isinstance(inner, list):
                    yield from _required(inner)


def script_imports(path: Path) -> List[str]:
    """Return the sorted set of top-level modules a script needs."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8", errors="ignore"))
    except (OSError, SyntaxError, ValueError):
        return []

    modules = set()
    for node in _required(tree.body):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return sorted(modules)


def is_importable(module: str) -> bool:
    if module in sys.builtin_module_names or module in sys.stdlib_module_names:
        return True
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def is_neighbour(module: str, script: Path) -> bool:
    """True when the script imports a file or folder that sits next to it."""
    folder = Path(script).resolve().parent
    return (folder / f"{module}.py").is_file() or any((folder / module).glob("*.py"))


def missing_imports(path: Path, python: Optional[str] = None) -> List[str]:
    """Return the modules a script needs that ``python`` cannot import."""
    wanted = [m for m in script_imports(path) if not is_neighbour(m, path)]
    if python is None or Path(python) == Path(sys.executable):
        return [m for m in wanted if not is_importable(m)]
    if not wanted:
        return []
    ask = ("import importlib.util as u, json, sys\n"
           "print(json.dumps([m for m in json.loads(sys.argv[1]) if m not in sys.stdlib_module_names "
           "and u.find_spec(m) is None]))")
    try:
        # -I keeps files in the current folder from standing in for real modules.
        done = subprocess.run([python, "-I", "-c", ask, json.dumps(wanted)], capture_output=True, text=True, timeout=30)
        return [m for m in json.loads(done.stdout) if m in wanted]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []  # cannot tell, so let the script speak for itself


def install_hint(module: str) -> str:
    """Return a ``pip install`` hint, or advice when the package is not known.

    A module's name is not always its package's name, and guessing can install
    a stranger's look-alike package, so unknown names get no command.
    """
    if module in PACKAGE_HINTS:
        return pip(PACKAGE_HINTS[module])
    return "not a package NeuroLab knows. Check the spelling, or which package provides it"


def format_missing_report(path: Path, missing: List[str]) -> str:
    """Human-readable, actionable report for missing dependencies."""
    lines = [f"{Path(path).name} needs packages that are not installed:"]
    for module in missing:
        lines.append(f"  {module}  ->  {install_hint(module)}")
    if any(m in NEURO_FRAMEWORKS for m in missing):
        lines.append("")
        lines.append(f"Install the whole neuroscience stack with:  {pip('neurolab-cli[all]')}")
    return "\n".join(lines)
