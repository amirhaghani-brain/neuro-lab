"""Packs: what you made, in one file that somebody else can add.

A pack is a folder with the same folders inside as a project: ``models``, ``tools``, ``blocks``, ``readers``,
``flows``, ``connectomes`` and ``data``, and a ``pack.toml`` that says what it is. As a file it is a zip with the
ending ``.neuropack``. Added packs live in ``packs/NAME`` of a project, so taking one away is deleting a folder.
A Python package can be a pack as well: it names itself under the entry point ``neurolab.packs``.

Models, canvases and wiring diagrams can only calculate. Python can do whatever you can do on your computer, so Python
files, and canvases with Python inside, are left out until you say that you want them.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

FOLDERS: Dict[str, Tuple[str, ...]] = {
    "models": (".toml", ".neuro", ".swc"), "tools": (".py",), "blocks": (".py", ".flow"), "readers": (".py",), "flows": (".flow",),
    "connectomes": (".npz",), "data": (".csv", ".tsv", ".txt", ".json", ".npz", ".npy"),
}
LOOSE = ("pack.toml", "README.md", "LICENSE", "LICENSE.txt")
ENDING = ".neuropack"
MOST_FILES, MOST_BYTES, LARGEST_TEXT = 2_000, 1_000_000_000, 5_000_000
KNOWN = ("name", "title", "version", "about", "author", "licence", "home", "needs")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
PART = re.compile(r"[\w()+ -][\w()+. -]{0,120}")
WINDOWS = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)")


class PackError(ValueError):
    """Something about a pack is not right. The message says what."""


@dataclass
class Pack:
    """What a pack says about itself, and what is in it."""

    name: str
    title: str = ""
    version: str = "1"
    about: str = ""
    author: str = ""
    licence: str = ""
    home: str = ""
    needs: Tuple[str, ...] = ()                 # Python packages that its programs import
    files: List[str] = field(default_factory=list)
    programs: List[str] = field(default_factory=list)    # those of them that hold Python
    sizes: Dict[str, int] = field(default_factory=dict)
    folder: Optional[Path] = None               # where it lies, once it was added
    left: Tuple[str, ...] = ()                  # programs that were left out
    installed: bool = False                     # it came with a Python package

    def of(self, folder: str) -> List[str]:
        return [f for f in self.files if f.startswith(f"{folder}/")]

    def told(self) -> str:
        """``2 models, 1 tool and 3 blocks``."""
        parts = [f"{len(self.of(k))} {k if len(self.of(k)) != 1 else ONE[k]}" for k in FOLDERS if self.of(k)]
        return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts) or "nothing"


ONE = {"models": "model", "tools": "tool", "blocks": "block", "readers": "reader", "flows": "canvas", "connectomes": "connectome", "data": "data file"}
_chosen: List[Optional[Path]] = [None]


def use(workspace: Optional[Path]) -> None:
    """Remember the project that this process works in."""
    _chosen[0] = Path(workspace) if workspace else None


def here() -> Path:
    from .workspace import find_workspace

    return _chosen[0] or find_workspace().path


def homes(workspace: Optional[Path], folder: str) -> List[Path]:
    """Every folder where things of this kind may lie: the project's own first, then those of its packs."""
    if workspace is None:
        return []
    return [p for p in (Path(workspace) / folder, *(k / folder for k in _places(workspace))) if p.is_dir()]


def _places(workspace: Path) -> List[Path]:
    """The folders of all packs. Those of the project come before those that pip installed."""
    home = Path(workspace) / "packs"
    own = [p for p in sorted(home.iterdir()) if NAME.fullmatch(p.name) and (p / "pack.toml").is_file()] if home.is_dir() else []
    return own + [p.folder for p in _installed() if p.folder and p.name not in {q.name for q in own}]


