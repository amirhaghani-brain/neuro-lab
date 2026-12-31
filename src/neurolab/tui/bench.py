"""Every tool on one page: what it answers, a command that works, and the answer below it."""

from __future__ import annotations

import os
import queue
import re
import shlex
import subprocess
import threading
from pathlib import Path
from time import monotonic
from typing import Any, Dict, List, Optional

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from ..engine.files.opendata import DATASETS, size_text
from ..core.package import WINDOWS, ourselves
from ..core.toolbox import BY_ID, LEVELS, Tool, groups
from ..views.ink import ACCENT, HOT, MUTED, WARM
from .background import aside, keep_going, tell

# These open a screen of their own, or wait for a person, so they do not fit in here.
ELSEWHERE = {"tui": "You are in it.", "shell": "Type it in a terminal.", "mcp": "An assistant starts this one.", "studio": "Type it in a terminal.", "editor": "Press e on the Files page.",
             "projects": "Type it in a terminal.", "run": "Press Enter on a file on the Files page.", "docs": "Press Escape, then d."}
MOST_LINES = 1500


def split_command(text: str) -> List[str]:
    """The words after ``lab``. Only NeuroLab's own commands run here, never a shell."""
    try:
        words = shlex.split(text)
    except ValueError:
        raise ValueError("A quotation mark is missing") from None
    if words and words[0] in ("lab", "neurolab"):
        words = words[1:]
    if not words:
        raise ValueError("Type a command, such as: lab sim adex bursting")
    if words[0] in ELSEWHERE:
        raise ValueError(f"'lab {words[0]}' does not run here. {ELSEWHERE[words[0]]}")
    if any("YOUR-FILE" in w for w in words):
        raise ValueError("Put the name of your file in the place of YOUR-FILE")
    return words


def _stop(process: subprocess.Popen) -> None:
    if WINDOWS:                              # there the process may be a small one that started the real one
        from ..studio.jobs import _end

        _end(process)
    else:
        process.terminate()


