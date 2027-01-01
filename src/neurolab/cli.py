"""The `neurolab` and `lab` commands."""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path
from typing import List, Optional

import click
from rich.console import Console
from rich.table import Table
from rich.text import Text

from . import __version__
from .commands import accuracy, analyses, brainlab, connect, engineering, expert, packs as sharing, science, wiring
from .core import packs
from .core.calm import one_thread
from .core.doctor import DiagnosticCheck, run_diagnostics
from .core.launcher import run_script_interactive
from .core.package import WINDOWS
from .core.workspace import (
    TOOLS,
    create_file_from_template,
    Found,
    find_workspace,
    list_workspace_registry,
    locate_file,
)
from .views import ink

one_thread()
console = Console(highlight=False)

SECTIONS = (
    ("Simulate", ("sim", "flow", "models", "brain", "connectome")),
    ("Understand a model", ("phase", "bifurcation", "map", "sensitivity", "accuracy")),
    ("Your data", ("open", "analyze", "fit", "check", "example", "data")),
    ("Neuroengineering", ("stim", "sort", "decode")),
    ("Your own", ("tool", "pack")),
    ("Saved runs", ("results", "show", "repeat", "compare")),
    ("Other tools and languages", ("import", "export")),
    ("Workspace", ("new", "run", "list", "find", "editor", "projects", "doctor")),
    ("Other ways in", ("studio", "learning", "desktop", "tui", "shell", "mcp", "docs")),
)
OWN = ("cell", "network", "brain")
WRITTEN = ("tool", "block", "reader")
REASONS = {
    "parent": "a folder above this one", "remembered": "the project you chose last", "home": "the default",
}


class Sections(click.Group):
    """Help that is grouped by what people want to do."""

    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        for name, commands in SECTIONS:
            rows = [(c, self.commands[c].get_short_help_str(66)) for c in commands if c in self.commands]
            if rows:
                with formatter.section(name):
                    formatter.write_dl(rows)


@click.group(cls=Sections, invoke_without_command=True, context_settings={"help_option_names": ["-h", "--help"], "max_content_width": 100})
@click.version_option(version=__version__, prog_name="neurolab")
@click.option("--workspace", "-w", type=click.Path(exists=True, file_okay=False, path_type=Path),
              help="The project folder to work in, instead of this one.")
@click.pass_context
def main(ctx: click.Context, workspace: Optional[Path]) -> None:
    """NeuroLab: simulate, record, fit and check neurons from the terminal.

    \b
    lab                              the dashboard
    lab sim izhikevich chattering    simulate a neuron
    lab open cell1.abf               look inside a recording
    lab fit cell1.abf                fit a model to it
    lab check last                   find out whether to trust a result
    """
    from .commands.shell import interactive_repl, is_interactive_terminal

    for stream in (sys.stdout, sys.stderr):              # on Windows a pipe or a file gets the old signs of the country, which lack ours
        if WINDOWS and isinstance(stream, io.TextIOWrapper) and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8")
    found = find_workspace()
    path = workspace.resolve() if workspace else found.path
    ctx.ensure_object(dict)
    ctx.obj["workspace"] = path
    packs.use(path)
    if ctx.invoked_subcommand is None:
        # The dashboard on a real terminal, the scriptable prompt when piped.
        if is_interactive_terminal():
            launch_tui(path)
        else:
            interactive_repl(path)
    elif not workspace and found.reason in REASONS and ctx.invoked_subcommand not in ("doctor", "models", "tui", "shell", "mcp", "docs", "studio", "learning", "desktop"):
        # Never work somewhere else without saying so.
        click.echo(click.style(f"Workspace: {path} ({REASONS[found.reason]})", dim=True), err=True)


for command in (*science.COMMANDS, *accuracy.COMMANDS, *brainlab.COMMANDS, *expert.COMMANDS, *analyses.COMMANDS, *engineering.COMMANDS, *connect.COMMANDS, *wiring.COMMANDS, *sharing.COMMANDS):
    main.add_command(command)


def launch_tui(workspace: Path) -> None:
    """Launch the full-screen dashboard."""
    from .tui.app import NeuroLabApp

    NeuroLabApp(workspace_path=workspace).run()


@main.command()
@click.pass_context
def tui(ctx: click.Context) -> None:
    """Open the full-screen dashboard."""
    launch_tui(ctx.obj["workspace"])


