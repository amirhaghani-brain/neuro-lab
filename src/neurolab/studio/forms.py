"""Every ``lab`` command as a form, made from the command itself, so that the two can never differ."""

from __future__ import annotations

import shlex
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

import click

HIDDEN = {"help"}
ASIDE = {"save", "report", "as_json", "browser", "output"}          # where an answer goes does not change it


def _find(words: List[str]) -> Tuple[Any, List[str]]:
    """The click command that WORDS start with, and the words that name it."""
    from ..cli import main

    here: Any = main
    path: List[str] = []
    context = click.Context(main)
    for word in words:
        if not isinstance(here, click.Group):
            break
        found = here.get_command(context, word)
        if found is None:
            break
        here = found
        path.append(word)
    return here, path


def _field(p: click.Parameter) -> Dict[str, Any]:
    kind = p.type
    out: Dict[str, Any] = {"name": p.name, "many": bool(getattr(p, "multiple", False) or p.nargs == -1), "need": bool(p.required), "help": ""}
    if isinstance(p, click.Option):
        out.update(flags=list(p.opts), off=list(p.secondary_opts), help=p.help or "", flag=bool(p.is_flag), on=bool(p.is_flag and p.default is True))
    else:
        out.update(argument=True, label=(p.human_readable_name or p.name or "").lower())
    if isinstance(kind, click.Choice):
        out["choices"] = [str(c) for c in kind.choices]
    elif isinstance(kind, (click.types.IntRange, click.types.FloatRange)):
        out.update(number=True, low=kind.min, high=kind.max)
    elif isinstance(kind, (click.types.IntParamType, click.types.FloatParamType)):
        out["number"] = True
    default = p.default
    if isinstance(default, (int, float, str)) and not isinstance(default, bool) and default != "":
        out["value"] = default
    return out


def form(command: str) -> Dict[str, Any]:
    words = shlex.split(command)[1:2]
    return _form(command) if words == ["tool"] else _kept(command)          # a tool of your own can change at any time


@lru_cache(maxsize=64)
def _kept(command: str) -> Dict[str, Any]:
    return _form(command)


def _form(command: str) -> Dict[str, Any]:
    words = shlex.split(command)
    words = words[1:] if words and words[0] in ("lab", "neurolab") else words
    found, path = _find(words)
    if isinstance(found, click.Group) or not path:
        return {"path": path, "help": "", "fields": []}
    fields = [_field(p) for p in found.params if p.name not in HIDDEN and not getattr(p, "hidden", False)]
    return {"path": path, "help": (found.help or "").split("\n\n")[0].replace("\n", " ").strip(), "fields": fields}


def settings(command: str) -> List[Dict[str, Any]]:
    """What a kept command says beside the usual: every setting with the value it had and the one it has by itself.

    The words are read by the command itself, so nothing is guessed. A command that cannot be read any more, such as one of
    a tool that is gone, gives nothing."""
    try:
        words = shlex.split(command)
        found, path = _find(words[1:])
        if isinstance(found, click.Group) or not path:
            return []
        given, _, order = found.make_parser(click.Context(found)).parse_args(words[1 + len(path):])
    except (ValueError, click.ClickException, LookupError):
        return []
    out = []
    for p in dict.fromkeys(order):
        value = given.get(p.name)
        if p.name in ASIDE or value is None or value == p.default or value == () or str(value) == str(p.default):
            continue
        name = max(p.opts, key=len).lstrip("-") if isinstance(p, click.Option) else (p.human_readable_name or p.name).lower()
        many = value if isinstance(value, (tuple, list)) else [value]
        usual = p.default if isinstance(p.default, (str, int, float)) and not isinstance(p.default, bool) and p.default != "" else None
        out.append({"name": name.replace("-", " ").replace("_", " "), "key": p.name, "value": ["yes" if v is True else "no" if v is False else str(v) for v in many], "usual": usual,
                    "help": getattr(p, "help", None) or "", "argument": isinstance(p, click.Argument)})
    return out


def own_tools(workspace: Path) -> List[Dict[str, Any]]:
    """The tools that somebody wrote for this project, as the page of tools shows them."""
    from ..engine.owntools import own_tools as written

    out = []
    for t in written(workspace):
        command = shlex.join(["lab", "tool", t.name, *(str(q.default) for q in t.inputs if q.kind == "recording" and q.default is not None)])
        about = f"It cannot be used yet: {t.trouble}" if t.trouble else t.about or f"A tool from {t.file.name}."
        out.append({"id": f"own/{t.name}", "name": t.title, "group": "Yours", "question": t.question, "about": about, "commands": [command], "level": "start", "says": "", "needs": [], "guide": "extend", "form": form(command)})
    return out


def all_tools() -> List[Dict[str, Any]]:
    """The tools with their questions, examples and forms."""
    from ..engine.files.opendata import DATASETS, size_text
    from ..core.toolbox import LEVELS, TOOLS

    out = []
    for t in TOOLS:
        needs = [{"id": n, "here": bool(DATASETS[n].here), "size": size_text(DATASETS[n].size)} for n in t.needs.split()]
        out.append({"id": t.id, "name": t.name, "group": t.group, "question": t.question, "about": t.about, "commands": list(t.commands), "level": t.level,
                    "says": LEVELS[t.level], "needs": needs, "guide": t.guide, "form": form(t.commands[0])})
    return out
