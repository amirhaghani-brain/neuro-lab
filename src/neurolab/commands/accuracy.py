"""``lab accuracy``: calculate known answers again, and say how far off NeuroLab is."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, List

import click

from .brainlab import findings
from .expert import JSON, REPORT, SAVE
from .science import explained, keep, print_json, screen


@click.command()
@click.argument("names", nargs=-1)
@click.option("--list", "listed", is_flag=True, help="Show every check and where its right answer comes from, without running it.")
@REPORT
@SAVE
@JSON
@click.pass_context
def accuracy(ctx, names, listed, report, save, as_json):
    """How right is NeuroLab? Compare it with known answers, on this computer.

    \b
    lab accuracy                 every check, in about a minute
    lab accuracy exact           problems that were solved on paper
    lab accuracy papers          results that are printed in papers
    lab accuracy simulators      what NEURON and NEST answer to the same question
    lab accuracy axon crowd      only these checks
    lab accuracy --list          what there is

    Some checks need the wiring of a worm or a fly, and are left out until you
    fetch it with lab connectome get. Exits with code 1 when a number is
    further off than it may be.
    """
    from ..engine import accuracy as A
    from ..views.present import show_recording

    console = screen()
    with explained():
        chosen = A.choose(names)
        if listed:
            _list(console, chosen)
            return
        found: List[Any] = []
        if not as_json:
            _begin(console, chosen)
        for one in A.run(chosen):
            found.append(one)
            if not as_json:
                _line(console, one)
        rec = A.report(found, names)
        if as_json:
            print_json(findings(rec))
        else:       # every number is in the report; here one line for each check has been said already
            show_recording(console, replace(rec, meta={**rec.meta, "panels": [q for q in rec.meta["panels"] if q["type"] == "bars"]}))
        if save:
            keep(ctx, console, rec, title=rec.name, report=report, quiet=as_json)
    ctx.exit(0 if all(o.ok for o in found if not o.missing) else 1)


def _begin(console: Any, chosen: Any) -> None:
    from ..views.present import heading

    seconds = sum(c.seconds for c in chosen)
    console.print()
    console.print(heading("How right is NeuroLab?", f"{len(chosen)} checks, " + ("about a minute" if 45 <= seconds < 100 else f"about {seconds / 60:.0f} minutes" if seconds >= 100 else f"about {max(1, round(seconds))} seconds")))
    console.print()


def _line(console: Any, one: Any) -> None:
    from rich.text import Text

    from ..views import ink

    sign, color = ("–", ink.MUTED) if one.missing else ("✓", ink.ACCENT) if one.ok else ("✗", ink.HOT)
    console.print(Text.assemble((sign, f"bold {color}"), " ", (one.check.title, "bold"), (f"  {one.said}", ink.MUTED)))


def _list(console: Any, chosen: Any) -> None:
    from rich.padding import Padding
    from rich.text import Text

    from ..engine.accuracy import GROUPS
    from ..views import ink
    from ..views.present import heading

    for group, (title, _) in GROUPS.items():
        mine = [c for c in chosen if c.group == group]
        if not mine:
            continue
        console.print()
        console.print(heading(title, f"lab accuracy {group}"))
        console.print()
        for c in mine:
            console.print(Text.assemble((c.key, f"bold {ink.ACCENT}"), ("  " + c.title, "bold"), *([(f"  needs: lab connectome get {c.needs}", ink.MUTED)] if c.needs else [])))
            console.print(Padding(Text(f"{c.asks} {c.source}.", style=ink.MUTED), (0, 0, 0, 2)))


COMMANDS = (accuracy,)
