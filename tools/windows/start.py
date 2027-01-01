"""Starts the NeuroLab that the installer put on a Windows computer.

    NeuroLab.exe               opens the Studio in a window of its own
    lab sim hh                 any command of NeuroLab
    lab python file.py         runs a script with the Python in here
    lab pip install X          adds a package, kept apart from the rest of the computer

This file is inside NeuroLab.exe and lab.exe. It does what AppRun does in the AppImage.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.executable).resolve().parents[1]
PYTHON = str(ROOT / "python" / "python.exe")
OWN = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "NeuroLab"


def environment():
    """Settings for the Python of this computer must not reach the one in here."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP")}
    return {**env, "PYTHONUTF8": "1", "PYTHONUSERBASE": str(OWN / "packages"), "NEUROLAB_APP": str(ROOT / "bin" / "lab.exe")}


def in_terminal(words):
    env = environment()
    if words[:1] == ["python"]:
        words = words[1:]
    elif words[:1] == ["pip"]:
        env["PIP_USER"] = "1"                        # an update of NeuroLab replaces its own folder
        words = ["-P", "-m", "pip", *words[1:]]
    else:
        words = ["-P", "-m", "neurolab", *words]
    process = subprocess.Popen([PYTHON, *words], env=env)
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:                    # it got the same Ctrl C, and decides itself
            pass


def in_window(words):
    """Without a terminal. What would be printed goes to a file, and a failure is told."""
    OWN.mkdir(parents=True, exist_ok=True)
    log = OWN / "log.txt"
    with open(log, "w", encoding="utf-8") as out:
        # A console that nobody sees, which everything NeuroLab starts shares. Without it each would open one.
        code = subprocess.call([PYTHON, "-P", "-m", "neurolab", "studio", "--window", *words], cwd=Path.home(), env=environment(),
                               stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    if code:
        import ctypes

        end = "\n".join(log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:])
        ctypes.windll.user32.MessageBoxW(None, f"NeuroLab has stopped.\n\n{end}\n\nThe whole message is in {log}", "NeuroLab", 0x10)
    return code


if __name__ == "__main__":
    sys.exit((in_window if Path(sys.executable).stem.lower() == "pythonw" else in_terminal)(sys.argv[1:]))
