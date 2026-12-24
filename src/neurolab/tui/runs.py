"""Saved runs: look, compare, repeat, check, open the report."""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional

from rich.console import Group
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from ..engine.runs import Run, compare, list_runs, rerun
from ..views.present import checks_text, comparison_table, heading, picture, same_part, sentences, time_text, verdict_mark
from ..views.term import MUTED, WARM, soft
from .background import aside, tell

EMPTY = ("No runs yet.\n\nPress l for the live neuron and s to keep what you see,\n"
         "or press ctrl+p and type the name of a pattern, such as chattering.\n\n"
         "In a terminal: lab sim izhikevich chattering")


class RunsPane(Horizontal):
    BINDINGS = [
        Binding("enter", "report", "Report", priority=True),
        Binding("m", "mark", "Compare"),
        Binding("a", "again", "Repeat"),
        Binding("t", "trust", "Trust it?"),
        Binding("x", "export", "Brian 2"),
    ]

    def __init__(self, workspace: Path, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.results = workspace / "results"
        self.runs: List[Run] = []
        self.marked: Optional[Run] = None

    def compose(self) -> ComposeResult:
        yield OptionList(id="runs-list")
        with VerticalScroll(id="runs-right", can_focus=False):
            yield Static(id="runs-view")

    def on_mount(self) -> None:
        self.fill()

    @property
    def current(self) -> Optional[Run]:
        at = self.query_one(OptionList).highlighted
        return self.runs[at] if at is not None and at < len(self.runs) else None

    def fill(self, choose: Optional[Path] = None) -> None:
        """Read the list again and keep, or choose, a run."""
        chosen = choose or (self.current.folder if self.current else None)
        self.runs = list_runs(self.results)
        listing = self.query_one(OptionList)
        listing.clear_options()
        listing.add_options([self.line(k, run) for k, run in enumerate(self.runs, 1)])
        if not self.runs:
            self.query_one("#runs-view", Static).update(soft(EMPTY))
            return
        folders = [run.folder for run in self.runs]
        listing.highlighted = folders.index(chosen) if chosen in folders else 0
        self.look()

    def line(self, number: int, run: Run) -> Option:
        when = str(run.info.get("when", ""))[5:16].replace("T", " ")
        mark = ("A ", f"bold {WARM}") if self.marked and self.marked.folder == run.folder else (f"{number:<2}", MUTED)
        return Option(Text.assemble(mark, " ", run.title, "\n   ", (when + "  ", MUTED), verdict_mark(run.info.get("checks") or []),
                                    no_wrap=True, overflow="ellipsis"))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        self.look()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()

    def on_resize(self) -> None:
        self.look()

    def look(self) -> None:
        run = self.current
        if run and self.size.width:
            width = max(30, self.query_one("#runs-right").size.width - 3)
            self.load(run, self.marked, width)

    @aside("look")
    def load(self, run: Run, other: Optional[Run], width: int) -> None:
        try:
            shown = self.compared(other, run, width) if other and other.folder != run.folder else self.described(run, width)
        except Exception as error:  # noqa: BLE001 - one damaged folder must not close the dashboard
            shown = soft(f"This run cannot be read: {error}", WARM)
        tell(self.app, lambda: self.query_one("#runs-view", Static).update(shown))

    def described(self, run: Run, width: int) -> Group:
        rec = run.load()
        parts: List[Any] = [heading(run.title, time_text(rec.duration)), Text(), *picture(rec, width, 8), Text(),
                            sentences(run.info.get("summary") or [])]
        if run.info.get("checks"):
            parts += [Text(), checks_text(run.info["checks"])]
        return Group(*parts, Text(), soft(str(run.info.get("command") or "")))

    def compared(self, a: Run, b: Run, width: int) -> Group:
        from ..science import the_model

        first, second = a.load(), b.load()
        first.name, second.name = a.title, b.title
        parts: List[Any] = []
        part = same_part(first, second, width)
        for letter, rec in (("A", first), ("B", second)):
            parts += [heading(f"{letter}  {rec.name}"), *picture(rec, width, 4, part), Text()]
        return Group(*parts, comparison_table(compare(the_model(first), the_model(second)), "A", "B"))

    # -- what you can do ---------------------------------------------------------

    def action_report(self) -> None:
        if self.current:
            self.app.show_file(self.current.report)

    def action_mark(self) -> None:
        run = self.current
        if not run:
            return
        same = self.marked is not None and self.marked.folder == run.folder
        self.marked = None if same else run
        if not same:
            self.app.notify("Now move to another run to see them side by side. Press m on this one again to stop.", title="This is A")
        self.fill()

    def action_again(self) -> None:
        if self.current:
            self.repeat(self.current)

    @aside("work", replace=False)
    def repeat(self, run: Run) -> None:
        from ..engine.trust import identical

        tell(self.app, self.app.say, f"Repeating {run.title}")
        try:
            old = run.load()
            same = identical(rerun(old), old)
        except ValueError as error:
            tell(self.app, self.app.say, str(error), True)
            return
        text = "Exactly the same result, to the last digit." if same else "The result is different now. See: lab repeat " + run.folder.name
        tell(self.app, self.app.say, text, not same)

    def action_trust(self) -> None:
        if self.current:
            self.check(self.current)

    @aside("work", replace=False)
    def check(self, run: Run) -> None:
        import json

        from ..actions import checks_for
        from ..engine.recording import plain
        from ..views.report import write_report

        tell(self.app, self.app.say, f"Checking {run.title}")
        rec = run.load()
        run.info["checks"] = [{"name": c.name, "result": c.mark, "detail": c.detail} for c in checks_for(rec)]
        # The answer belongs to the run, so keep it there and in its report.
        (run.folder / "run.json").write_text(json.dumps(plain(run.info), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_report(run.report, rec, run.info)
        tell(self.app, self.fill)

    def action_export(self) -> None:
        from ..engine.export import brian2_script

        run = self.current
        if not run:
            return
        target = self.results.parent / "models" / f"{run.folder.name[18:] or 'run'}_brian2.py".replace("-", "_")
        try:
            text = brian2_script(run.load())
        except (ValueError, KeyError) as error:
            self.app.say(str(error.args[0]), True)
            return
        if target.exists():
            self.app.say(f"models/{target.name} exists already.", True)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.app.say(f"The same neuron, written for Brian 2: models/{target.name}. Press f to run it.")