class BenchPane(Horizontal):
    BINDINGS = [
        Binding("enter", "start", "Run", priority=True),
        Binding("e", "edit", "Change it"),
        Binding("n", "example", "Next example"),
        Binding("g", "fetch", "Get the data"),
        Binding("d", "read", "Read about it"),
        Binding("escape", "stop", "Stop"),
    ]

    class Finished(Message):
        """A command ended, so there may be a new run."""

    def __init__(self, workspace: Path, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.workspace = workspace
        self.typed: Dict[str, str] = {}
        self.answers: Dict[str, Any] = {}
        self.process: Optional[subprocess.Popen] = None
        self.halted = False
        self.busy = ""

    def compose(self) -> ComposeResult:
        options: List[Any] = []
        for name, tools in groups():
            options.append(Option(Text(name, style=MUTED), disabled=True))
            options += [Option(Text.assemble("  ", t.name), id=t.id) for t in tools]
        yield OptionList(*options, id="bench-list")
        with Vertical(id="bench-right"):
            yield Static(id="bench-about")
            yield Input(id="bench-command", select_on_focus=False)
            yield Static(id="bench-state")
            with VerticalScroll(id="bench-scroll"):
                yield Static(id="bench-view")

    def on_mount(self) -> None:
        self.query_one(OptionList).highlighted = 1

    @property
    def tool(self) -> Tool:
        listing = self.query_one(OptionList)
        at = listing.highlighted
        option = listing.get_option_at_index(at) if at is not None else None
        return BY_ID[str(option.id)] if option is not None and option.id else BY_ID["neuron"]

    # -- what is shown ---------------------------------------------------------------------------

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        self.look()

    def look(self) -> None:
        tool = self.tool
        self.query_one("#bench-about", Static).update(Text.assemble(
            ("▍", ACCENT), (tool.question, "bold"), "\n\n", tool.about, "\n", (LEVELS[tool.level].capitalize() + ".", MUTED), *self.missing(tool)))
        self.query_one(Input).value = self.typed.get(tool.id, tool.commands[0])
        self.query_one("#bench-view", Static).update(self.answers.get(tool.id) or self.examples(tool))
        self.query_one("#bench-scroll").scroll_home(animate=False)
        self.state()

    def missing(self, tool: Tool) -> List[Any]:
        absent = [n for n in tool.needs.split() if not DATASETS[n].here]
        if not absent:
            return []
        size = size_text(sum(DATASETS[n].size for n in absent))
        return ["\n", (f"This example needs open data you do not have yet: {', '.join(absent)} ({size}). Press g to get it.", WARM)]

    def examples(self, tool: Tool) -> Text:
        out = Text.assemble(("Enter runs the command. e changes it" + (", n takes the next example." if len(tool.commands) > 1 else "."), MUTED))
        for command in tool.commands:
            out.append(f"\n\n{command}", style=ACCENT)
        return out

    def state(self, text: str = "", style: str = MUTED) -> None:
        self.query_one("#bench-state", Static).update(Text(text or self.busy, style=style, no_wrap=True, overflow="ellipsis"))

    # -- what you can do ----------------------------------------------------------------------------

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.action_start()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()
        self.typed[self.tool.id] = event.value

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_start()

    def action_edit(self) -> None:
        entry = self.query_one(Input)
        entry.focus()
        entry.cursor_position = len(entry.value)

    def action_example(self) -> None:
        tool, entry = self.tool, self.query_one(Input)
        at = tool.commands.index(entry.value) if entry.value in tool.commands else -1
        entry.value = tool.commands[(at + 1) % len(tool.commands)]

    def action_fetch(self) -> None:
        absent = [n for n in self.tool.needs.split() if not DATASETS[n].here]
        if absent:
            self.begin(self.tool.id, "lab data get " + " ".join(absent))
        else:
            self.state("Nothing is missing.")

    def action_read(self) -> None:
        self.app.action_docs(f"tools-{self.tool.id}")

    def action_start(self) -> None:
        self.begin(self.tool.id, self.query_one(Input).value)

    def action_stop(self) -> None:
        if self.process is not None:
            self.halted = True
            _stop(self.process)
        else:
            self.query_one(OptionList).focus()

    def begin(self, tool: str, text: str) -> None:
        if self.process is not None:
            self.state("One thing is still running. Escape stops it.", HOT)
            return
        try:
            words = split_command(text)
        except ValueError as error:
            self.state(str(error), HOT)
            return
        width = max(40, self.query_one("#bench-scroll").size.width - 3)
        self.query_one(OptionList).focus()
        self.work(tool, words, width)

    @aside("bench", replace=False)
    def work(self, tool: str, words: List[str], width: int) -> None:
        """Run the command as a process of its own, so it can be stopped at any moment."""
        env = {**os.environ, "COLUMNS": str(width), "LINES": "40", "FORCE_COLOR": "1", "COLORTERM": "truecolor", "TERM": "xterm-256color", "NEUROLAB_PROGRESS": "1", "PYTHONIOENCODING": "utf-8"}
        env.pop("NO_COLOR", None)
        began = monotonic()
        shown = "lab " + shlex.join(words)
        self.halted = False
        self.process = subprocess.Popen(ourselves("-w", str(self.workspace), *words), cwd=self.workspace, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        lines: "queue.Queue[tuple]" = queue.Queue()
        readers = [threading.Thread(target=lambda s, k: [lines.put((k, line)) for line in s], args=(stream, kind), daemon=True)
                   for stream, kind in ((self.process.stdout, "out"), (self.process.stderr, "err"))]
        for reader in readers:
            reader.start()
        out, wrong, step = [], [], "Working"
        try:
            while any(r.is_alive() for r in readers) or not lines.empty():
                keep_going()
                try:
                    kind, line = lines.get(timeout=0.25)
                    found = re.match(r"^\x1e([\d.]+) (.*)", line)
                    if found:
                        step = f"{found[2].strip()}, {float(found[1]):.0%}" if float(found[1]) > 0 else found[2].strip()
                    elif kind == "out":
                        out.append(line)
                    elif line.strip():
                        wrong.append(line)
                    if not lines.empty():
                        continue
                except queue.Empty:
                    pass
                self.busy = f"{step}   {monotonic() - began:.0f} s   Escape stops it"
                tell(self.app, self.state)
            code = -1 if self.halted else self.process.wait()          # Windows has no exit code of its own for this
        finally:
            if self.process.poll() is None:
                _stop(self.process)
            self.process, self.busy = None, ""
        text = Text.from_ansi("".join(out[-MOST_LINES:]).strip("\n"))
        if wrong:
            text = Text("\n\n").join([q for q in (text, Text.from_ansi("".join(wrong[-30:]).strip(), style=HOT if code else MUTED)) if q.plain])
        tell(self.app, self.done, tool, text, code, shown, monotonic() - began)

    def done(self, tool: str, text: Text, code: int, shown: str, seconds: float) -> None:
        self.answers[tool] = text
        self.post_message(self.Finished())
        if self.tool.id == tool:
            self.look()
        if code < 0:
            self.state(f"Stopped after {seconds:.0f} s", WARM)
        elif code:
            self.state(f"{shown} did not work", HOT)
        else:
            self.state(f"Done in {seconds:.1f} s. It is on the Runs page if it was saved: r, then Enter for the report")
