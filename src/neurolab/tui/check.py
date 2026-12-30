"""Is the engine right, and are the tools here?"""

from __future__ import annotations


from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import Static

from ..core.doctor import run_diagnostics
from ..views.present import MARKS, checks_text, heading
from ..views.ink import ACCENT, MUTED
from ..views.term import soft
from .background import aside, keep_going, tell


class CheckPane(VerticalScroll, can_focus=True):
    BINDINGS = [
        Binding("e", "engine", "Test the engine"),
        Binding("d", "deep", "Start every tool"),
    ]

    def compose(self) -> ComposeResult:
        yield Static(id="check-engine")
        yield Static(id="check-tools")

    def on_mount(self) -> None:
        self.query_one("#check-engine", Static).update(Group(
            heading("The engine against known theory"), Text(),
            Text.assemble("Press ", ("e", f"bold {ACCENT}"), " to compare the engine with exact formulas and published results. ",
                          ("It takes about 20 seconds.", MUTED)), Text()))
        self.tools(False)

    def action_engine(self) -> None:
        self.engine()

    def action_deep(self) -> None:
        self.tools(True)

    @aside("engine")
    def engine(self) -> None:
        from ..engine.analysis.trust import ENGINE_CHECKS, verify

        view, done = self.query_one("#check-engine", Static), []  # type: Any, List[Any]
        title = heading("The engine against known theory")
        tell(self.app, view.update, Group(title, Text(), soft("Working"), Text()))
        for one in verify():
            keep_going()
            done.append(one)
            left = len(ENGINE_CHECKS) - len(done)
            bad = sum(c.mark == "fail" for c in done)
            last = f"{left} to go" if left else f"{bad} failed. Please report this." if bad else "All of them agree."
            tell(self.app, view.update, Group(title, Text(), checks_text(done), Text(), soft(last, MUTED if left else "bold"),
                                                         Text()))

    @aside("tools")
    def tools(self, deep: bool) -> None:
        view = self.query_one("#check-tools", Static)
        title = heading("Tools on this computer", "started once each" if deep else "")
        if deep:
            tell(self.app, view.update, Group(title, Text(), soft("Starting each tool")))
        rows = Table.grid(padding=(0, 2))
        rows.add_column(no_wrap=True)
        rows.add_column(no_wrap=True)
        rows.add_column(overflow="fold", style=MUTED)
        for c in run_diagnostics(deep):
            sign, color = MARKS[{"OK": "pass", "WARN": "warn"}.get(c.status, "fail")]
            version = str(c.version or "")
            rows.add_row(Text.assemble((sign, f"bold {color}"), " ", c.name), Text(version if len(version) < 14 else ""), Text(c.details))
        tell(self.app, view.update, Group(title, Text(), rows))
