"""Environment and toolchain diagnostic engine.

The normal check reads installed versions without importing anything, so it is
instant and cannot be upset by a broken package. ``deep`` starts each package
in a process of its own, which finds the ones that are installed but broken.
"""

import importlib.metadata
import importlib.util
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Optional, Tuple

from .package import packed, pip

SCIENCE = [
    ("numpy", "numpy", "NumPy", "The engine is built on it"),
    ("scipy", "scipy", "SciPy", "Reads MATLAB files; used by most frameworks"),
    ("matplotlib", "matplotlib", "Matplotlib", "Plots in the templates"),
    ("sympy", "sympy", "SymPy", "Equations in Brian 2"),
]

FRAMEWORKS = [
    ("brian2", "brian2", "Brian 2", "ODE spiking neural networks and biophysics"),
    ("neuron", "neuron", "NEURON", "Multicompartment 3D cable simulation"),
    ("nengo", "nengo", "Nengo", "Neural Engineering Framework cognitive models"),
    ("nengo_gui", "nengo-gui", "Nengo GUI", "Browser-based interactive architecture builder"),
    ("snntorch", "snntorch", "snnTorch", "PyTorch-based spiking neural network training"),
    ("neo", "neo", "Neo", "Electrophysiology file formats, such as ABF"),
    ("elephant", "elephant", "Elephant", "Spike-train and LFP analysis"),
    ("jupyterlab", "jupyterlab", "JupyterLab", "Interactive computational notebooks"),
]


@dataclass
class DiagnosticCheck:
    name: str
    category: str
    status: str  # "OK", "WARN", "FAIL"
    version: Optional[str]
    details: str


def installed_version(module: str, package: str) -> Optional[str]:
    """The version of a package, or None. Never imports it."""
    try:
        if importlib.util.find_spec(module) is None:
            return None
    except (ImportError, ValueError):
        return None
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "installed"


@lru_cache(maxsize=1)
def gpu_name() -> Optional[str]:
    """The NVIDIA GPU, asked from its driver. Importing torch would take seconds."""
    tool = shutil.which("nvidia-smi")
    if not tool:
        return None
    try:
        done = subprocess.run([tool, "--query-gpu=name", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=4)
    except (OSError, subprocess.SubprocessError):
        return None
    names = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    return names[0] if done.returncode == 0 and names else None


def compute_status() -> Tuple[bool, str]:
    """Whether PyTorch can use a GPU, and a sentence about it."""
    version = installed_version("torch", "torch")
    gpu = gpu_name()
    if version is None:
        return False, "PyTorch is not installed. snnTorch needs it"
    if not gpu:
        return False, "Runs on the CPU. No NVIDIA graphics card was found"
    if version.endswith("+cpu"):
        return False, f"{gpu} found, but this PyTorch is built for the CPU only"
    return True, f"{gpu} is available"


def _starts(module: str) -> Optional[str]:
    """Import a module in its own process. Returns the error, or None."""
    try:
        done = subprocess.run([sys.executable, "-I", "-c", f"import {module}"], capture_output=True, text=True,
                              timeout=120)
    except subprocess.TimeoutExpired:
        return "did not finish importing within two minutes"
    except OSError as error:
        return str(error)
    if done.returncode == 0:
        return None
    lines = [line for line in done.stderr.strip().splitlines() if line.strip()]
    return lines[-1][:300] if lines else f"stopped with exit code {done.returncode}"


def run_diagnostics(deep: bool = False) -> List[DiagnosticCheck]:
    checks: List[DiagnosticCheck] = []

    is_venv = sys.prefix != sys.base_prefix
    checks.append(DiagnosticCheck(
        name="Python Runtime",
        category="Environment",
        status="OK" if sys.version_info >= (3, 10) else "FAIL",
        version=".".join(map(str, sys.version_info[:3])),
        details=f"{sys.executable} ({'virtual environment' if is_venv else 'inside the application' if packed() else 'system Python'})",
    ))

    cc_path = next((p for p in map(shutil.which, ("gcc", "clang", "cc")) if p), None)
    checks.append(DiagnosticCheck(
        name="C/C++ Compiler",
        category="System Toolchain",
        status="OK" if cc_path else "WARN",
        version=cc_path,
        details="Ready for Brian 2 code generation and NEURON .mod files" if cc_path else
                "No gcc or clang found. NEURON .mod files cannot be compiled, and Brian 2 runs slower",
    ))

    listed = [(row, "Core Scientific Stack") for row in SCIENCE] + [(row, "Neuroscience Toolchain") for row in FRAMEWORKS]
    versions = [installed_version(module, package) for (module, package, _, _), _ in listed]
    errors: List[Optional[str]] = [None] * len(listed)
    if deep:
        with ThreadPoolExecutor(max_workers=4) as pool:
            errors = list(pool.map(lambda pair: _starts(pair[0][0][0]) if pair[1] else None, zip(listed, versions)))
    for ((module, package, label, purpose), category), version, error in zip(listed, versions, errors):
        if version is None:
            status = "FAIL" if module == "numpy" else "WARN"
            details = f"Not installed ({purpose}). Install with `{pip(package)}`"
        elif error:
            status, details = "FAIL", f"Installed, but does not start: {error}"
        else:
            status, details = "OK", purpose
        checks.append(DiagnosticCheck(label, category, status, version, details))

    torch_version = installed_version("torch", "torch")
    checks.append(DiagnosticCheck(
        name="PyTorch & CUDA",
        category="Acceleration",
        status="OK" if torch_version else "WARN",  # running on the CPU is not a fault
        version=torch_version,
        details=compute_status()[1],
    ))
    return checks
