"""The Studio as an application, the AppImage around it, and how NeuroLab starts itself."""

import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

from neurolab.core import package
from neurolab.studio import app, jobs

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "tools" / "appimage"
EXE = ROOT / "tools" / "windows"
linux = pytest.mark.skipif(package.WINDOWS, reason="only Linux has this")


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "NEUROLAB_APP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    run = tmp_path / "run"
    run.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    return tmp_path


# -- starting itself ---------------------------------------------------------------------------------------

def test_a_file_of_yours_never_takes_the_place_of_pythons_own(tmp_path: Path) -> None:
    for name in ("random.py", "json.py", "numpy.py", "rich.py"):
        (tmp_path / name).write_text("raise SystemExit('the wrong file')\n")
    env = {**os.environ, "PYTHONPATH": package.only_neurolab(tmp_path / "only")}
    done = subprocess.run(package.ourselves("sim", "izhikevich", "--no-save", "--json"), cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert "wrong file" not in done.stdout + done.stderr
    assert done.returncode == 0, done.stderr


def test_another_python_gets_neurolab_and_none_of_its_neighbours(tmp_path: Path) -> None:
    folder = Path(package.only_neurolab(tmp_path))
    assert [p.name for p in folder.iterdir()] == ["neurolab"]
    assert (folder / "neurolab" / "__init__.py").is_file()
    assert package.only_neurolab(tmp_path) == str(folder)


def test_what_a_studio_left_behind_is_removed_and_a_running_one_is_not(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(jobs.tempfile, "tempdir", str(tmp_path))
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    dead, alive, other = (tmp_path / f"neurolab-studio-{n}" for n in (f"{gone.pid}-a", f"{os.getpid()}-b", "letters-c"))
    for folder in (dead, alive, other):
        folder.mkdir()
    jobs._sweep()
    assert not dead.exists() and alive.exists() and other.exists()


# -- one window, that ends the Studio ----------------------------------------------------------------------------

def test_the_window_opens_a_second_start_joins_it_and_closing_ends_it(home: Path, monkeypatch) -> None:
    seen = {}

    def window(link: str) -> subprocess.Popen:
        note = app._note(home / "lab")
        assert package.WINDOWS or stat.S_IMODE(note.stat().st_mode) == 0o600 and stat.S_IMODE(note.parent.stat().st_mode) == 0o700
        again = app.already_open(home / "lab")
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor()).open(again) as page:
            seen["page"] = page.read()
        assert "key=" in link and link != again
        assert json.loads(note.read_text())["key"] not in link + again
        return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.4)"])

    monkeypatch.setattr(app, "open_window", window)
    monkeypatch.setattr(app, "AFTER_CLOSING", 0.3)
    before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGBREAK if package.WINDOWS else signal.SIGHUP)}
    try:
        app.run_app(home / "lab")
    finally:
        for s, what in before.items():
            signal.signal(s, what)
    assert b"<div id=\"app\">" in seen["page"]
    assert not app._note(home / "lab").exists()
    assert app.already_open(home / "lab") == ""


def test_a_run_is_finished_before_the_studio_ends() -> None:
    class Job:
        state = "running"

    class Studio:
        seen = -1e9
        jobs = type("Jobs", (), {"all": {"1": Job()}})()

    closed = subprocess.Popen([sys.executable, "-c", ""])
    closed.wait()
    assert not app._finished(Studio, closed)
    Job.state = "done"
    assert app._finished(Studio, closed)


@linux
def test_no_browser_in_a_box_is_used_as_a_window(home: Path, monkeypatch) -> None:
    folder = home / "bin"
    folder.mkdir()
    snap, real = folder / "chromium", folder / "vivaldi"
    snap.write_text("#!/bin/sh\nexec /snap/bin/chromium \"$@\"\n")
    real.write_text("#!/bin/sh\nexit 0\n")
    for file in (snap, real):
        file.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(app, "FLATPAK", home / "nothing")
    assert app.find_browsers() == [(str(real), home / ".cache" / "neurolab" / "window")]


def _flatpak(place: Path, name: str, does: str) -> Path:
    """What Flatpak leaves for a browser: a start file in a folder that is not on the path."""
    start = place / "exports" / "bin" / name
    start.parent.mkdir(parents=True, exist_ok=True)
    start.write_text(f"#!/bin/sh\n{does}\n")
    start.chmod(0o755)
    return start


