"""The classic prompt: single keys for common jobs, and every `lab` command."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import List, Optional

import click
from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import WordCompleter
from rich.console import Console, Group
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from ..core.launcher import (
    get_editor_name,
    launch_jupyter,
    launch_nengo_gui,
    open_in_editor,
    run_script_interactive,
)
from ..core.telemetry import get_daily_concept, get_system_telemetry
from ..core.workspace import (
    TOOLS,
    create_file_from_template,
    discover_projects,
    find_all_workspace_files,
    list_runnable_scripts,
    list_tool_files,
    remember_workspace,
    scaffold_new_project,
)
from ..views import ink
from ..views.art import brain_text, wordmark

console = Console(highlight=False)

TEAL, INDIGO, SOFT = ink.ACCENT, ink.SECOND, ink.MUTED
TOOL_KEYS = {str(k): tool_id for k, tool_id in enumerate(TOOLS, 1)}
SCIENCE = ("sim", "open", "fit", "check", "results", "show", "repeat", "compare", "export", "import", "models", "brain", "connectome", "analyze",
           "phase", "bifurcation", "map", "sensitivity", "accuracy", "tool", "pack", "stim", "sort", "decode", "data", "docs", "example")


def is_interactive_terminal() -> bool:
    """True when both stdin and stdout are attached to a real terminal."""
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def good(text: str) -> None:
    console.print(Text.assemble(("✓ ", f"bold {TEAL}"), text))


def bad(text: str) -> None:
    console.print(Text.assemble(("✗ ", f"bold {ink.BAD}"), text))


def title(text: str, note: str = "") -> None:
    console.print()
    console.print(Text.assemble(("▍", TEAL), (text, "bold"), (f"   {note}" if note else "", SOFT)))
    console.print()


def safe_prompt(prompt_text: str = "") -> str:
    """Safe input prompt handling EOF and interrupts cleanly."""
    try:
        return input(prompt_text).strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def inside(path: Path, workspace: Path) -> str:
    return str(path.relative_to(workspace) if path.is_relative_to(workspace) else path)


def choose(files: List[Path], text: str) -> Optional[Path]:
    """Pick a file by its number, or by part of its name."""
    if text.lower() in ("", "b", "back", "q", "exit"):
        return None
    if text.isdigit():
        if 1 <= int(text) <= len(files):
            return files[int(text) - 1]
        bad(f"There is no number {text} in the list.")
        return None
    hit = next((f for f in files if text.lower() in f.name.lower()), None)
    if not hit:
        bad(f"No file matches '{text}'.")
    return hit


# -- the welcome screen -------------------------------------------------------------


def print_banner(workspace: Path) -> None:
    width = max(40, console.width)
    facts, concept = get_system_telemetry(workspace), get_daily_concept()

    about = Table.grid(padding=(0, 2))
    about.add_column(style=SOFT, no_wrap=True)
    about.add_column(overflow="fold")
    about.add_row("workspace", Text(str(workspace)))
    about.add_row("python", f"{facts['python_version']}{'' if facts['is_venv'] else ' (system)'}")
    about.add_row("compute", Text(f"{facts['cuda_status']}, memory {facts['ram_usage']}"))
    about.add_row("files", f"{facts['model_count']} models, {facts['notebook_count']} notebooks")

    info = Group(
        Text.assemble(wordmark(), ("   a lab for neurons, in your terminal", SOFT)), Text(), about, Text(),
        Text.assemble(("Today: ", SOFT), (concept["title"], "bold")), Text(concept["formula"], style=TEAL),
        Text(concept["desc"], style=SOFT),
    )
    console.print()
    if width >= 94:
        side = Table.grid(padding=(0, 4), expand=True)
        side.add_column(width=39, no_wrap=True)
        side.add_column(ratio=1)
        side.add_row(brain_text(2), Group(Text("\n"), info))
        console.print(side)
    else:
        console.print(info)
    console.print()

    tools = Table.grid(padding=(0, 2))
    for _ in range(3):
        tools.add_column(no_wrap=True)
    tools.add_column(style=SOFT, no_wrap=True, overflow="ellipsis")
    for key, tool_id in TOOL_KEYS.items():
        tool = TOOLS[tool_id]
        count = len(list_tool_files(tool_id, workspace, include_unclassified=False))
        tools.add_row(Text(key, style=f"bold {INDIGO}"), tool.name, Text(f"{count} file{'' if count == 1 else 's'}", style=SOFT),
                      tool.description)
    console.print(tools)
    console.print()
    console.print(Text.assemble(
        ("sim izhikevich chattering", TEAL), ("  a first neuron     ", SOFT), ("models", TEAL), ("  what you can simulate     ", SOFT),
        ("help", TEAL), ("  everything else", SOFT)))


def print_help() -> None:
    rows = [
        ("Science", [
            ("sim MODEL [PRESET]", "simulate a neuron, a network or a brain"), ("open FILE", "look inside a recording"),
            ("fit FILE", "fit a model neuron to a recording"), ("check [RUN or FILE]", "can it be trusted?"),
            ("results, show, repeat, compare", "work with saved runs"), ("export RUN FILE", "to CSV, a figure, or a program such as model.rs"), ("import FILE", "a model from NeuroML or XPPAUT"),
            ("models [NAME]", "models, presets and parameters"), ("brain [build, zoom]", "the living 3D brain, or one built from measurements"), ("connectome", "every neuron of a worm or a fly, and who is joined to whom"),
            ("phase, bifurcation, map, sensitivity", "understand a model"), ("accuracy", "how right is NeuroLab? known answers, calculated again"), ("tool, pack", "tools of your own, and one file to share them"), ("analyze cell, pairs, rhythm...", "look deeper into a recording"),
            ("stim, sort, decode", "neuroengineering"), ("data", "open measurements of real brains"), ("docs", "the documentation, in your browser"),
        ]),
        ("Workspace", [
            ("1 to 6", "open a framework: " + ", ".join(t.name for t in TOOLS.values())),
            ("n, new TOOL [NAME]", "start from a template"), ("r, run [FILE]", "run a script"),
            ("l, list", "all models and notebooks"), ("f, find [TEXT]", "find a file"), ("e, edit [FILE]", f"open {get_editor_name()}"),
            ("p, projects", "switch project, or start one"), ("d, doctor", "what is installed"),
            ("t, theory", "today's idea"), ("c, clear", "clean screen"), ("q, quit", "leave"),
        ]),
    ]
    for name, lines in rows:
        title(name)
        grid = Table.grid(padding=(0, 3))
        grid.add_column(style=TEAL, no_wrap=True)
        grid.add_column(style=SOFT)
        for command, about in lines:
            grid.add_row(Text(command), Text(about))
        console.print(grid)
    console.print("\nAdd --help to any science command to see its options.", style=SOFT)


# -- jobs ------------------------------------------------------------------------------


def start(file: Path, tool_id: str, workspace: Path) -> None:
    """Offer what can be done with a file, and do it."""
    if tool_id == "jupyter":
        if launch_jupyter(file):
            good(f"{file.name} is opening in JupyterLab.")
        return
    options = [("Run it", lambda: run_script_interactive(file, workspace=workspace))]
    if tool_id == "nengo":
        options.insert(0, ("Open it in the Nengo GUI", lambda: launch_nengo_gui(file) and good("The Nengo GUI is at http://localhost:8080")))
    options.append((f"Edit it in {get_editor_name()}", lambda: open_in_editor(file)))
    for k, (name, _) in enumerate(options, 1):
        console.print(f"  [{INDIGO}]{k}[/]  {name}")
    answer = safe_prompt(f"\nWhat next [1-{len(options)}, Enter to go back]: ")
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        options[int(answer) - 1][1]()


def handle_tool_interactive(tool_id: str, workspace: Path) -> None:
    """Start a new file for a framework, or open one that exists."""
    if tool_id not in TOOLS:
        bad(f"Unknown framework: {tool_id}")
        return
    tool = TOOLS[tool_id]
    files = list_tool_files(tool_id, workspace)
    title(tool.name, tool.description)
    console.print(f"  [{INDIGO}]n[/]  New file from the template")
    for k, file in enumerate(files, 1):
        console.print(f"  [{INDIGO}]{k}[/]  {escape(inside(file, workspace))}")
    answer = safe_prompt("\nPick one [Enter to go back]: ")
    if answer.lower() in ("n", "new"):
        name = safe_prompt(f"File name [{tool.default_filename}]: ") or tool.default_filename
        file = new_file(tool_id, name, workspace)
    else:
        file = choose(files, answer)
    if file:
        start(file, tool_id, workspace)


def new_file(tool_id: str, name: str, workspace: Path) -> Optional[Path]:
    try:
        file = create_file_from_template(tool_id, name, workspace)
    except (ValueError, OSError) as error:
        bad(str(error))
        return None
    good(f"Created {inside(file, workspace)}")
    return file


def cmd_find_file(workspace: Path, query: Optional[str] = None) -> None:
    """Find a file in the workspace and open it."""
    query = safe_prompt("Part of a file name [Enter for all]: ") if query is None else query.strip()
    files = find_all_workspace_files(workspace, query)
    title("Files", str(workspace))
    if not files:
        console.print(Text(f"No file matches '{query}'."))
        return
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=INDIGO, justify="right")
    grid.add_column(overflow="fold")
    grid.add_column(style=SOFT, justify="right")
    for k, file in enumerate(files, 1):
        size = file.stat().st_size if file.exists() else 0
        grid.add_row(str(k), Text(inside(file, workspace)), f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B")
    console.print(grid)
    if not is_interactive_terminal():
        return
    file = choose(files, safe_prompt("\nOpen which one [Enter to go back]: "))
    if not file:
        return
    kind = file.suffix.lower()
    if kind == ".ipynb":
        start(file, "jupyter", workspace)
    elif kind in (".py", ".hoc"):
        start(file, "brian2", workspace)
    else:
        open_in_editor(file)


def cmd_projects(current: Path) -> Path:
    """List, switch and create projects. A switch is remembered for next time."""
    projects = discover_projects()
    if current not in projects:
        projects.insert(0, current)
    title("Projects")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=INDIGO, justify="right")
    grid.add_column(no_wrap=True)
    grid.add_column(style=SOFT, overflow="fold")
    grid.add_column(style=TEAL, no_wrap=True)
    for k, folder in enumerate(projects, 1):
        grid.add_row(str(k), Text(folder.name, style="bold" if folder == current else ""), Text(str(folder)),
                     "open now" if folder == current else "")
    console.print(grid)
    if not is_interactive_terminal():
        return current
    answer = safe_prompt("\nA number or a path to switch, n for a new project [Enter to go back]: ")
    if answer.lower() in ("", "b", "back", "q"):
        return current
    if answer.lower() in ("n", "new"):
        name = safe_prompt("Project name, such as thalamus-cortex: ")
        if not name or "/" in name or name in (".", ".."):
            bad("A project needs a plain name.")
            return current
        parent = Path.home() / "Work" if (Path.home() / "Work").is_dir() else Path.home()
        parent = Path(safe_prompt(f"Where [{parent}]: ") or parent).expanduser().resolve()
        chosen = scaffold_new_project(parent / name, name)
        good(f"Created {chosen}")
    elif answer.isdigit() and 1 <= int(answer) <= len(projects):
        chosen = projects[int(answer) - 1]
    else:
        chosen = Path(answer).expanduser().resolve()
        if not chosen.is_dir():
            bad(f"There is no folder at {chosen}")
            return current
    remember_workspace(chosen)
    good(f"Now in {chosen}. NeuroLab starts here from now on, unless you run it inside another project.")
    return chosen


def cmd_editor(workspace: Path, name: Optional[str] = None) -> None:
    from ..core.workspace import locate_file

    target = (locate_file(name, workspace) or workspace / name) if name else workspace
    open_in_editor(target)


def run_menu(workspace: Path) -> None:
    files = list_runnable_scripts(workspace)
    if not files:
        console.print("No scripts yet. Make one with: new brian2 my_model")
        return
    title("Scripts")
    for k, file in enumerate(files, 1):
        console.print(f"  [{INDIGO}]{k}[/]  {escape(inside(file, workspace))}")
    file = choose(files, safe_prompt("\nRun which one [Enter to go back]: "))
    if file:
        run_script_interactive(file, workspace=workspace)


# -- the prompt --------------------------------------------------------------------------


def run_command(line: str, workspace: Path) -> None:
    """Run any `lab` command from the prompt, without leaving it."""
    from ..cli import main

    try:
        main.main(args=["-w", str(workspace), *shlex.split(line)], prog_name="lab", standalone_mode=False)
    except click.ClickException as error:
        error.show()
    except (click.exceptions.Exit, click.Abort):
        pass
    except ValueError as error:  # an unclosed quote
        bad(str(error))


def interactive_repl(workspace: Path) -> None:
    """Main interactive prompt."""
    print_banner(workspace)
    words = ["new", "run", "list", "find", "edit", "projects", "doctor", "theory", "clear", "help", "quit", *SCIENCE, *TOOLS]
    session: PromptSession = PromptSession(completer=WordCompleter(words, ignore_case=True), auto_suggest=AutoSuggestFromHistory())
    while True:
        try:
            line = session.prompt(f"\n{workspace.name} > ").strip()
        except KeyboardInterrupt:
            continue
        except EOFError:
            console.print()
            break
        if not line:
            continue
        # "lab sim lif" works here too: people paste what they see in the help.
        first, _, rest = line.partition(" ")
        if first in ("lab", "neurolab") and rest:
            line = rest.strip()
            first, _, rest = line.partition(" ")
        command, rest = first.lower(), rest.strip()
        try:
            if command in TOOL_KEYS or command in TOOLS:
                handle_tool_interactive(TOOL_KEYS.get(command, command), workspace)
            elif command in ("f", "find", "search"):
                cmd_find_file(workspace, rest or None)
            elif command in ("p", "proj", "projects", "workspace"):
                workspace = cmd_projects(workspace)
            elif command in ("e", "edit", "editor", "nvim", "lazyvim", "vim"):
                cmd_editor(workspace, rest or None)
            elif command in ("d", "doctor", "diag"):
                run_command(f"doctor {rest}", workspace)
            elif command in ("l", "ls", "list"):
                run_command("list", workspace)
            elif command in ("r", "run"):
                run_command(f"run {rest}", workspace) if rest else run_menu(workspace)
            elif command in ("n", "new"):
                if rest:
                    run_command(f"new {rest}", workspace)
                else:
                    choice = safe_prompt(f"Which framework ({', '.join(TOOLS)}): ").lower()
                    if choice in TOOLS or choice in TOOL_KEYS:
                        handle_tool_interactive(TOOL_KEYS.get(choice, choice), workspace)
            elif command in SCIENCE:
                run_command(line, workspace)
            elif command in ("t", "theory", "concept"):
                concept = get_daily_concept()
                title(concept["title"])
                console.print(Text(concept["formula"], style=TEAL))
                console.print(Text(concept["desc"], style=SOFT))
            elif command in ("c", "clear", "cls"):
                os.system("clear")
                print_banner(workspace)
            elif command in ("h", "help", "?"):
                print_help()
            elif command in ("q", "quit", "exit", "bye"):
                break
            else:
                console.print(Text(f"I do not know '{command}'. Type help to see what I can do."))
        except KeyboardInterrupt:
            console.print()
