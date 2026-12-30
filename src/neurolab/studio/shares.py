"""What the page "Make and share" asks for: files of your own, and packs that are looked at before they are added."""

from __future__ import annotations

import re
import secrets
import threading
from pathlib import Path
from typing import Any, Dict, Mapping

from ..core import packs
from ..engine import owntools

KINDS = ("tool", "block", "reader")
LARGEST = 1_000_000_000


class Shares:
    """Packs that arrived wait here, beside the project, until somebody has seen what is in them."""

    def __init__(self, workspace: Path, scratch: Path):
        self.workspace, self.scratch = workspace, scratch
        self.waiting: Dict[str, Path] = {}
        self.lock = threading.Lock()

    def shelf(self) -> Dict[str, Any]:
        own = packs.own_files(self.workspace)
        tools = [{"name": t.name, "question": t.question, "trouble": t.trouble, "path": self._said(t.file)} for t in owntools.own_tools(self.workspace)]
        readers = [{"name": packs.name_of(r.file, self.workspace, "readers"), "endings": list(r.endings), "about": r.about, "path": self._said(r.file), "trusted": packs.trusted(r.file)} for r in owntools.own_readers(self.workspace)]
        blocks = [{"name": packs.name_of(f, self.workspace, "blocks"), "path": self._said(f)} for home in packs.homes(self.workspace, "blocks") for f in sorted(home.iterdir()) if f.suffix in (".py", ".flow")]
        return {"packs": [self._row(p) for p in packs.packs(self.workspace)], "own": own, "tools": tools, "readers": readers, "blocks": blocks, "folders": {k: packs.ONE[k] for k in packs.FOLDERS}}

    def _said(self, file: Path) -> str:
        return file.relative_to(self.workspace).as_posix() if file.is_relative_to(self.workspace) else ""

    def _row(self, p: packs.Pack) -> Dict[str, Any]:
        return {**packs.as_rows(p), "told": p.told(), "sizes": p.sizes}

    # -- a pack that arrives -------------------------------------------------------------------------------------

    def place(self) -> Path:
        folder = self.scratch / "packs"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{secrets.token_hex(12)}{packs.ENDING}"

    def arrived(self, file: Path) -> Dict[str, Any]:
        """What is in it. Nothing was unpacked."""
        try:
            pack = packs.look(file)
        except packs.PackError:
            file.unlink(missing_ok=True)
            raise
        with self.lock:
            self.waiting[file.stem] = file
        there = next((p.version for p in packs.packs(self.workspace) if p.name == pack.name), "")
        return {**self._row(pack), "token": file.stem, "there": there}

    def _held(self, token: str) -> Path:
        with self.lock:
            file = self.waiting.get(token)
        if file is None or not file.is_file():
            raise packs.PackError("That pack is not here any more. Choose the file again")
        return file

    def text(self, token: str, name: str) -> Dict[str, str]:
        return {"text": packs.text_of(self._held(token), name)}

    # -- changing -------------------------------------------------------------------------------------------------

    def do(self, given: Mapping[str, Any]) -> Dict[str, Any]:
        what = str(given.get("do", ""))
        if what == "add":
            pack = packs.add(self._held(str(given.get("token", ""))), self.workspace, programs=given.get("programs") is True, replace=given.get("replace") is True)
            return self._row(pack)
        if what == "remove":
            return {"removed": packs.remove(str(given.get("name", "")), self.workspace).name}
        if what == "trust":
            reader = next((r for r in owntools.own_readers(self.workspace) if self._said(r.file) == given.get("path")), None)
            if reader is None:
                raise packs.PackError("There is no reader with this name")
            packs.trust(reader.file)
            return {"trusted": True}
        if what == "make":
            words = {k: str(given.get(k) or "")[:600] for k in ("about", "author", "licence")}
            name = re.sub(r"[^a-z0-9]+", "-", str(given.get("name", "")).lower()).strip("-")
            file, pack, care = packs.make(self.workspace, name, [str(f) for f in given.get("files") or []], version=str(given.get("version") or "1")[:40], replace=given.get("replace") is True, **words)
            return {**self._row(pack), "path": self._said(file), "care": care}
        if what == "new" and given.get("kind") in KINDS:
            from ..cli import written

            return {"path": self._said(written(str(given["kind"]), str(given.get("name", "")), self.workspace))}
        raise packs.PackError("There is nothing here that does this")

    def file(self, name: str) -> Path:
        """A pack that was made here, to save a copy of it."""
        path = self.workspace / name
        if Path(name).name != name or not name.endswith(packs.ENDING) or path.is_symlink() or not path.is_file():
            raise packs.PackError("There is no pack with this name")
        return path
