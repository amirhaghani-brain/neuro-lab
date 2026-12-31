"""``lab tool`` and ``lab pack``: use tools of your own like all others, and share what you made as one file."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional

import click

from ..views import ink
from .brainlab import _present
from .expert import JSON, REPORT, SAVE
from .science import explained, load_result, print_json, reads, screen, short


def _workspace(ctx: Optional[click.Context]) -> Path:
    from ..core.packs import here

    return Path(ctx.obj["workspace"]) if ctx is not None and ctx.obj else here()


class OwnTools(click.Group):
    """Every ``tools/*.py`` of the project is a command. The files are read for this, and not run."""

    def list_commands(self, ctx: click.Context) -> List[str]:
        from ..engine.owntools import own_tools

        return [t.name for t in own_tools(_workspace(ctx))] if ctx.obj else []       # the guide lists only what everybody has

    def get_command(self, ctx: click.Context, name: str) -> Optional[click.Command]:
        from ..engine.owntools import find_tool

        try:
            return _command(find_tool(name, _workspace(ctx)))
        except LookupError as error:
            if ctx.obj:
                raise click.ClickException(str(error.args[0])) from None
            return None


def _command(tool: Any) -> click.Command:
    """A tool as a command, with one option for each of its inputs."""
    params: List[click.Parameter] = []
    for q in tool.inputs:
        if q.kind == "recording":
            params.append(click.Argument([q.name], required=q.need, default=q.default))
            continue
        flag = "--" + q.name.replace("_", "-")
        if q.kind == "yes":
            params.append(click.Option([f"{flag}/--no-{flag[2:]}", q.name], default=bool(q.default), help=q.help, show_default=True))
        else:
            kind = click.Choice(q.choices) if q.kind == "choice" else {"number": click.FLOAT, "whole": click.INT}.get(q.kind, click.STRING)
            params.append(click.Option([flag, q.name], type=kind, default=q.default, required=q.need, help=q.help, show_default=q.default is not None))

    @click.pass_context
    def go(ctx: click.Context, report: bool, save: bool, as_json: bool, **values: Any) -> None:
        from ..engine.owntools import run_tool

        console = screen()
        with explained():
            words = ["lab", "tool", tool.name]
            for q in tool.inputs:
                value = values[q.name]
                if q.kind == "recording":
                    words.append(str(value))
                elif value != q.default:
                    flag = "--" + q.name.replace("_", "-")
                    words += [flag if value else f"--no-{flag[2:]}"] if q.kind == "yes" else [flag, str(value)]
            given = {q.name: load_result(ctx, str(values[q.name])) if q.kind == "recording" else values[q.name] for q in tool.inputs}
            reads(ctx, tool.file, "program")
            rec = run_tool(tool, given, command=shlex.join(words))
            _present(ctx, console, rec, report=report, as_json=as_json, save=save)

    about = "\n\n".join(t for t in (tool.trouble and f"It cannot be used yet: {tool.trouble}", tool.question, tool.about, tool.source and f"Source: {tool.source}") if t)
    command = click.Command(tool.name, params=params, callback=go, help=about, short_help=tool.question)
    for more in (REPORT, SAVE, JSON):
        more(command)
    return command


@click.group(cls=OwnTools, invoke_without_command=True, no_args_is_help=False, subcommand_metavar="NAME [INPUTS]...")
@click.pass_context
def tool(ctx):
    """Run a tool of your own.

    A tool is a Python file in tools/ with a function called tool. Its inputs
    become options, and what it returns becomes a result with a report.

    \b
    lab new tool irregular          write a first one, which works as it stands
    lab tool                        list yours
    lab tool irregular --help       what one of them asks for
    lab tool irregular last         run it on your last result
    """
    if ctx.invoked_subcommand:
        return
    from rich.text import Text

    from ..engine.owntools import own_tools
    from ..views.present import heading

    console, mine = screen(), own_tools(_workspace(ctx))
    if not mine:
        console.print("You have no tools of your own yet. Start with: lab new tool my-tool", markup=False)
        return
    console.print()
    console.print(heading("Your tools", "in tools/, and in packs"))
    console.print()
    for t in mine:
        console.print(Text.assemble((t.name, f"bold {ink.ACCENT}"), f"  {t.question}", *([(f"  {t.trouble}", ink.HOT)] if t.trouble else [])))


@click.group(invoke_without_command=True)
@click.pass_context
def pack(ctx):
    """Share what you made as one file, and add what others made.

    A pack holds models, tools, blocks, file readers, canvases and
    connectomes. Adding one puts it into packs/ of this project, and
    everything in it works under its name, such as my-pack/my-cell.

    \b
    lab pack                                  the packs of this project
    lab pack make my-lab                      put everything of yours into my-lab.neuropack
    lab pack make my-lab models/fast.toml     only this
    lab pack look my-lab.neuropack            what is in a file, before you add it
    lab pack add my-lab.neuropack             add its models, canvases and connectomes
    lab pack remove my-lab                    take it away again
    """
    if ctx.invoked_subcommand:
        return
    from ..core.packs import packs
    from ..views.present import heading

    console, all_ = screen(), packs(_workspace(ctx))
    if not all_:
        console.print("There is no pack in this project. Add one with: lab pack add FILE", markup=False)
        return
    for p in all_:
        console.print()
        console.print(heading(p.title, f"{p.name}, version {p.version}"))
        _tell(console, p)


def _tell(console: Any, p: Any) -> None:
    lines = [p.about, f"It holds {p.told()}.", " · ".join(x for x in (p.author and f"By {p.author}", p.licence and f"Licence: {p.licence}", p.home) if x),
             p.needs and f"Its programs need these Python packages: {', '.join(p.needs)}", p.installed and "It came with a Python package.",
             p.left and f"Left out: {len(p.left)} Python {'file' if len(p.left) == 1 else 'files'} ({', '.join(p.left[:6])}{' ...' if len(p.left) > 6 else ''}). Add the pack again with --programs if you trust whoever made it."]
    for line in lines:
        if line:
            console.print(line, markup=False)


@pack.command(name="look")
@click.argument("file")
@click.argument("name", required=False)
@JSON
@click.pass_context
def look_(ctx, file, name, as_json):
    """Show what is in a pack without adding it. With NAME, show one of its texts."""
    from ..core.packs import as_rows, look, text_of
    from ..views.present import heading, table

    console = screen()
    with explained():
        file = _file(ctx, file)
        if name:
            click.echo(text_of(file, name))
            return
        p = look(file)
        if as_json:
            print_json(as_rows(p))
            return
        console.print()
        console.print(heading(p.title, f"{p.name}, version {p.version}"))
        _tell(console, p)
        console.print()
        console.print(table(["", ""], [[f, f"{p.sizes.get(f, 0):,} bytes"] for f in p.files]))
        if p.programs:
            console.print()
            console.print(PYTHON, markup=False)
            console.print(f"Read one first with: lab pack look {short(file)} {p.programs[0]}", style=ink.MUTED, markup=False)


def _file(ctx: click.Context, text: str) -> Path:
    """The pack file somebody means: a path, or a name in this project, with or without its ending."""
    from ..core.packs import ENDING, PackError

    for path in (Path(text).expanduser(), _workspace(ctx) / text, _workspace(ctx) / f"{text}{ENDING}"):
        if path.is_file():
            return path
    raise PackError(f"There is no pack file at {text}")


PYTHON = "Python files can do whatever you can do on this computer. They stay out unless you add the pack with --programs."


@pack.command()
@click.argument("file")
@click.option("--programs", is_flag=True, help="Add its Python files as well. Only if you trust whoever made it: they can do whatever you can do on this computer.")
@click.option("--replace", is_flag=True, help="Replace the pack that has this name.")
@click.pass_context
def add(ctx, file, programs, replace):
    """Add a pack to this project."""
    from ..core.packs import add as put
    from ..views.present import heading

    console = screen()
    with explained():
        p = put(_file(ctx, file), _workspace(ctx), programs=programs, replace=replace)
        console.print()
        console.print(heading(f"Added {p.title}", short(p.folder)))
        _tell(console, p)
        for line in _first_steps(p):
            console.print(line, style=ink.MUTED, markup=False)


def _first_steps(p: Any) -> List[str]:
    """One command that uses each kind of thing."""
    steps: Dict[str, str] = {"models": "lab sim", "tools": "lab tool", "flows": "lab flow"}
    return [f"Try: {command} {p.name}/{Path(first).relative_to(folder).with_suffix('').as_posix()}" for folder, command in steps.items() for first in [f for f in p.of(folder) if not f.endswith(".swc")][:1]]


@pack.command()
@click.argument("name")
@click.argument("files", nargs=-1)
@click.option("--about", default="", help="One sentence: what is it for?")
@click.option("--by", "author", default="", help="Your name, if you want it in the pack.")
@click.option("--licence", default="", help="What others may do with it, such as MIT or CC BY 4.0.")
@click.option("--version", default="1", show_default=True)
@click.option("--needs", multiple=True, metavar="PACKAGE", help="A Python package that its programs import. Repeat it for more.")
@click.option("--output", "to", type=click.Path(dir_okay=False, path_type=Path), help="Where the file goes. Default: NAME.neuropack in this project.")
@click.option("--replace", is_flag=True, help="Replace the file if it is there.")
@click.pass_context
def make(ctx, name, files, about, author, licence, version, needs, to, replace):
    """Put FILES of this project into one pack. Without FILES, everything you made: models, tools, blocks, readers, canvases and connectomes."""
    from ..core.packs import make as put
    from ..views.present import table

    console = screen()
    with explained():
        made, p, care = put(_workspace(ctx), name, files, to=to, about=about, author=author, licence=licence, version=version, needs=needs, replace=replace)
        console.print(table(["", ""], [[f, f"{p.sizes.get(f, 0):,} bytes"] for f in p.files]))
        console.print()
        console.print(f"Wrote {short(made)} with {p.told()}.", markup=False, soft_wrap=True)
        for line in care:
            console.print(f"Look at this before you share it: {line}.", style=ink.WARM, markup=False, soft_wrap=True)
        if not licence:
            console.print("Without a licence, others may look at it but not use it. Say what they may do with --licence.", style=ink.MUTED, markup=False)


@pack.command()
@click.argument("name")
@click.pass_context
def remove(ctx, name):
    """Take a pack out of this project. Its folder in packs/ is deleted, with changes you made in it."""
    from ..core.packs import remove as take

    with explained():
        gone = take(name, _workspace(ctx))
        screen().print(f"Removed {short(gone)}", markup=False)


COMMANDS = (tool, pack)