@main.command()
@click.option("--port", type=click.IntRange(0, 65535), default=0, help="Use this port. Without it, any free one.")
@click.option("--browser/--no-browser", default=True, show_default=True, help="Open the window. Without it, only the address is printed.")
@click.option("--at", default="", help="The page to open first, such as station, learn or brain.")
@click.option("--window", is_flag=True, help="Open it as an application: a window of its own that ends the Studio when you close it.")
@click.pass_context
def studio(ctx: click.Context, port: int, browser: bool, at: str, window: bool) -> None:
    """Learn and work in one window: lessons, the Station, the brain and every tool.

    The window opens in your browser, but nothing leaves this computer: only
    the window that this command opened can reach it. Press Ctrl C here to stop.
    """
    from .studio.server import run_studio

    if window:
        from .studio.app import run_app

        # An icon has no folder that it is started in. So the usual places count, and the first start makes one.
        found = Found(ctx.obj["workspace"], "asked") if ctx.parent and ctx.parent.params.get("workspace") else find_workspace(Path.home())
        run_app(Path.home() / "neuro-lab" if found.reason == "none" else found.path, at)
        return
    try:
        run_studio(ctx.obj["workspace"], port, browser, at)
    except OSError as error:
        raise click.ClickException(f"The Studio could not start: {error.strerror or error}" + (". Is it already open? Leave out --port to use another one." if port else "")) from None


@main.command()
@click.option("--json", "as_json", is_flag=True, help="For programs and assistants: where you are, and the rules for a tutor.")
def learning(as_json: bool) -> None:
    """See what you solved in the projects, and what comes back when.

    The Studio writes this down on your computer while you learn. An AI
    assistant can read it with `lab mcp` and be your tutor.
    """
    import json

    from .assistant import tutor

    if as_json:
        click.echo(json.dumps(tutor.lesson(), ensure_ascii=False, indent=2))
        return
    found = tutor.progress()
    if not found["projects"]:
        console.print(found["note"], markup=False)
        return
    table = Table(box=None, padding=(0, 2, 0, 0), pad_edge=False)
    for name in ("project", "solved by you", "from an empty page", "ideas learned"):
        table.add_column(name, header_style="bold")
    for row in found["projects"]:
        table.add_row(f"{row['number']}. {row['title']}", f"{row['solved']} of {row['tasks']}", "yes" if row.get("built") else "", f"{row.get('learned', 0)} of {row.get('ideas', 0)}")
    console.print(table)
    days = [i["comes back in days"] for i in found["ideas"] if i["comes back in days"]]
    if found["waiting"] or days:
        console.print(f"\nQuestions that are waiting for you: {found['waiting']}. Answer them with: lab studio --at learn" if found["waiting"] else f"\nThe next questions come in {min(days)} day{'' if min(days) == 1 else 's'}.")
    console.print("An idea counts as learned when you still knew it, without help, three weeks later.", style="dim")


@main.command()
@click.option("--remove", is_flag=True, help="Take it out again.")
def desktop(remove: bool) -> None:
    """Add NeuroLab to the application menu of your desktop.

    The AppImage also gives your terminal the word lab. A command of that name
    that you have already is left as it is.
    """
    from .studio.app import add_to_menu, remove_from_menu

    if WINDOWS:
        raise click.ClickException("On Windows the installer puts NeuroLab into the Start menu, and takes it out again.")
    for path in remove_from_menu() if remove else add_to_menu():
        click.echo(f"{'Removed' if remove else 'Wrote'} {path}")


@main.command()
@click.pass_context
def shell(ctx: click.Context) -> None:
    """Open the classic prompt."""
    from .commands.shell import interactive_repl

    interactive_repl(ctx.obj["workspace"])


@main.command()
@click.pass_context
def mcp(ctx: click.Context) -> None:
    """Let an AI assistant use NeuroLab as a tool.

    This starts a server for the Model Context Protocol. Assistants start it
    themselves, once you have told them about it. For Claude Code:

    \b
    claude mcp add neurolab -- lab -w /path/to/your/project mcp

    The assistant can then simulate, open recordings, fit and check with the
    same engine as you, and every result names the command that repeats it.
    """
    from .assistant.mcp import serve

    if sys.stdin.isatty():
        raise click.ClickException("This is for AI assistants, which start it themselves. See: lab mcp --help")
    serve(ctx.obj["workspace"])