@linux
def test_a_browser_from_flatpak_opens_the_window_in_a_folder_that_it_can_see(home: Path, monkeypatch) -> None:
    said = home / "said"
    start = _flatpak(home / "system", "com.google.Chrome", f'echo "$@" > "{said}"')
    monkeypatch.setattr(app, "FLATPAK", home / "system")
    monkeypatch.setenv("PATH", "/nowhere")
    folder = home / ".var" / "app" / "com.google.Chrome" / "cache" / "neurolab" / "window"
    assert app.find_browsers() == [(str(start), folder)]
    monkeypatch.setenv("PATH", os.defpath)
    monkeypatch.setattr(app, "BROWSERS", ())
    assert app.open_window("http://127.0.0.1:1/?key=x") is not None
    assert folder.is_dir()
    assert said.read_text().startswith(f"--app=http://127.0.0.1:1/?key=x --user-data-dir={folder} ")


@linux
def test_your_own_flatpak_comes_first_and_an_installed_command_before_both(home: Path, monkeypatch) -> None:
    monkeypatch.setattr(app, "FLATPAK", home / "system")
    _flatpak(home / "system", "com.google.Chrome", "exit 0")
    own = _flatpak(home / ".local" / "share" / "flatpak", "com.google.Chrome", "exit 0")
    command = home / "bin" / "vivaldi"
    command.parent.mkdir()
    command.write_text("#!/bin/sh\nexit 0\n")
    command.chmod(0o755)
    monkeypatch.setenv("PATH", str(command.parent))
    assert [start for start, _ in app.find_browsers()] == [str(command), str(own)]


@linux
def test_a_browser_that_fails_at_once_leaves_the_window_to_the_next(home: Path, monkeypatch) -> None:
    said = home / "said"
    monkeypatch.setattr(app, "BROWSERS", ())
    monkeypatch.setattr(app, "FLATPAK", home / "system")
    _flatpak(home / "system", "com.google.Chrome", "exit 1")
    assert app.open_window("http://127.0.0.1:1/") is None
    _flatpak(home / "system", "org.chromium.Chromium", f'echo "$@" > "{said}"')
    assert app.open_window("http://127.0.0.1:1/") is not None
    assert "org.chromium.Chromium" in said.read_text()


# -- the menu of the desktop -----------------------------------------------------------------------------------

@linux
def test_the_menu_entry_follows_the_file_and_leaves_no_trace(home: Path, monkeypatch) -> None:
    monkeypatch.setenv("NEUROLAB_APP", str(home / "NeuroLab 100%.AppImage"))
    made = app.add_to_menu()
    assert len(made) == 3 and app.in_menu()
    entry = made[0].read_text()
    assert f'Exec="{home}/NeuroLab 100%%.AppImage" studio --window' in entry
    monkeypatch.setenv("NEUROLAB_APP", str(home / "moved" / "nl.AppImage"))
    app.refresh_menu()
    assert "moved/nl.AppImage" in made[0].read_text()
    assert os.readlink(made[2]) == str(home / "moved" / "nl.AppImage")
    assert set(app.remove_from_menu()) == set(made)
    assert not any(p.exists() or p.is_symlink() for p in made)


@linux
def test_a_lab_command_of_your_own_stays(home: Path, monkeypatch) -> None:
    monkeypatch.setenv("NEUROLAB_APP", str(home / "NeuroLab.AppImage"))
    own = home / ".local" / "bin" / "lab"
    own.parent.mkdir(parents=True)
    own.write_text("mine")
    app.add_to_menu()
    app.remove_from_menu()
    assert own.read_text() == "mine"


def test_signs_with_a_meaning_are_written_as_the_rules_of_menu_entries_ask() -> None:
    assert app._quoted('/a b/$x`"\\%') == '"/a b/\\\\$x\\\\`\\\\"\\\\\\\\%%"'


# -- the AppImage -----------------------------------------------------------------------------------------------

