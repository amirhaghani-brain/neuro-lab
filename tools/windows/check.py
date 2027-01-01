"""Try the installer on a real Windows: install, use, open the window, close it, take it out again.

    python tools/windows/check.py NeuroLab-VERSION-Setup.exe PICTURES

It changes the computer it runs on, so it is meant for one that is thrown away afterwards.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import urllib.request
import winreg
from pathlib import Path
from time import monotonic, sleep

LOCAL = Path(os.environ["LOCALAPPDATA"])
HOME = LOCAL / "Programs" / "NeuroLab"
OWN = LOCAL / "NeuroLab"
WORK = Path.home() / "neuro-lab"
SCRIPT = "import subprocess, sys, neurolab, numpy, h5py, time\nprint('Größe ✓ ▍', numpy.__version__, neurolab.__file__, flush=True)\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\ntime.sleep(300)\n"


def step(text: str) -> None:
    print(f"[{monotonic() - BEGAN:5.0f} s] {text}", flush=True)


def run(*words: object, wait: float = 300.0, ok: bool = True, **more: object) -> str:
    done = subprocess.run([str(w) for w in words], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait, **more)
    if ok and done.returncode:
        sys.exit(f"{words} ended with {done.returncode}\n{done.stdout}\n{done.stderr}")
    return done.stdout + done.stderr


def path_of_person() -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            return winreg.QueryValueEx(key, "Path")[0].rstrip(";")
        except FileNotFoundError:
            return ""


def until(what: str, true, most: float) -> float:
    began = monotonic()
    while not true():
        if monotonic() - began > most:
            log = OWN / "log.txt"
            sys.exit(f"Waited {most:.0f} s for this: {what}\n{log.read_text(encoding='utf-8', errors='replace') if log.exists() else ''}")
        sleep(0.25)
    return monotonic() - began


def processes(part: str) -> list:
    """The numbers of the processes whose command line holds PART."""
    out = run("powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID } | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }")
    return [int(line.split()[0]) for line in out.splitlines() if part.lower() in line.lower()]


def windows() -> list:
    """The titles of the windows that can be seen."""
    found = []
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def one(handle, _):
        text = ctypes.create_unicode_buffer(300)
        user.GetWindowTextW(ctypes.c_void_p(handle), text, 300)
        if user.IsWindowVisible(ctypes.c_void_p(handle)) and text.value:
            found.append((handle, text.value))
        return True

    user.EnumWindows(one, None)
    return found


def ours() -> list:
    return [(h, t) for h, t in windows() if "neurolab" in t.lower() and "check" not in t.lower()]


def fits() -> None:
    """The whole window can be seen, beside a border of a few points that Windows does not draw."""
    from ctypes import wintypes

    free, window = wintypes.RECT(), wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(free), 0)
    ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(ours()[0][0]), ctypes.byref(window))
    said = [(r.left, r.top, r.right, r.bottom) for r in (window, free)]
    assert window.left >= free.left - 12 and window.top >= free.top - 12 and window.right <= free.right + 12 and window.bottom <= free.bottom + 12, said
    print("The window and the screen:", said)


def picture(name: str) -> None:
    from PIL import ImageGrab

    ImageGrab.grab().save(PICTURES / f"{name}.png")


def ask(what: str, given: object = None) -> dict:
    note = json.loads(next((OWN / "open").glob("*.json")).read_text(encoding="utf-8"))
    link = urllib.request.Request(f"http://127.0.0.1:{note['port']}/api/{what}", None if given is None else json.dumps(given).encode(),
                                  {"X-NeuroLab": "1", "Cookie": f"neurolab_{note['port']}={note['key']}", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(link, timeout=60) as answer:
        return json.loads(answer.read())


def job(number: str) -> dict:
    return next(j for j in ask("jobs")["jobs"] if j["id"] == number)


def main() -> None:
    before = path_of_person()
    odd = LOCAL / "Zoé Müller" / "Neuro Lab"
    subprocess.run(f'"{SETUP}" /S /D={odd}', check=True, timeout=600)
    step(f"Installed into a folder with spaces and accents: {run(odd / 'bin' / 'lab.exe', '--version').strip()}")
    subprocess.run(f'"{odd}\\uninstall.exe" /S _?={odd}', check=True, timeout=300)
    assert [p.name for p in odd.iterdir()] == ["uninstall.exe"], [str(p) for p in odd.rglob("*")][:20]
    assert path_of_person() == before, (before, path_of_person())

    subprocess.run([SETUP, "/S"], check=True, timeout=600)
    step(f"Installed: {sum(f.stat().st_size for f in HOME.rglob('*') if f.is_file()) / 1e6:.0f} MB")
    assert path_of_person().endswith(str(HOME / "bin")), path_of_person()
    link = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "NeuroLab.lnk"
    assert link.is_file(), "It is not in the Start menu"

    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")} | {"PYTHONPATH": r"C:\of\this\computer"}
    env["PATH"] = str(HOME / "bin") + os.pathsep + env.get("PATH", env.get("Path", ""))
    WORK.mkdir(exist_ok=True)
    say = dict(cwd=WORK, env=env, shell=True)
    step(run("lab", "--version", **say).strip())
    print(run("lab", "sim", "izhikevich", "chattering", **say))
    print(run("lab", "doctor", ok=False, **say))
    print(run("lab", "python", "-c", "import scipy, h5py, neo, matplotlib.pyplot, sys; print(sys.version, sys.path)", **say))
    run("lab", "pip", "install", "cowsay", **say)
    where = run("lab", "python", "-c", "import cowsay; print(cowsay.__file__)", **say).strip()
    assert str(OWN / "packages").lower() in where.lower(), where
    step(f"A package was added: {where}")

    others = {h for h, _ in windows()}
    subprocess.Popen(["cmd", "/c", "start", "", str(link)])
    took = until("the Studio", lambda: list((OWN / "open").glob("*.json")) if (OWN / "open").is_dir() else False, 90)
    step(f"The Studio runs after {took:.1f} s: {ask('state')['version']}")
    took = until("its window", ours, 60)
    step(f"The window is there after another {took:.1f} s: {ours()}")
    sleep(12)
    picture("1-first-start")
    fits()
    fresh = [(h, t) for h, t in windows() if h not in others]
    print(fresh)
    assert not [t for _, t in fresh if t.lower().endswith((".exe", "cmd"))], "A black window opened"

    did = ask("command", {"command": "sim gamma"})["id"]
    took = until("a simulation", lambda: job(did)["state"] not in ("waiting", "running"), 120)
    assert job(did)["state"] == "done", job(did)
    step(f"A simulation of 200 neurons ran in the Studio in {took:.1f} s")
    (WORK / "scripts").mkdir(exist_ok=True)
    did = ask("script", {"text": SCRIPT, "name": "check"})["id"]
    until("a script", lambda: "Größe ✓ ▍" in job(did)["text"] or job(did)["state"] == "failed", 60)
    print(job(did)["text"])
    assert processes("time.sleep(300)"), "The script did not start its own process"
    ask("stop", {"id": did})
    until("the end of a script and of what it started", lambda: not processes("time.sleep(300)"), 15)
    step("A script ran, and was stopped with everything it had started")
    picture("2-after-a-run")

    subprocess.run([HOME / "NeuroLab.exe"], timeout=60, check=True)
    step(f"A second start joined the first: {len(ours())} windows, {len(list((OWN / 'open').glob('*.json')))} Studio")

    for handle, _ in ours():
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), 0x10, None, None)
    took = until("the end of the Studio", lambda: not processes(str(HOME / "python")), 200)
    step(f"All windows closed, and the Studio ended {took:.0f} s later")
    assert not list((OWN / "open").glob("*.json")), "It left its note"
    print((OWN / "log.txt").read_text(encoding="utf-8", errors="replace"))

    # Many computers have only Edge.
    subprocess.Popen([HOME / "NeuroLab.exe"], env={**os.environ, "PROGRAMFILES": r"C:\nothing", "PROGRAMW6432": r"C:\nothing"})
    took = until("its window in Edge", ours, 60)
    until("Edge", lambda: processes(str(OWN / "window" / "msedge")), 10)
    step(f"With Edge, the window is there after {took:.1f} s")
    sleep(12)
    picture("3-with-edge")
    fits()
    print([(h, t) for h, t in windows() if h not in others])
    for handle, _ in ours():
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), 0x10, None, None)
    took = until("the end of the Studio", lambda: not processes(str(HOME / "python")), 200)
    step(f"The window of Edge closed, and the Studio ended {took:.0f} s later")
    left = [p.name for p in Path(os.environ["TEMP"]).glob("neurolab-studio-*")]
    assert not left, f"It left {left}"

    subprocess.run([SETUP, "/S"], check=True, timeout=600)
    step(f"Installed again over it: {run('lab', '--version', **say).strip()}")
    subprocess.run(f'"{HOME}\\uninstall.exe" /S _?={HOME}', check=True, timeout=300)
    assert not HOME.exists() or not any(p.name != "uninstall.exe" for p in HOME.iterdir()), list(HOME.iterdir())
    assert path_of_person() == before and not link.exists() and WORK.is_dir()
    step("Taken out again. The project folder is still there")


if __name__ == "__main__":
    BEGAN = monotonic()
    SETUP, PICTURES = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2])
    PICTURES.mkdir(parents=True, exist_ok=True)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
