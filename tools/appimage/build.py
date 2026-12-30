"""Build the AppImage: one file that holds NeuroLab, a Python and every library it needs.

    python tools/appimage/build.py              writes dist/NeuroLab-VERSION-x86_64.AppImage

It needs Linux on x86_64, Python 3.11 or newer, the commands mksquashfs (package squashfs-tools), tar
and zstd, and the internet once: what it downloads is kept in build/appimage and
checked against the sums below. Libraries come from packages.txt, which names
one exact file for each. Nothing is taken from the Python of this computer.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FROM = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-"
PARTS = {
    "python.tar.gz": (FROM + "install_only_stripped.tar.gz", "ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7"),
    "python-full.tar.zst": (FROM + "pgo%2Blto-full.tar.zst", "c7446c04b81330391f2c1da0a72bc83fef5ecb125f66e3de584d0955ce11143a"),      # only for the licences in it
    "runtime": ("https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64", "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"),
}
PYTHON = "lib/python3.13"
UNUSED = ("lib/pkgconfig", "share", f"{PYTHON}/ensurepip", f"{PYTHON}/idlelib", f"{PYTHON}/turtledemo", "lib/libpython3.13.so", "lib/libpython3.13.so.1.0", "lib/libpython3.so")
RUNTIME_LICENCE = """The first part of this file, which opens the rest of it, is the AppImage type 2 runtime (MIT licence),
https://github.com/AppImage/type2-runtime. It holds squashfuse (BSD), libfuse (LGPL 2.1), zlib, zstd (BSD),
mimalloc (MIT) and musl (MIT). Its source and the source of its parts are at that address, release 20251108.
"""


def say(text: str) -> None:
    print(text, flush=True)


def fetch(folder: Path, name: str) -> Path:
    link, right = PARTS[name]
    file = folder / name
    if not file.exists():
        say(f"Downloading {link.rsplit('/', 1)[1]}")
        fresh = file.with_suffix(".part")
        with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "neurolab"})) as source, open(fresh, "wb") as out:
            shutil.copyfileobj(source, out)
        fresh.replace(file)
    with open(file, "rb") as f:
        found = hashlib.file_digest(f, "sha256").hexdigest()
    if found != right:
        sys.exit(f"{file} is not the file that was expected: its SHA-256 is {found}. Look into it before you go on.")
    return file


def slim(python: Path) -> None:
    """Leave out what nobody can use from inside an AppImage: tests, headers of the build, a second editor."""
    for name in UNUSED:
        target = python / name
        shutil.rmtree(target) if target.is_dir() and not target.is_symlink() else target.unlink(missing_ok=True)
    for script in (python / "bin").iterdir():
        if script.name not in ("python", "python3", "python3.13"):
            script.unlink()
    for tests in sorted((python / PYTHON / "site-packages").rglob("tests")):
        if tests.is_dir() and (tests / "__init__.py").exists():
            shutil.rmtree(tests)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--work", type=Path, default=ROOT / "build" / "appimage", help="where downloads and the unpacked files are kept")
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="where the finished file goes")
    work, out = (p.resolve() for p in vars(parser.parse_args()).values())
    for tool in ("mksquashfs", "tar", "zstd"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing. It comes with the package {'squashfs-tools' if tool == 'mksquashfs' else tool}.")
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    parts = {name: fetch(work, name) for name in PARTS}

    app = work / "NeuroLab.AppDir"
    if app.exists():
        shutil.rmtree(app)
    app.mkdir()
    say("Unpacking Python")
    subprocess.run(["tar", "-xzf", parts["python.tar.gz"], "-C", app], check=True)
    python = app / "python"
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PIP_"))} | {"PIP_ROOT_USER_ACTION": "ignore"}
    pip = [python / "bin" / "python3", "-I", "-m", "pip", "--disable-pip-version-check", "--no-input", "-q"]
    say("Installing the libraries, each checked against its sum")
    subprocess.run([*pip, "install", "--no-compile", "--no-deps", "--only-binary", ":all:", "--require-hashes", "-r", HERE / "packages.txt"], check=True, env=clean)
    say("Packing NeuroLab itself")
    wheels = work / "wheel"
    if wheels.exists():
        shutil.rmtree(wheels)
    source = work / "source"                 # a fresh copy, so that nothing left over from an earlier build gets in
    if source.exists():
        shutil.rmtree(source)
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", ".*_cache"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(ROOT / name, source)
    subprocess.run([*pip, "wheel", "--no-deps", "-w", wheels, source], check=True, env=clean)
    wheel = next(wheels.glob("neurolab_cli-*.whl"))
    subprocess.run([*pip, "install", "--no-compile", "--no-deps", "--no-index", wheel], check=True, env=clean)
    version = wheel.name.split("-")[1]
    slim(python)
    subprocess.run([python / "bin" / "python3", "-I", "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", "-s", python, python / "lib"], check=False, env=clean, stdout=subprocess.DEVNULL)

    say("Adding the start file, the icon and the licences")
    shutil.copy(HERE / "AppRun", app / "AppRun")
    shutil.copy(HERE / "neurolab.desktop", app)
    shutil.copy(ROOT / "src" / "neurolab" / "studio" / "static" / "icon.svg", app / "neurolab.svg")
    (app / ".DirIcon").symlink_to("neurolab.svg")
    licences = app / "licences"
    (licences / "python").mkdir(parents=True)
    subprocess.run(["tar", "--zstd", "-xf", parts["python-full.tar.zst"], "-C", licences / "python", "--strip-components=2", "python/licenses"], check=True)
    shutil.copy(python / PYTHON / "LICENSE.txt", licences / "python" / "LICENSE.python.txt")
    shutil.copy(ROOT / "LICENSE", licences / "NeuroLab.txt")
    (licences / "AppImage-runtime.txt").write_text(RUNTIME_LICENCE)
    (licences / "README.txt").write_text("The licences of the Python libraries are beside each of them, in python/lib/python3.13/site-packages/*.dist-info.\nThe sources of the data are in python/lib/python3.13/site-packages/neurolab/data/SOURCES.md.\n")

    say("Packing everything into one file")
    image, file = work / "image.squashfs", out / f"NeuroLab-{version}-x86_64.AppImage"
    image.unlink(missing_ok=True)
    subprocess.run(["mksquashfs", app, image, "-root-owned", "-noappend", "-comp", "zstd", "-Xcompression-level", "19", "-b", "256K", "-all-time", "0", "-mkfs-time", "0", "-quiet", "-no-progress"], check=True)
    fresh = file.with_suffix(".part")
    with open(fresh, "wb") as whole:
        for piece in (parts["runtime"], image):
            with open(piece, "rb") as f:
                shutil.copyfileobj(f, whole)
    fresh.chmod(0o755)
    fresh.replace(file)
    with open(file, "rb") as f:
        total = hashlib.file_digest(f, "sha256").hexdigest()
    say(f"{file}\n{file.stat().st_size / 1e6:.0f} MB, SHA-256 {total}")


if __name__ == "__main__":
    main()
