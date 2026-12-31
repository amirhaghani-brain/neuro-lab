"""Process launcher and tool bridge execution manager."""

import os
import platform
import shlex
import shutil
import site
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Sequence

from .calm import your_env
from .deps import format_missing_report, missing_imports, script_imports
from .package import WINDOWS, packed, pip

PYTHON = Path("Scripts/python.exe" if WINDOWS else "bin/python")       # in a virtual environment


def get_default_editor() -> str:
    """Determine researcher's preferred editor, prioritizing LazyVim / Neovim."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if editor:
        return editor

    for candidate in ["nvim", "vim", "micro", "nano", "code", "gedit"]:
        if shutil.which(candidate):
            return candidate
    return "notepad" if WINDOWS else "nano"


def get_editor_name() -> str:
    """Get friendly display name for the configured editor."""
    ed = get_default_editor()
    lazyvim_marker = Path.home() / ".config" / "nvim" / "lazyvim.json"
    if "nvim" in ed or "omarchy-launch-editor" in ed or "lazyvim" in ed.lower():
        if lazyvim_marker.exists():
            return "LazyVim"
        return "Neovim"
    return ed


def python_for(script: Path, workspace: Optional[Path] = None) -> str:
    """The Python that should run a script.

    ``NEUROLAB_PYTHON`` wins. Then a ``.venv`` next to the script or in a folder
    above it, up to the workspace. Then an activated virtual environment, and
    last NeuroLab's own Python. This is what lets an isolated install, such as
    one made by pipx, run scripts that need a project's packages.
    """
    chosen = os.environ.get("NEUROLAB_PYTHON")
    if chosen:
        return shutil.which(chosen) or chosen
    stop = Path(workspace).resolve() if workspace else None
    for folder in Path(script).resolve().parents:
        if folder == Path.home() or folder == folder.parent:
            break
        for name in (".venv", "venv"):
            candidate = folder / name / PYTHON
            if candidate.exists() and os.access(candidate, os.X_OK):
                return _same_or(candidate)
        if stop and folder == stop:
            break
    active = os.environ.get("VIRTUAL_ENV")
    if active and (Path(active) / PYTHON).exists():
        return _same_or(Path(active) / PYTHON)
    return sys.executable


def _same_or(python: Path) -> str:
    """NeuroLab's own interpreter when ``python`` is in the same environment."""
    try:
        if python.parent.parent.resolve() == Path(sys.prefix).resolve():
            return sys.executable
    except OSError:
        pass
    return str(python)


def _beside(python: str, command: str) -> List[str]:
    """How to start a command that was installed together with ``python``, or is on the PATH. Empty when there is none."""
    if WINDOWS:
        # Beside python.exe in a virtual environment, in the folder Scripts otherwise. The word needs an ending such as .exe.
        added = os.path.join(site.USER_BASE or "", f"Python{sys.version_info[0]}{sys.version_info[1]}", "Scripts")
        found = shutil.which(command, path=os.pathsep.join([str(Path(python).parent), str(Path(python).parent / "Scripts"), added])) or shutil.which(command)
        return [found] if found else []
    candidate = Path(python).parent / command
    if candidate.exists():
        return [str(candidate)]
    if python == sys.executable and site.USER_BASE:
        # Packages that were added to the AppImage. Their first line names a folder that was there only once.
        added = Path(site.USER_BASE) / "bin" / command
        if packed() and added.exists():
            return [python, str(added)] if b"python" in added.read_bytes()[:200].split(b"\n")[0] else [str(added)]
    found = shutil.which(command)
    return [found] if found else []