@main.command()
@click.argument("page", required=False)
@click.option("--output", "-o", type=click.Path(dir_okay=False, path_type=Path), help="Write the page to this file.")
@click.option("--browser/--no-browser", default=True, help="Open the page.", show_default=True)
def docs(page: Optional[str], output: Optional[Path], browser: bool) -> None:
    """Read how to use NeuroLab: lessons, guides and a reference.

    \b
    lab docs                the first page
    lab docs lesson-1       a page by its name
    lab docs decode         what a command, a tool or a model does

    It is one page that works without a network.
    """
    from .commands.science import explained, screen, short, show_page
    from .views.docs import place, write_docs

    with explained():
        path = write_docs(output, place(page) if page else "")
        if output:
            click.echo(f"The documentation is in {short(path)}")
        if browser:
            show_page(screen(), path)
        elif not output:
            click.echo(str(path))


# -- workspace ------------------------------------------------------------------------


def cmd_doctor(checks: Optional[List[DiagnosticCheck]] = None, deep: bool = False) -> int:
    """Show what is installed. Returns how many checks failed."""
    console = Console(highlight=False)
    checks = run_diagnostics(deep) if checks is None else checks
    console.print()
    console.print(Text.assemble(("▍", ink.ACCENT), ("Toolchain Diagnostics", "bold")))
    console.print()
    marks = {"OK": ("✓", ink.GOOD), "WARN": ("!", ink.WARN), "FAIL": ("✗", ink.BAD)}
    table = Table(box=None, padding=(0, 2, 0, 0), show_header=False, expand=True, pad_edge=False)
    table.add_column(width=1, no_wrap=True)
    table.add_column(no_wrap=True)
    table.add_column(style="grey58", no_wrap=True, max_width=22, overflow="ellipsis")
    # Keep each check on one line; long details are expanded in the notes below.
    table.add_column(ratio=1, style="grey58", no_wrap=True, overflow="ellipsis")
    for check in checks:
        sign, color = marks.get(check.status, ("?", ""))
        table.add_row(Text(sign, style=f"bold {color}"), Text(check.name), Text(check.version or "missing"), Text(check.details))
    console.print(table)
    console.print()
    problems = [c for c in checks if c.status != "OK"]
    if not problems:
        console.print("All checks passed.", style="bold")
    else:
        # Expand anything that is not OK so the actionable text is never truncated.
        console.print("Attention needed:", style="bold")
        for check in problems:
            sign, color = marks.get(check.status, ("?", ""))
            console.print(Text.assemble((f"  {sign} ", f"bold {color}"), (check.name, "bold"), f"  {check.details}"))
    return sum(c.status == "FAIL" for c in checks)


@main.command()
@click.option("--deep", is_flag=True, help="Start every package once, to find ones that are installed but broken.")
@click.pass_context
def doctor(ctx: click.Context, deep: bool) -> None:
    """See which frameworks and tools are installed."""
    cmd_doctor(deep=deep)


@main.command(name="list")
@click.pass_context
def list_cmd(ctx: click.Context) -> None:
    """List the models and notebooks in the workspace."""
    workspace: Path = ctx.obj["workspace"]
    registry = list_workspace_registry(workspace)
    console = Console(highlight=False)
    console.print()
    console.print(Text.assemble(("▍", ink.ACCENT), ("Models and notebooks", "bold"), (f"   {workspace}", "grey58")))
    names = {"unclassified": "Other models", "root": "In the main folder"}
    for group, files in registry.items():
        console.print()
        console.print(Text(names.get(group) or TOOLS[group].name, style="bold"))
        for file in files:
            console.print(Text(f"  {file.relative_to(workspace) if file.is_relative_to(workspace) else file}"))
    if not registry:
        console.print("\nNothing here yet. Start one with: lab new brian2 my_model")


@main.command()
@click.argument("query", required=False)
@click.pass_context
def find(ctx: click.Context, query: Optional[str]) -> None:
    """Find a file in the workspace."""
    from .commands.shell import cmd_find_file, is_interactive_terminal

    cmd_find_file(ctx.obj["workspace"], query if query is not None or is_interactive_terminal() else "")


@main.command()
@click.pass_context
def projects(ctx: click.Context) -> None:
    """Switch to another project, or start a new one."""
    from .commands.shell import cmd_projects

    cmd_projects(ctx.obj["workspace"])


