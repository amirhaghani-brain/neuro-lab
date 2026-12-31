"""``lab flow``: run a canvas of blocks and wires without the window."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import click

from ..core.packs import find, homes
from .brainlab import _present
from .expert import JSON, REPORT, SAVE
from .science import TIME, explained, progress, reads, screen, short

EXAMPLES = Path(__file__).resolve().parent.parent / "data" / "flows"


class Change(click.ParamType):
    """``b2.rate=20``, or ``"Thirty neurons.rate=20"`` with the name that stands on the block."""

    name = "block.setting=value"

    def convert(self, value: Any, param: Any, ctx: Any) -> Tuple[str, str, str]:
        if not isinstance(value, str):
            return value
        where, sign, said = value.partition("=")
        block, dot, key = where.rpartition(".")
        if not (sign and dot and block.strip() and key.strip()):
            self.fail(f"'{value}' should look like b2.rate=20", param, ctx)
        return block.strip(), key.strip(), said.strip()


def examples() -> List[Dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(EXAMPLES.glob("*.flow"))]


def _listed(console: Any, workspace: Path) -> None:
    from ..views.present import heading, table

    console.print(heading("Examples", "lab flow digits"))
    console.print(table(["", ""], [[x["id"], x["title"]] for x in examples()]))
    own = [p for home in homes(workspace, "flows") for p in sorted(home.glob("*.flow"))]
    if own:
        console.print()
        console.print(heading("Yours", "in flows/"))
        for p in own:
            console.print(f"  {short(p)}", markup=False)
    console.print()
    console.print("See and change them in the window with: lab studio --at canvas", style="grey58", markup=False)


def _find(name: str, workspace: Path) -> Any:
    from ..engine.language.formula import closest

    for p in (Path(name).expanduser(), workspace / name, workspace / "flows" / name, workspace / "flows" / f"{name}.flow"):
        if p.is_file():
            return p
    known = {x["id"]: x for x in examples()}
    if name in known:
        return known[name]
    packed = find(name, workspace, "flows")
    if packed:
        return packed
    raise click.ClickException(f"There is no canvas called '{name}'.{closest(name, list(known))} Run `lab flow` to list them.")


def _changed(flow: Any, changes: Any) -> None:
    """Put new values into the settings of the blocks. A setting tells what it can be."""
    kinds = flow.kinds()
    for block, key, said in changes:
        b = flow.block(block)
        known = {s["key"]: s for s in kinds[b["kind"]].settings} if b["kind"] in kinds else {}
        if key not in known:
            raise ValueError(f"{flow._said(b)} has no setting '{key}'. It has: {', '.join(known) or 'none'}")
        s = known[key]
        b["set"][key] = said.lower() in ("yes", "true", "on", "1") if s["type"] == "toggle" else said
        kinds[b["kind"]].fill(b["set"])
        if s["type"] == "choice" and said not in [o[0] for o in s["options"]]:
            raise ValueError(f"{key} can be: {', '.join(o[0] for o in s['options'])}")


@click.command("flow")
@click.argument("name", required=False, default="")
@click.option("--set", "changes", multiple=True, type=Change(), help="Change a setting of a block first, such as --set b2.rate=20. Repeat it for more.")
@click.option("-t", "--time", "time", type=TIME, help="How long to simulate, such as 2s or 500ms.")
@click.option("--show", "shown", multiple=True, metavar="BLOCK", help="Show the charts of this block, by its id or its name. Without it: those at the end.")
@click.option("--scripts", is_flag=True, help="Let Python inside the file run. Read it first.")
@REPORT
@JSON
@SAVE
@click.pass_context
def flow_cmd(ctx, name, changes, time, shown, scripts, report, as_json, save):
    """Run a canvas: blocks that are joined by wires, as you built them in the window.

    \b
    lab flow                               list the examples and your own
    lab flow digits                        ten networks that each know one number
    lab flow flows/mine.flow --set b2.rate=20
    lab flow translate --show "Thirty neurons" --report

    The numbers are the same as in the window, because the same engine works.
    """
    from ..engine.runs import find_run
    from ..flow import Flow
    from ..flow.own import asking, python_in
    from ..views.present import number, table

    console = screen()
    workspace = ctx.obj["workspace"]
    if not name:
        _listed(console, workspace)
        return
    with explained():
        found = _find(name, workspace)
        flow = Flow(found, workspace=workspace)
        if not isinstance(found, dict):
            reads(ctx, found, "program")
        if time:
            flow.data["time"] = float(time)
        _changed(flow, changes)
        for text in [str((b.get("set") or {}).get("from") or "") for b in flow.blocks() if b["kind"] == "recording"]:
            if text.startswith("practice/"):
                reads(ctx, text)
            elif text.startswith("run/"):
                reads(ctx, find_run(workspace / "results", text[4:]))
            elif (workspace / text).is_file():
                reads(ctx, workspace / text)
        waits = asking(workspace)
        python = [flow._said(b) for b in flow.blocks() if python_in({"blocks": [b]}, waits)]
        if python and not scripts and not isinstance(found, dict):
            raise ValueError(f"This canvas holds Python ({', '.join(python)}). Read it first, then run it with --scripts.")
        count = max(1, len([b for b in flow.blocks() if b["kind"] != "note"]))
        ready: List[Dict[str, Any]] = []
        with progress(flow.title) as told:
            def hear(news: Dict[str, Any]) -> None:
                if news["state"] == "done" and "text" in news:
                    ready.append(news)
                told(min(1.0, (len(ready) + (news.get("part") or 0)) / count), f"{len(ready)} of {count} blocks")

            done = flow.run(hear)
        rec = flow.recording(done, [flow.block(s)["id"] for s in shown])
    rec.meta["command"] = " ".join(["lab flow", _quoted(name), *(f"--set {_quoted(f'{a}.{b}={c}')}" for a, b, c in changes), *([f"--time {time:g}ms"] if time else []),
                                    *(f"--show {_quoted(s)}" for s in shown), *(["--scripts"] if scripts else [])])
    if not as_json:
        console.print(table(["", "", "seconds"], [[flow.name(r["block"]), r["text"], number(round(r["seconds"], 2)) if r["seconds"] >= 0.01 else ""] for r in ready], right=(2,)))
        console.print()
    _present(ctx, console, rec, title=flow.title, report=report, as_json=as_json, save=save)


def _quoted(text: str) -> str:
    return f'"{text}"' if any(c in text for c in " ()&;|<>") else text


COMMANDS = (flow_cmd,)