def _start_in_background(name: str, command: List[str], args: List[str], cwd: Path, package: str,
                         settle: float) -> Optional[subprocess.Popen]:
    """Start a server and make sure it survives its first moments."""
    if not command:
        _say(f"{name} is not installed. Install it with: {pip(package)}", bad=True)
        return None
    log = tempfile.TemporaryFile()
    try:
        process = subprocess.Popen([*command, *args], cwd=str(cwd), env=your_env(), stdout=log, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as error:
        _say(f"{name} could not start: {error}", bad=True)
        return None
    try:
        code = process.wait(timeout=settle)
    except subprocess.TimeoutExpired:
        return process
    if code == 0:
        return process  # it handed the file to a server that was already running
    log.seek(0)
    tail = [line for line in log.read().decode("utf-8", "replace").strip().splitlines() if line.strip()][-3:]
    _say(f"{name} stopped at once (exit code {code}). " + " / ".join(tail), bad=True)
    return None


def _say(text: str, bad: bool = False) -> None:
    if sys.stdout.isatty():
        print(f"\033[1;{31 if bad else 36}m{text}\033[0m", flush=True)
    else:
        print(text, flush=True)


def launch_jupyter(target_file: Path, settle: float = 1.5) -> Optional[subprocess.Popen]:
    """Open a notebook in JupyterLab. Returns None if it did not start."""
    target_file = Path(target_file).resolve()
    folder = target_file.parent
    root = folder.parent if folder.name in ("notebooks", "models") else folder
    command = _beside(python_for(target_file), "jupyter")
    return _start_in_background("JupyterLab", command, ["lab", str(target_file)], root, "jupyterlab", settle)


def launch_nengo_gui(target_file: Path, settle: float = 1.5) -> Optional[subprocess.Popen]:
    """Open a model in the Nengo GUI. Returns None if it did not start."""
    target_file = Path(target_file).resolve()
    command = _beside(python_for(target_file), "nengo")
    return _start_in_background("Nengo GUI", command, [str(target_file)], target_file.parent, "nengo-gui", settle)


def compile_mechanisms(folder: Path, python: str) -> bool:
    """Compile NEURON ``.mod`` files if they are new or have changed."""
    sources = sorted(folder.glob("*.mod"))
    if not sources:
        return True
    built = folder / platform.machine()
    results = [p for p in built.glob("*") if p.suffix in (".so", ".dylib") or p.name == "special"]
    # .libs is where older NEURON versions put the library.
    results += list((built / ".libs").glob("*.so"))
    if results and max(p.stat().st_mtime for p in results) >= max(p.stat().st_mtime for p in sources):
        return True
    compiler = _beside(python, "nrnivmodl")
    if not compiler:
        _say(f"{folder.name}/ has NEURON .mod files, but nrnivmodl was not found. Install it with: {pip('neuron')}",
             bad=True)
        return False
    _say(f"Compiling {len(sources)} NEURON .mod file{'s' if len(sources) != 1 else ''}...")
    done = subprocess.run(compiler, cwd=str(folder), env=your_env(), capture_output=True, text=True)
    if done.returncode != 0:
        print((done.stdout + done.stderr).strip()[-3000:])
        _say("The .mod files did not compile, so the model was not started.", bad=True)
        return False
    return True


def run_script_interactive(target_file: Path, args: Sequence[str] = (), *, workspace: Optional[Path] = None,
                           pause: bool = False) -> int:
    """Run a script in the terminal and return its exit code.

    ``pause`` waits for Enter at the end, for callers that redraw the screen.
    """
    target_file = Path(target_file).resolve()
    kind = target_file.suffix.lower()
    code = _run(target_file, kind, list(args), workspace)
    if pause and sys.stdin.isatty():
        try:
            input("\nPress Enter to return to NeuroLab...")
        except (EOFError, KeyboardInterrupt):
            pass
    return code


def _run(target_file: Path, kind: str, args: List[str], workspace: Optional[Path]) -> int:
    if kind == ".ipynb":
        started = launch_jupyter(target_file)
        if started:
            _say(f"{target_file.name} is opening in JupyterLab.")
        return 0 if started else 1
    if kind == ".mod":
        _say(f"{target_file.name} is a mechanism, not a program. Run a script that uses it, and it is compiled for you.",
             bad=True)
        return 1
    if kind not in (".py", ".hoc"):
        _say(f"NeuroLab runs .py, .hoc and .ipynb files, not {kind or 'files without an ending'}.", bad=True)
        return 1

    python = python_for(target_file, workspace)
    if kind == ".py":
        # A missing framework should give a clear, actionable message instead
        # of a raw ModuleNotFoundError traceback from the child process.
        missing = missing_imports(target_file, python)
        if missing:
            _say(format_missing_report(target_file, missing), bad=True)
            if not sys.stdin.isatty():
                return 1
            try:
                reply = input("Run anyway? [y/N]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                reply = ""
            if reply not in ("y", "yes"):
                return 1
        command = [python, str(target_file), *args]
        uses_neuron = "neuron" in script_imports(target_file) or "hoc" in script_imports(target_file)
    else:
        nrniv = _beside(python, "nrniv")
        if not nrniv:
            _say(f"Running .hoc files needs NEURON. Install it with: {pip('neuron')}", bad=True)
            return 1
        command = [*nrniv, str(target_file), "-c", "quit()", *args]
        uses_neuron = True

    if uses_neuron and not compile_mechanisms(target_file.parent, python):
        return 1

    where = "" if python == sys.executable else f"  (with {python})"
    _say(f"Running {target_file.name}{where}")
    started = time.monotonic()
    try:
        code = subprocess.run(command, cwd=str(target_file.parent), env=your_env()).returncode
    except KeyboardInterrupt:
        code = 130
    except OSError as error:
        _say(f"Could not start it: {error}", bad=True)
        return 1
    took = time.monotonic() - started
    _say(f"Finished in {took:.1f} s" if code == 0 else f"Stopped with exit code {code} after {took:.1f} s", bad=code != 0)
    return code


def open_in_editor(target_file: Path, editor_cmd: Optional[str] = None) -> int:
    """Open target file or directory in editor interactively."""
    editor = editor_cmd or get_default_editor()
    cmd_parts = [editor] if WINDOWS and shutil.which(editor) else shlex.split(editor, posix=not WINDOWS)
    cmd = cmd_parts + [str(target_file)]
    cwd_dir = target_file if target_file.is_dir() else target_file.parent
    if not cwd_dir.exists():
        cwd_dir.mkdir(parents=True, exist_ok=True)
    try:
        res = subprocess.run(cmd, cwd=str(cwd_dir), env=your_env())
        return res.returncode
    except Exception as e:
        print(f"\033[1;31m[-] Error launching editor ({editor}): {e}\033[0m")
        # Fallback to direct nvim or nano
        for fallback in ["nvim", "nano", "vi", "notepad"]:
            if shutil.which(fallback):
                print(f"\033[1;33m[!] Falling back to {fallback}...\033[0m")
                try:
                    return subprocess.run([fallback, str(target_file)], cwd=str(cwd_dir), env=your_env()).returncode
                except Exception:
                    continue
        return 1