@main.command()
@click.argument("file_path", required=False)
@click.pass_context
def editor(ctx: click.Context, file_path: Optional[str]) -> None:
    """Open the workspace or a file in your editor."""
    from .commands.shell import cmd_editor

    cmd_editor(ctx.obj["workspace"], file_path)


@main.command(context_settings={"ignore_unknown_options": True, "allow_interspersed_args": False})
@click.argument("file_path")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
def run(ctx: click.Context, file_path: str, args: tuple) -> None:
    """Run a script (.py, .hoc or .ipynb), with a check for missing packages first.

    Anything after the file name goes to the script. It runs with the project's
    own .venv if there is one.
    """
    workspace: Path = ctx.obj["workspace"]
    file = locate_file(file_path, workspace)
    if not file:
        raise click.ClickException(f"File not found: {file_path}")
    # The script runs in its own folder, so point file arguments at the right place.
    given = [str(Path(a).resolve()) if not a.startswith("-") and Path(a).exists() else a for a in args]
    ctx.exit(run_script_interactive(file, given, workspace=workspace))


@main.command()
@click.argument("kind", type=click.Choice([*OWN, *WRITTEN, *TOOLS], case_sensitive=False))
@click.argument("filename", required=False)
@click.option("--from", "source", default="", help="Start from a copy of this model, such as adex or decision.")
@click.pass_context
def new(ctx: click.Context, kind: str, filename: Optional[str], source: str) -> None:
    """Start a model of your own from a working template.

    \b
    lab new cell my-cell                    a neuron, as equations in a text file
    lab new cell my-cell --from adex        the same, starting from a known one
    lab new network my-net --from gamma     neurons, synapses and inputs, as a text file
    lab new brain my-brain                  a recipe for the brain workshop
    lab new tool irregular                  a tool of your own, in Python
    lab new block louder                    a block for the canvas, in Python
    lab new reader our-amplifier            opens a kind of file that NeuroLab does not know
    lab new brian2 my_model                 a script for a framework, or a notebook
    """
    workspace: Path = ctx.obj["workspace"]
    if kind.lower() in OWN:
        from .core import actions

        try:
            made = actions.new_file(kind.lower(), filename or f"my-{kind.lower()}", source, workspace)
        except (ValueError, KeyError, OSError) as error:
            raise click.ClickException(science.message(error)) from None
        click.echo(f"Created {science.short(made)}")
        click.echo(f"It is a text file: change it in any editor.  Run it with: lab {'brain build' if kind.lower() == 'brain' else 'sim'} {made.relative_to(workspace / 'models').with_suffix('').as_posix()}")
        return
    if kind.lower() in WRITTEN:
        try:
            made = written(kind.lower(), filename or f"my-{kind.lower()}", workspace)
        except (ValueError, OSError) as error:
            raise click.ClickException(str(error)) from None
        click.echo(f"Created {science.short(made)}")
        click.echo({"tool": f"It works as it stands: lab tool {made.stem}", "block": "It is on the canvas now, under Yours: lab studio --at canvas",
                    "reader": "Say in it which files it opens. Then lab open, and every other tool, can use them."}[kind.lower()])
        return
    if source:
        raise click.ClickException("--from works with cell, network and brain.")
    tool = TOOLS[kind.lower()]
    try:
        created = create_file_from_template(tool.id, filename or tool.default_filename, workspace)
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error)) from None
    shown = created.relative_to(workspace) if created.is_relative_to(workspace) else created
    click.echo(f"Created {created}")
    click.echo(f"Run it with: lab run {shown}")


def written(kind: str, name: str, workspace: Path) -> Path:
    """A first tool, block or reader. An existing file is never replaced."""
    stem = Path(name).stem if Path(name).suffix == ".py" else name
    if not re.fullmatch(r"[A-Za-z][\w-]{0,59}", stem):
        raise ValueError(f"'{name}' cannot be its name. Use letters, digits and dashes, such as my-{kind}")
    path = workspace / f"{kind}s" / f"{stem}.py"
    if path.exists():
        raise ValueError(f"{path.name} is there already. Choose another name")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (Path(__file__).resolve().parent / "templates" / f"{kind}.py").read_text(encoding="utf-8")
    path.write_text(text, encoding="utf-8")
    packs.trust(path)
    return path


if __name__ == "__main__":
    main(prog_name="lab")
