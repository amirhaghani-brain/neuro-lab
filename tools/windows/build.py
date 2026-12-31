"""Build the installer for Windows: one .exe that holds NeuroLab, a Python and every library it needs.

    python tools/windows/build.py               writes dist/NeuroLab-VERSION-Setup.exe

It needs Python 3.13, the command makensis (package nsis), and the internet once: what it
downloads is kept in build/windows and checked against the sums below. It runs on Linux as
well as on Windows, because it only unpacks and packs. Libraries come from packages.txt, which
names one exact file for each. Nothing is taken from the Python of this computer.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LINK = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
RIGHT = "8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932"
UNUSED = ("include", "libs", "Scripts", "Lib/ensurepip", "Lib/idlelib", "Lib/turtledemo", "tcl/tix8.4.3")
# The small programs that pip puts in front of every command on Windows. Each starts the Python it names, with the zip at its end.
PROGRAMS = {"NeuroLab.exe": ("w64.exe", "python\\pythonw.exe"), "bin/lab.exe": ("t64.exe", "..\\python\\python.exe"), "bin/neurolab.exe": ("t64.exe", "..\\python\\python.exe")}


def say(text: str) -> None:
    print(text, flush=True)


def fetch(folder: Path) -> Path:
    file = folder / "python.tar.gz"
    if not file.exists():
        say(f"Downloading {LINK.rsplit('/', 1)[1]}")
        fresh = file.with_suffix(".part")
        with urllib.request.urlopen(urllib.request.Request(LINK, headers={"User-Agent": "neurolab"})) as source, open(fresh, "wb") as out:
            shutil.copyfileobj(source, out)
        fresh.replace(file)
    found = hashlib.sha256(file.read_bytes()).hexdigest()
    if found != RIGHT:
        sys.exit(f"{file} is not the file that was expected: its SHA-256 is {found}. Look into it before you go on.")
    return file


def program(launcher: bytes, python: str) -> bytes:
    """A start program: pip's launcher, the Python it starts, and start.py."""
    inside = io.BytesIO()
    with zipfile.ZipFile(inside, "w") as archive:
        archive.writestr(zipfile.ZipInfo("__main__.py", (2026, 1, 1, 0, 0, 0)), (HERE / "start.py").read_bytes())
    return launcher + f"#!<launcher_dir>\\{python} -I -X utf8\n".encode() + inside.getvalue()


def slim(python: Path) -> None:
    """Leave out what nobody can use from here: tests, headers of the build, a second editor."""
    for name in UNUSED:
        shutil.rmtree(python / name, ignore_errors=True)
    for tests in sorted((python / "Lib" / "site-packages").rglob("tests")):
        if tests.is_dir() and (tests / "__init__.py").exists():
            shutil.rmtree(tests)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--work", type=Path, default=ROOT / "build" / "windows", help="where downloads and the unpacked files are kept")
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="where the finished file goes")
    parser.add_argument("--number", default="", help="another version number, for a build to try, such as 0.6.0b1")
    given = parser.parse_args()
    work, out = given.work.resolve(), given.out.resolve()
    if sys.version_info[:2] != (3, 13):
        sys.exit("This needs Python 3.13, the same as the one that is packed: it prepares its files.")
    makensis = shutil.which("makensis") or shutil.which("makensis", path=r"C:\Program Files (x86)\NSIS")
    if not makensis:
        sys.exit("makensis is missing. It comes with NSIS, https://nsis.sourceforge.io, or the package nsis.")
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    app = work / "app"
    if app.exists():
        shutil.rmtree(app)
    app.mkdir()

    archive = fetch(work)
    say("Unpacking Python")
    with tarfile.open(archive) as source:
        source.extractall(app, filter="data")
    python = app / "python"
    packages = python / "Lib" / "site-packages"
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PIP_"))} | {"PIP_ROOT_USER_ACTION": "ignore"}
    pip = [sys.executable, "-I", "-m", "pip", "--disable-pip-version-check", "--no-input", "-q"]
    install = [*pip, "install", "--target", packages, "--platform", "win_amd64", "--python-version", "3.13", "--implementation", "cp", "--no-compile", "--no-deps", "--only-binary", ":all:"]
    say("Installing the libraries, each checked against its sum")
    subprocess.run([*install, "--require-hashes", "-r", HERE / "packages.txt"], check=True, env=clean)
    say("Packing NeuroLab itself")
    source, wheels = work / "source", work / "wheel"            # a fresh copy, so that nothing left over from an earlier build gets in
    for folder in (source, wheels):
        shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", ".*_cache"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(ROOT / name, source)
    if given.number:
        file = source / "src" / "neurolab" / "__init__.py"
        text, changed = re.subn(r'(__version__\s*=\s*)["\'][^"\']+["\']', rf'\g<1>"{given.number}"', file.read_text(encoding="utf-8"))
        if changed != 1:
            sys.exit(f"There is no single version number in {file}.")
        file.write_text(text, encoding="utf-8")
    subprocess.run([*pip, "wheel", "--no-deps", "-w", wheels, source], check=True, env=clean)
    wheel = next(wheels.glob("neurolab_cli-*.whl"))
    subprocess.run([*install, "--no-index", wheel], check=True, env=clean)
    version = wheel.name.split("-")[1]

    say("Making the start programs")
    (app / "bin").mkdir()
    for name, (launcher, start) in PROGRAMS.items():
        (app / name).write_bytes(program((packages / "pip" / "_vendor" / "distlib" / launcher).read_bytes(), start))
    shutil.rmtree(packages / "bin", ignore_errors=True)         # commands for the system this was built on
    slim(python)
    subprocess.run([sys.executable, "-I", "-m", "compileall", "-q", "-f", "-j", "0", "--invalidation-mode", "unchecked-hash", "-s", app, python / "Lib"], check=False, env=clean, stdout=subprocess.DEVNULL)
    for name in ("neurolab.ico", "path.py"):
        shutil.copy(HERE / name, app)
    licences = app / "licences"
    licences.mkdir()
    shutil.copy(ROOT / "LICENSE", licences / "NeuroLab.txt")
    shutil.copy(python / "LICENSE.txt", licences / "Python.txt")
    (licences / "README.txt").write_text("The licences of the Python libraries are beside each of them, in python\\Lib\\site-packages\\*.dist-info.\n"
                                         "The sources of the data are in python\\Lib\\site-packages\\neurolab\\data\\SOURCES.md.\n", encoding="utf-8")

    say("Packing everything into one file")
    file = out / f"NeuroLab-{version}-Setup.exe"
    numbers = ".".join([*re.findall(r"\d+", version), "0", "0", "0", "0"][:4])
    subprocess.run([makensis, "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSION={version}", f"-DNUMBERS={numbers}", f"-DAPP={app}", f"-DOUT={file}", "installer.nsi"], check=True, cwd=HERE)
    say(f"{file}\n{file.stat().st_size / 1e6:.0f} MB, SHA-256 {hashlib.sha256(file.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
