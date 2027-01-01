"""The Studio as an application: a window of its own, one at a time, that ends when it is closed."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import urllib.request
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Dict, List, Optional, Tuple

from ..core.calm import your_env
from ..core.package import PACKAGE, WINDOWS, packed

BROWSERS = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "brave-browser", "brave", "microsoft-edge-stable", "microsoft-edge", "vivaldi-stable", "vivaldi")
FLATPAKS = ("com.google.Chrome", "org.chromium.Chromium", "com.brave.Browser", "com.microsoft.Edge", "com.vivaldi.Vivaldi")
WINDOWS_BROWSERS = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe", "BraveSoftware/Brave-Browser/Application/brave.exe", "Vivaldi/Application/vivaldi.exe")
FLATPAK = Path("/var/lib/flatpak")      # what is installed for everybody; what one person installed is in their own data folder
AFTER_CLOSING = 90.0       # seconds without a word from any page before the Studio ends, once its own window is closed
AFTER_SILENCE = 900.0      # the same for a page in an ordinary browser, which may put a hidden page to sleep


def _home(name: str, usual: str) -> Path:
    return Path(os.environ.get(name) or Path.home() / usual)


def _own_windows() -> Path:
    """What NeuroLab keeps for itself on Windows. The folder above it is this person's alone."""
    return _home("LOCALAPPDATA", "AppData/Local") / "NeuroLab"


# -- one at a time -----------------------------------------------------------------------------------------

def _note(workspace: Path) -> Optional[Path]:
    """Where a running Studio writes down how to reach it. The folder is this person's alone, and it is empty after a restart."""
    name = f"{sha256(str(workspace).encode()).hexdigest()[:16]}.json"
    if WINDOWS:
        return _own_windows() / "open" / name
    own = os.environ.get("XDG_RUNTIME_DIR")
    if not own or not Path(own).is_dir():
        return None
    return Path(own) / "neurolab" / name


def write_note(workspace: Path, port: int, key: str) -> None:
    path = _note(workspace)
    if path is None:
        return
    path.parent.mkdir(mode=0o700, parents=WINDOWS, exist_ok=True)
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
        json.dump({"port": port, "key": key, "pid": os.getpid()}, out)


def drop_note(workspace: Path) -> None:
    path = _note(workspace)
    try:
        if path is not None and json.loads(path.read_text(encoding="utf-8")).get("pid") == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        pass


def already_open(workspace: Path) -> str:
    """A link into the Studio that is open for this workspace, or nothing."""
    path = _note(workspace)
    try:
        assert path is not None
        note = json.loads(path.read_text(encoding="utf-8"))
        port, key = int(note["port"]), str(note["key"])
        ask = urllib.request.Request(f"http://127.0.0.1:{port}/api/ticket", b"{}", {"X-NeuroLab": "1", "Cookie": f"neurolab_{port}={key}", "Content-Type": "application/json"})
        # Never through a proxy: this computer is talking to itself.
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=3) as answer:
            return f"http://127.0.0.1:{port}/?key={json.loads(answer.read())['ticket']}"
    except (AssertionError, OSError, ValueError, KeyError):
        return ""


# -- the window --------------------------------------------------------------------------------------------