def name_of(file: Path, workspace: Optional[Path], folder: str) -> str:
    """How a file is called in a command: ``my-cell`` for your own, ``pack/my-cell`` for one from a pack."""
    for home in homes(workspace, folder):
        if file.is_relative_to(home):
            own = workspace is not None and home == Path(workspace) / folder
            said = file.relative_to(home).with_suffix("").as_posix()
            pip = next((p.name for p in _installed() if p.folder == home.parent), "")
            return said if own else f"{pip or home.parent.name}/{said}"
    return file.stem


def find(name: str, workspace: Optional[Path], folder: str) -> Optional[Path]:
    """The file that a name stands for: ``my-cell``, ``pack/my-cell``, or ``my-cell`` when only one pack has it."""
    there = [(name_of(f, workspace, folder), f) for home in homes(workspace, folder) for f in sorted(home.rglob("*")) if f.suffix in FOLDERS[folder] and f.is_file()]
    wanted = name[: -len(Path(name).suffix)] if Path(name).suffix in FOLDERS[folder] else name
    for said, file in there:
        if said == wanted:
            return file
    loose = [file for said, file in there if said.rsplit("/", 1)[-1] == wanted]
    return loose[0] if len(loose) == 1 else None


# -- what is there --------------------------------------------------------------------------------------------


def packs(workspace: Optional[Path]) -> List[Pack]:
    """The packs of a project, and those that came with Python packages."""
    pip = {p.folder: p for p in _installed()}
    out = []
    for folder in _places(workspace) if workspace else pip:
        try:
            out.append(pip.get(folder) or _from_folder(folder))
        except PackError as error:
            out.append(Pack(folder.name, folder.name, about=str(error), folder=folder))
    return out


_found: List[List[Pack]] = []


def _installed() -> List[Pack]:
    """Packs that were installed with pip. Their code is not run to find them."""
    if not _found:
        from importlib import metadata, util

        out = []
        try:
            points = list(metadata.entry_points(group="neurolab.packs"))
        except Exception:  # noqa: BLE001 - a broken package of somebody else must not stop NeuroLab
            points = []
        for point in points:
            try:
                spec = util.find_spec(point.value.split(":")[0].split(".")[0])
                folder = Path((spec.submodule_search_locations or [""])[0]).joinpath(*point.value.split(":")[0].split(".")[1:]) if spec else None
                if folder is not None and NAME.fullmatch(point.name) and (folder / "pack.toml").is_file():
                    pack = _from_folder(folder)
                    pack.name, pack.installed = point.name, True
                    out.append(pack)
            except Exception:  # noqa: BLE001, S112
                continue
        _found.append(out)
    return _found[0]


def _from_folder(folder: Path) -> Pack:
    pack = _read_head((folder / "pack.toml").read_bytes(), folder.name)
    for f in sorted(folder.rglob("*")):
        said = f.relative_to(folder).as_posix()
        if f.is_file() and not f.is_symlink() and _allowed(said):
            pack.files.append(said)
            pack.sizes[said] = f.stat().st_size
            if _is_program(said, lambda f=f: f.read_bytes()):
                pack.programs.append(said)
    pack.name, pack.folder = folder.name, folder             # the folder decides: it is what stands before the slash
    try:
        note = json.loads((folder / ".added.json").read_text(encoding="utf-8"))
        pack.left = tuple(str(x) for x in note.get("left", []))
    except (OSError, ValueError, AttributeError):
        pass
    return pack