@linux
@pytest.mark.parametrize("called,words,expected", [
    ("./NeuroLab.AppImage", [], "-P -m neurolab studio --window"),
    ("/home/x/.local/bin/lab", [], "-P -m neurolab"),
    ("./NeuroLab.AppImage", ["sim", "hh"], "-P -m neurolab sim hh"),
    ("lab", ["python", "a file.py"], "a file.py"),
    ("./NeuroLab.AppImage", ["pip", "install", "x"], "-P -m pip install x"),
])
def test_the_start_file_understands_how_it_was_called(tmp_path: Path, called, words, expected) -> None:
    shutil.copy(IMAGE / "AppRun", tmp_path)
    python = tmp_path / "python" / "bin" / "python3"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\necho "$*|$PYTHONPATH|$PYTHONUSERBASE|$NEUROLAB_APP"\n')
    python.chmod(0o755)
    env = {"HOME": "/home/x", "PATH": os.environ["PATH"], "ARGV0": called, "APPIMAGE": "/home/x/N.AppImage", "PYTHONPATH": "/of/this/computer"}
    done = subprocess.run([str(tmp_path / "AppRun"), *words], env=env, capture_output=True, text=True)
    assert done.stdout.strip() == f"{expected}||/home/x/.local/share/neurolab/packages|/home/x/N.AppImage"


def test_every_library_in_the_appimage_is_one_exact_file() -> None:
    locked = (IMAGE / "packages.txt").read_text()
    names = {re.sub(r"[-_.]+", "-", n).lower() for n in re.findall(r"^([\w.-]+)==[\w.]+ ", locked, re.M)}
    wanted = re.search(r"^dependencies = \[(.*?)^\]", (ROOT / "pyproject.toml").read_text(), re.M | re.S)[1]
    needs = {re.sub(r"[-_.]+", "-", n).lower() for n in re.findall(r'"([\w.-]+)', wanted)} - {"tomli"}
    assert needs <= names
    assert locked.count("--hash=sha256:") >= len(names)
    assert re.findall(r'"([0-9a-f]{64})"', (IMAGE / "build.py").read_text())


# -- the installer for Windows ------------------------------------------------------------------------------------

def test_windows_shows_the_studio_in_a_browser_that_is_there(home: Path, monkeypatch) -> None:
    monkeypatch.setattr(app, "WINDOWS", True)
    for name in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        monkeypatch.setenv(name, str(home / name))
    assert app.find_browsers() == []
    edge, chrome = home / "PROGRAMFILES(X86)" / "Microsoft/Edge/Application/msedge.exe", home / "Local" / "Google/Chrome/Application/chrome.exe"
    for file in (edge, chrome):
        file.parent.mkdir(parents=True)
        file.write_text("")
    assert app.find_browsers() == [(str(chrome), home / "Local" / "NeuroLab" / "window" / "chrome"), (str(edge), home / "Local" / "NeuroLab" / "window" / "msedge")]
    assert app._note(home / "lab").parent == home / "Local" / "NeuroLab" / "open"
    assert app.add_to_menu() == [] and not app.in_menu()
    monkeypatch.setenv("NEUROLAB_APP", str(home / "lab.exe"))
    assert app.in_menu()


def test_every_library_in_the_installer_is_one_exact_file_and_the_same_as_in_the_appimage() -> None:
    here, there = ({re.sub(r"[-_.]+", "-", n).lower(): v for n, v in re.findall(r"^([\w.-]+)==([\w.]+) ", (folder / "packages.txt").read_text(encoding="utf-8"), re.M)} for folder in (EXE, IMAGE))
    assert here == {**{n: v for n, v in there.items() if n in here}, **{n: v for n, v in here.items() if n not in there}}
    assert set(there) <= set(here)
    assert (EXE / "packages.txt").read_text(encoding="utf-8").count("--hash=sha256:") >= len(here)


def test_the_start_programs_name_their_python_and_hold_the_start_file() -> None:
    import io
    import runpy
    import zipfile

    made = runpy.run_path(str(EXE / "build.py"))["program"](b"MZ launcher", "..\\python\\python.exe")
    assert made.startswith(b"MZ launcher#!<launcher_dir>\\..\\python\\python.exe -I -X utf8\n")
    with zipfile.ZipFile(io.BytesIO(made)) as inside:
        assert inside.read("__main__.py") == (EXE / "start.py").read_bytes()


def test_hints_name_the_file_to_add_packages_to(monkeypatch) -> None:
    monkeypatch.delenv("NEUROLAB_APP", raising=False)
    assert package.pip("neo") == "pip install neo"
    monkeypatch.setenv("NEUROLAB_APP", "/my apps/NeuroLab.AppImage")
    if package.WINDOWS:                                      # the installer puts the word lab on the path
        assert package.pip("neurolab-cli[all]") == 'lab pip install "neurolab-cli[all]"'
        return
    assert package.pip("neurolab-cli[all]") == "'/my apps/NeuroLab.AppImage' pip install \"neurolab-cli[all]\""