def find_browsers() -> List[Tuple[str, Path]]:
    """The browsers that can show one page as a window of its own, each with the folder for what that window keeps.

    A browser from Flatpak has no command on the path, and sees only its own folder of the home folder. A Snap cannot do it.
    """
    found = []
    if WINDOWS:                                              # Edge comes with it
        for name in WINDOWS_BROWSERS:
            for place in filter(None, map(os.environ.get, ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"))):
                if (Path(place) / name).is_file():
                    found.append((str(Path(place) / name), _own_windows() / "window" / Path(name).stem))
                    break
        return found
    for name in BROWSERS:
        path = shutil.which(name)
        if path and not os.path.realpath(path).startswith("/snap/") and not _is_snap(path):
            found.append((path, _home("XDG_CACHE_HOME", ".cache") / "neurolab" / "window"))
    for name in FLATPAKS:
        for place in (_home("XDG_DATA_HOME", ".local/share") / "flatpak", FLATPAK):
            start = place / "exports" / "bin" / name
            if os.access(start, os.X_OK):
                found.append((str(start), Path.home() / ".var" / "app" / name / "cache" / "neurolab" / "window"))
                break
    return found


def _is_snap(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            start = f.read(2000)
        return start[:2] == b"#!" and b"/snap/" in start
    except OSError:
        return True


def _size(wide: int = 1440, high: int = 900) -> List[str]:
    """How large the window is. On Windows nobody moves a window that is larger than the screen, so it is made to fit."""
    if not WINDOWS:
        return [f"--window-size={wide},{high}"]
    import ctypes
    from ctypes import wintypes

    free = wintypes.RECT()                                   # without the taskbar, and as large as things look, not as many points as it has
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(free), 0)  # type: ignore[attr-defined]
    across, down = free.right - free.left, free.bottom - free.top
    if across <= 0 or down <= 0:
        return [f"--window-size={wide},{high}"]
    wide, high = min(wide, across), min(high, down)
    return [f"--window-size={wide},{high}", f"--window-position={free.left + (across - wide) // 2},{free.top + (down - high) // 2}"]


def open_window(link: str) -> Optional[subprocess.Popen]:
    """Open the page without the bars of a browser. Nothing of the person's own browser is touched or read."""
    for browser, profile in find_browsers():
        try:
            profile.mkdir(parents=True, exist_ok=True)
            window = subprocess.Popen([browser, f"--app={link}", f"--user-data-dir={profile}", "--class=NeuroLab", *_size(), "--no-first-run", "--no-default-browser-check",
                                       "--disable-background-mode", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--password-store=basic"],
                                      env=your_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            continue
        try:
            if not window.wait(1.5):
                return window
        except subprocess.TimeoutExpired:
            return window
    return None                                              # none is there, or each ended with an error at once: another way is needed


def open_tab(link: str) -> bool:
    import webbrowser

    try:
        return webbrowser.open(link)
    except webbrowser.Error:
        return False


def run_app(workspace: Path, at: str = "") -> None:
    """Open the window and stay until it is closed. A second start shows the Studio that is open already."""
    from .server import address, serve

    workspace = Path(workspace).resolve()
    refresh_menu()
    link = already_open(workspace)
    if link:
        print(f"NeuroLab is open already for {workspace}. It gets another window.")
        if open_window(link) is None:
            open_tab(link)
        return
    server, studio = serve(workspace)
    write_note(studio.workspace, server.server_address[1], studio.key)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()

    def leave(*_: Any) -> None:
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGBREAK" if WINDOWS else "SIGHUP"):
        signal.signal(getattr(signal, name), leave)
    window = None
    try:
        window = open_window(address(server, studio, at, once=True))
        if window is None and not open_tab(address(server, studio, at, once=True)):
            print(f"No browser could be opened. Copy this address into one:\n  {address(server, studio, at)}")
        print(f"NeuroLab Studio is open for {workspace}\nIt stops when you close its window, or with Ctrl C here.", flush=True)
        studio.seen = monotonic()
        while not _finished(studio, window):
            sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        if window is not None and window.poll() is None:
            window.terminate()
        drop_note(studio.workspace)
        server.shutdown()
        server.server_close()
        studio.canvases.close()
        studio.jobs.close()


def _finished(studio: Any, window: Optional[subprocess.Popen]) -> bool:
    if window is not None and window.poll() is None:
        return False
    if any(j.state in ("running", "waiting") for j in list(studio.jobs.all.values())):
        return False                                                                  # a run that was started is finished and kept
    return monotonic() - studio.seen > (AFTER_CLOSING if window is not None else AFTER_SILENCE)


# -- the menu of the desktop ---------------------------------------------------------------------------------

def _places() -> Dict[str, Path]:
    data = _home("XDG_DATA_HOME", ".local/share")
    return {"entry": data / "applications" / "neurolab.desktop", "icon": data / "icons" / "hicolor" / "scalable" / "apps" / "neurolab.svg", "word": Path.home() / ".local" / "bin" / "lab"}


def _start() -> List[str]:
    return [packed()] if packed() else [sys.executable, "-m", "neurolab"]


def _quoted(word: str) -> str:
    """One word of an Exec line, by the rules of desktop entry files."""
    for sign in ("\\", '"', "`", "$"):
        word = word.replace(sign, "\\" + sign)
    return '"' + word.replace("\\", "\\\\").replace("%", "%%") + '"'


def _entry() -> str:
    return "\n".join(["[Desktop Entry]", "Type=Application", "Name=NeuroLab", "GenericName=Neuroscience tools", "Comment=Learn, build and simulate neurons, networks and brains",
                      "Exec=" + " ".join([*map(_quoted, _start()), "studio", "--window"]), "Icon=neurolab", "Terminal=false", "Categories=Science;Education;", "Keywords=neuron;brain;simulation;",
                      "StartupWMClass=NeuroLab", "StartupNotify=true", ""])


def in_menu() -> bool:
    if WINDOWS:                              # the installer puts it into the Start menu
        return bool(packed())
    return _places()["entry"].is_file()


def add_to_menu() -> List[Path]:
    """Show NeuroLab among the applications of the desktop, and give the terminal the word ``lab``. Returns what was written."""
    if WINDOWS:
        return []
    places, made = _places(), []
    word, ours = places["word"], _is_ours(places["word"])
    for path, text in ((places["entry"], _entry()), (places["icon"], (PACKAGE / "studio" / "static" / "icon.svg").read_text(encoding="utf-8"))):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        made.append(path)
    if packed() and (ours or not (word.exists() or word.is_symlink())):
        word.parent.mkdir(parents=True, exist_ok=True)
        word.unlink(missing_ok=True)
        word.symlink_to(packed())
        made.append(word)
    _tell_desktop()
    return made


def remove_from_menu() -> List[Path]:
    if WINDOWS:
        return []
    places = _places()
    gone = ([places["word"]] if _is_ours(places["word"]) else []) + [p for p in (places["entry"], places["icon"]) if p.is_file()]
    for path in gone:
        path.unlink()
    _tell_desktop()
    return gone


def refresh_menu() -> None:
    """An AppImage is a file that people move. Its entry in the menu follows it."""
    try:
        if not WINDOWS and packed() and in_menu() and _places()["entry"].read_text(encoding="utf-8") != _entry():
            add_to_menu()
    except OSError:
        pass


def _is_ours(word: Path) -> bool:
    """Whether ``lab`` is a link that NeuroLab made: to an AppImage that carries its name, or that the menu starts."""
    if not word.is_symlink():
        return False
    target = os.readlink(word)
    entry = _places()["entry"]
    return "neurolab" in re.sub(r"[ _-]", "", os.path.basename(target).lower()) or (entry.is_file() and _quoted(target) in entry.read_text(encoding="utf-8"))


def _tell_desktop() -> None:
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, str(_places()["entry"].parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


__all__ = ["add_to_menu", "already_open", "in_menu", "remove_from_menu", "run_app"]