def _read_head(raw: bytes, called: str = "") -> Pack:
    from ..engine.language.custom import read_toml

    if len(raw) > 100_000:
        raise PackError("pack.toml is too long")
    try:
        data = read_toml(raw.decode("utf-8-sig"), "pack.toml")
    except (ValueError, UnicodeDecodeError) as error:
        raise PackError(f"pack.toml cannot be read: {error}") from None
    odd = [k for k in data if k not in KNOWN]
    if odd:
        raise PackError(f"pack.toml has an unknown line '{odd[0]}'. It can have: {', '.join(KNOWN)}")
    name = str(data.get("name") or called)
    if not NAME.fullmatch(name) or WINDOWS.match(name):
        raise PackError(f"'{name[:60]}' cannot be the name of a pack. Use small letters, digits and dashes, such as my-lab")
    needs = data.get("needs") or []
    if not isinstance(needs, list) or not all(isinstance(n, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\-\[\]<>=~!, ]{0,99}", n) for n in needs):
        raise PackError('needs is a list of Python packages, such as ["scikit-learn"]')
    said = {k: re.sub(r"[\x00-\x1f\x7f]+", " ", str(data.get(k) or "")).strip()[:600] for k in ("title", "version", "about", "author", "licence", "home")}
    return Pack(name, **{**said, "title": said["title"] or name.replace("-", " ").capitalize(), "version": said["version"] or "1"}, needs=tuple(needs))


def _allowed(said: str) -> bool:
    """Whether a file with this name may be in a pack."""
    parts = PurePosixPath(said).parts
    if said in LOOSE:
        return True
    if not 2 <= len(parts) <= 6 or parts[0] not in FOLDERS or "/".join(parts) != said:
        return False
    return all(PART.fullmatch(p) and not p.endswith((" ", ".")) and not WINDOWS.match(p) for p in parts) and PurePosixPath(said).suffix in FOLDERS[parts[0]]


def _is_program(said: str, read: Callable[[], bytes]) -> bool:
    """Whether a file holds Python: a .py file, or a canvas with a block that was written in it."""
    if not said.endswith(".flow"):
        return said.endswith(".py")

    def inside(x: Any) -> bool:
        if isinstance(x, dict):
            return x.get("kind") == "script" or any(inside(v) for v in x.values())
        return isinstance(x, list) and any(inside(v) for v in x)

    try:
        return inside(json.loads(read()))
    except (ValueError, RecursionError):
        return True


# -- files ----------------------------------------------------------------------------------------------------


def look(file: Path) -> Pack:
    """What is in a pack file, without unpacking it."""
    file = Path(file).expanduser()
    if not file.is_file():
        raise PackError(f"There is no file at {file}")
    try:
        with zipfile.ZipFile(file) as box:
            infos = [i for i in box.infolist() if not i.is_dir()]
            if len(infos) > MOST_FILES:
                raise PackError(f"It holds {len(infos):,} files. A pack may have {MOST_FILES:,}")
            if sum(i.file_size for i in infos) > MOST_BYTES:
                raise PackError("Unpacked it would be over 1 GB")
            names = [i.filename for i in infos]
            if len({n.lower() for n in names}) != len(names):
                raise PackError("Two of its files have the same name")
            for i in infos:
                if stat.S_ISLNK(i.external_attr >> 16) or not _allowed(i.filename):
                    raise PackError(f"'{i.filename[:120]}' does not belong into a pack. It may hold: {', '.join(f'{k}/ with {chr(32).join(v)}' for k, v in FOLDERS.items())}")
                if i.flag_bits & 1:
                    raise PackError("It is locked with a password")
            if "pack.toml" not in names:
                raise PackError("It has no pack.toml, so it is not a pack")
            head = next(i for i in infos if i.filename == "pack.toml")
            pack = _read_head(_unpacked(box, head, 100_000))
            pack.files, pack.sizes = sorted(names), {i.filename: i.file_size for i in infos}
            pack.programs = [n for n in pack.files if _is_program(n, lambda n=n: _unpacked(box, box.getinfo(n), LARGEST_TEXT))]
            return pack
    except (zipfile.BadZipFile, NotImplementedError, EOFError, OSError, RuntimeError) as error:
        raise PackError(f"{file.name} is not a pack that can be opened: {error}") from None


def _unpacked(box: zipfile.ZipFile, info: zipfile.ZipInfo, most: int) -> bytes:
    """The bytes of a file, and never more than the list of contents promised."""
    limit = min(info.file_size, most)
    with box.open(info) as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise PackError(f"{info.filename} is larger than it says")
    return raw


def _pieces(box: zipfile.ZipFile, info: zipfile.ZipInfo) -> Iterator[bytes]:
    left = info.file_size
    with box.open(info) as f:
        while piece := f.read(1 << 20):
            left -= len(piece)
            if left < 0:
                raise PackError(f"{info.filename} is larger than it says")
            yield piece


def _mark(file: Path) -> str:
    mark = hashlib.sha256()
    with open(file, "rb") as f:
        while piece := f.read(1 << 20):
            mark.update(piece)
    return mark.hexdigest()


def text_of(file: Path, name: str) -> str:
    """One text file of a pack, to read it before adding the pack."""
    pack = look(file)
    if name not in pack.files or PurePosixPath(name).suffix in (".npz", ".npy"):
        raise PackError(f"There is no text file '{name}' in {pack.name}")
    with zipfile.ZipFile(file) as box:
        return _unpacked(box, box.getinfo(name), LARGEST_TEXT).decode("utf-8", errors="replace")


def add(file: Path, workspace: Path, *, programs: bool = False, replace: bool = False) -> Pack:
    """Unpack a pack into ``packs/NAME``. Python files stay out unless ``programs`` says otherwise."""
    file = Path(file).expanduser()
    pack = look(file)
    goal, new = Path(workspace) / "packs" / pack.name, Path(workspace) / "packs" / f".new-{pack.name}"
    if goal.exists() and not replace:
        raise PackError(f"There is already a pack called {pack.name}. Replace it with --replace")
    left = [] if programs else pack.programs
    if new.exists():
        shutil.rmtree(new)
    try:
        with zipfile.ZipFile(file) as box:
            for name in pack.files:
                if name in left:
                    continue
                to = new.joinpath(*PurePosixPath(name).parts)
                to.parent.mkdir(parents=True, exist_ok=True)
                with open(to, "wb") as out:
                    for piece in _pieces(box, box.getinfo(name)):
                        out.write(piece)
        note = {"from": file.name, "sha256": _mark(file), "left": left}
        (new / ".added.json").write_text(json.dumps(note, indent=1) + "\n", encoding="utf-8")
        if goal.exists():
            remove(pack.name, workspace)
        new.rename(goal)
        if programs and pack.programs:
            trust(goal)
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    return _from_folder(goal)


def remove(name: str, workspace: Path) -> Path:
    """Take a pack away. Only a folder with a ``pack.toml`` in ``packs/`` can go."""
    goal = Path(workspace) / "packs" / name
    if not NAME.fullmatch(name) or not (goal / "pack.toml").is_file() or goal.is_symlink():
        known = [p.name for p in packs(workspace) if not p.installed]
        raise PackError(f"There is no pack called '{name}' in this project." + (f" There are: {', '.join(known)}" if known else ""))
    shutil.rmtree(goal)
    distrust(goal)
    return goal


# -- whose Python may run without being asked for --------------------------------------------------------------


def _trust_file() -> Path:
    from .workspace import _settings_file

    return _settings_file().with_name("trusted.json")


def _trusted() -> List[str]:
    try:
        got = json.loads(_trust_file().read_text(encoding="utf-8"))
        return [str(p) for p in got["programs"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def trust(path: Path) -> None:
    """Remember, outside of every project, that the Python in this file or folder may run when it is needed."""
    said = str(Path(path).resolve())
    _keep_trust([*[p for p in _trusted() if p != said], said])


def distrust(path: Path) -> None:
    said = str(Path(path).resolve())
    if said in _trusted():
        _keep_trust([p for p in _trusted() if p != said])


def _keep_trust(paths: List[str]) -> None:
    file = _trust_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    fresh = file.with_name(f".{file.name}.{os.getpid()}")
    fresh.write_text(json.dumps({"programs": paths}, indent=1) + "\n", encoding="utf-8")
    fresh.replace(file)


def trusted(path: Path) -> bool:
    """A project that came from somewhere else may hold Python that would run by itself, as a reader does when a file is opened.
    It does so only when you made that file with NeuroLab, or said yes to it once."""
    path = Path(path).resolve()
    if any(p.folder and path.is_relative_to(p.folder.resolve()) for p in _installed()):
        return True
    known = set(_trusted())
    return any(str(p) in known for p in (path, *path.parents))


def own_files(workspace: Path) -> List[str]:
    """Everything of a project that could go into a pack."""
    out = []
    for folder in FOLDERS:
        if folder != "data":                             # recordings are for you to choose, one by one
            home = Path(workspace) / folder
            out += [f.relative_to(workspace).as_posix() for f in sorted(home.rglob("*")) if f.is_file() and not f.is_symlink() and _allowed(f.relative_to(workspace).as_posix())
                    and (folder != "tools" or _is_tool(f))] if home.is_dir() else []
    return out


def _is_tool(file: Path) -> bool:
    from ..engine.owntools import is_tool

    return is_tool(file)


def make(workspace: Path, name: str, files: Iterable[str] = (), *, to: Optional[Path] = None, about: str = "", author: str = "", licence: str = "", version: str = "1",
         needs: Sequence[str] = (), replace: bool = False) -> Tuple[Path, Pack, List[str]]:
    """Put files of a project into one pack. Gives the file, what is in it, and what somebody should look at before it is shared."""
    workspace = Path(workspace)
    chosen = []
    for given in files or own_files(workspace):
        path = (workspace / given) if not Path(given).is_absolute() else Path(given)
        if not path.is_file() or not path.resolve().is_relative_to(workspace.resolve()):
            raise PackError(f"There is no file '{given}' in this project")
        said = path.resolve().relative_to(workspace.resolve()).as_posix()
        if not _allowed(said):
            raise PackError(f"'{said}' cannot go into a pack. It may hold: {', '.join(f'{k}/ with {chr(32).join(v)}' for k, v in FOLDERS.items())}")
        chosen += [said, *_beside(workspace / said, workspace)]
    chosen = sorted(dict.fromkeys(chosen))
    if not chosen:
        raise PackError("There is nothing to put into a pack yet. Make a model, a tool or a canvas first")
    head = {"name": name, "title": name.replace("-", " ").capitalize(), "version": version, "about": about, "author": author, "licence": licence, "needs": list(needs)}
    text = "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in head.items() if v)
    _read_head(text.encode())
    to = Path(to) if to else workspace / f"{name}{ENDING}"
    if to.exists() and not replace:
        raise PackError(f"{to.name} is there already. Replace it with --replace")
    care = []
    for said in chosen:
        if Path(said).suffix not in (".npz", ".npy"):
            found = _private((workspace / said).read_text(encoding="utf-8", errors="replace"))
            if found:
                care.append(f"{said} names {found}")
    part = to.with_name(to.name + ".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as box:
        box.writestr("pack.toml", text)
        for said in [*chosen, *[n for n in LOOSE[1:] if (workspace / "packs" / name / n).is_file()]]:
            source = workspace / said if said not in LOOSE else workspace / "packs" / name / said
            box.write(source, said)
    part.replace(to)
    return to, look(to), care


def _beside(file: Path, workspace: Path) -> List[str]:
    """The files next to a tool or a reader that it imports. Without them it would not work elsewhere."""
    import ast

    if file.suffix != ".py":
        return []
    try:
        tree = ast.parse(file.read_text(encoding="utf-8-sig"))
    except (SyntaxError, ValueError, OSError):
        return []
    named = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    found = [file.with_name(f"{n}.py") for n in named if re.fullmatch(r"\w+", n)]
    return [f.relative_to(workspace).as_posix() for f in found if f.is_file() and f != file]


def _private(text: str) -> str:
    """A folder of this computer that a text gives away."""
    home = str(Path.home())
    if len(home) > 3 and home in text:
        return f"your home folder {home}"
    found = re.search(r"/(?:home|Users)/[\w.-]+", text)
    return f"the folder {found.group(0)}" if found else ""


def as_rows(pack: Pack) -> Dict[str, Any]:
    return {"name": pack.name, "title": pack.title, "version": pack.version, "about": pack.about, "author": pack.author, "licence": pack.licence, "home": pack.home, "needs": list(pack.needs),
            "files": pack.files, "programs": pack.programs, "left_out": list(pack.left), "installed_with_python": pack.installed}
