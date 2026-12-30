"""The export page: a run, a program or a model file in, a program for another language or simulator out."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, Mapping

from ..engine.translate import anywhere

PATIENCE = 25.0          # seconds that NeuroLab may spend on its own run before it gives up on a comparison


class Exports:
    def __init__(self, workspace: Path, run: Callable[[str], Any]) -> None:
        self.workspace, self.run = workspace, run
        self.kept: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self.lock = threading.Lock()

    def source(self, given: Mapping[str, Any]) -> Any:
        """What to translate, from what the page sent."""
        if given.get("run"):
            return self.run(str(given["run"])).load()
        text, name = str(given.get("text") or ""), Path(str(given.get("name") or "model.neuro"))
        if not text.strip():
            raise ValueError("There is nothing to export yet.")
        if name.suffix == ".toml":
            return anywhere.from_toml(text, name.stem, self.workspace / "models")
        from ..engine.language.neuro import NeuroError, compile_text

        try:
            return compile_text(text, name.stem, self.workspace / "models")
        except NeuroError as error:
            raise ValueError(f"Line {error.line}: {error.message}" if error.line else error.message) from None

    def __call__(self, given: Mapping[str, Any]) -> Dict[str, Any]:
        """The file for one target, and every target with the reason where this model cannot go."""
        source = self.source(given)
        plan = anywhere.plan_of(source)
        mark = hashlib.sha256(json.dumps([given.get("run"), given.get("text")], default=str).encode()).hexdigest()
        targets = [{"key": t.key, "name": t.name, "kind": t.kind, "about": t.about, "why": why} for t, why in anywhere.everywhere(plan)]
        goal = anywhere.target_of(str(given.get("to") or "python"))
        out: Dict[str, Any] = {"name": str(given.get("title") or plan.name), "targets": targets, "to": goal.key, "neurons": plan.neurons, "random": plan.is_random}
        if anywhere.refusal(plan, goal.key):
            return out
        answer: Dict[str, Any] = {}
        if given.get("check") and goal.key not in ("brian2", "xppaut"):
            with self.lock:                                       # one at a time: the page asks again when another language is chosen
                if mark not in self.kept:
                    self.kept[mark] = anywhere.answer_of(plan, limit=PATIENCE)
                    while len(self.kept) > 12:
                        self.kept.popitem(last=False)
                answer = self.kept[mark]
        own = Path(str(given.get("name") or "")).stem if given.get("text") else ""
        w = anywhere.write(replace(plan, reference=plan.reference or str(given.get("about") or "")) if goal.key != "brian2" else source, goal.key, answer=answer, name=str(given.get("title") or own))
        return {**out, "file": w.file, "text": w.text, "needs": w.needs, "run": list(w.run), "check": w.check}

    def save(self, file: str, text: str) -> Dict[str, Any]:
        """Into exports/ of the workspace, never over a file that is there."""
        name = Path(file).name
        stem, dot, ending = name.rpartition(".")
        if not dot or "." + ending not in {t.ending for t in anywhere.TARGETS.values()} or not stem.replace("-", "").replace("_", "").isalnum():
            raise ValueError("That is not a file name for an export.")
        folder = self.workspace / "exports"
        folder.mkdir(parents=True, exist_ok=True)
        target, k = folder / name, 2
        while target.exists() and target.read_text(encoding="utf-8", errors="replace") != text:
            target, k = folder / f"{stem}_{k}.{ending}", k + 1
        fresh = folder / f".{secrets.token_hex(6)}.part"
        fresh.write_text(text, encoding="utf-8")
        fresh.replace(target)
        return {"path": target.relative_to(self.workspace).as_posix(), "same_name": target.name == name}


def imported(given: Mapping[str, Any]) -> Dict[str, Any]:
    """Model files of another tool, sent by the page as text: the program in Neuro. No file of this computer is opened for it."""
    from ..engine.translate.incoming import ENDINGS, arrive

    files = {Path(str(k)).name: str(v) for k, v in dict(given.get("files") or {}).items()}
    names = [n for n in files if Path(n).suffix.lower() in ENDINGS]
    if not names:
        raise ValueError("Choose a file that ends in .nml (NeuroML) or .ode (XPPAUT).")
    asked = {n for text in files.values() for n in files if n in text}                # a file that another one includes is not the first
    first = next((n for n in names if files[n].lstrip()[:400].lower().find("<lems") >= 0), None) or next((n for n in names if n not in asked), names[0])
    made = arrive(Path(first), files[first], files)
    return {"name": f"{Path(first).stem}.neuro", "text": made.text, "source": made.source, "notes": list(made.notes)}
