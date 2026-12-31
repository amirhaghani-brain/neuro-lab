"""Scripts, notebooks and recordings: preview, run, edit, fit."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Group
from rich.syntax import Syntax
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Select, Static
from textual.widgets.option_list import Option

from ..core.launcher import launch_nengo_gui, open_in_editor, run_script_interactive
from ..core.workspace import TOOLS, create_file_from_template, list_workspace_registry
from ..engine.files import example
from ..engine.files.importer import list_recordings
from ..views.present import checks_text, heading, picture, sentences, time_text
from ..views.ink import ACCENT, MUTED, SECOND, WARM
from ..views.term import soft
from .background import aside, keep_going, tell

PREVIEW_LIMIT = 60_000_000  # bytes: larger recordings open on request, not while you scroll past
PLACES = {"unclassified": "Other models", "root": "In the main folder", "recordings": "Recordings",
          "example": "Recordings"}


class NewFile(ModalScreen[Optional[Path]]):
    """Choose a framework and a name."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Close")]

    def __init__(self, workspace: Path, tool: str) -> None:
        super().__init__()
        self.workspace, self.tool = workspace, tool

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(Text("New file from a working example", style="bold"))
            yield Select([(tool.name, tool.id) for tool in TOOLS.values()], value=self.tool, allow_blank=False, id="tool")
            yield Input(value=TOOLS[self.tool].default_filename, id="name")
            yield Static(id="where")
            with Horizontal(classes="buttons"):
                yield Button("Create", variant="primary", id="create")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        tool = TOOLS[str(event.value)]
        self.query_one(Input).value = tool.default_filename
        self.query_one("#where", Static).update(soft(f"{tool.description}. Goes in {tool.target_dir}/."))

    def on_input_submitted(self) -> None:
        self.create()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.create() if event.button.id == "create" else self.dismiss(None)

    def create(self) -> None:
        try:
            made = create_file_from_template(str(self.query_one(Select).value), self.query_one(Input).value, self.workspace)
        except (ValueError, OSError) as error:
            self.query_one("#where", Static).update(soft(str(error), WARM))
            return
        self.dismiss(made)


class FilesPane(Horizontal):
    BINDINGS = [
        Binding("enter", "go", "Open", priority=True),
        Binding("e", "edit", "Edit"),
        Binding("n", "new", "New"),
        Binding("t", "fit", "Fit a neuron"),
        Binding("g", "gui", "Nengo GUI"),
    ]

    def __init__(self, workspace: Path, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.workspace = workspace
        self.rows: List[Optional[Tuple[str, Path]]] = []

    def compose(self) -> ComposeResult:
        yield OptionList(id="files-list")
        with VerticalScroll(id="files-right", can_focus=False):
            yield Static(id="files-view")

    def on_mount(self) -> None:
        self.fill()

    @property
    def current(self) -> Optional[Tuple[str, Path]]:
        at = self.query_one(OptionList).highlighted
        return self.rows[at] if at is not None and at < len(self.rows) else None

    def fill(self, choose: Optional[Path] = None) -> None:
        chosen = choose or (self.current[1] if self.current else None)
        groups: Dict[str, List[Path]] = {**{"recordings": list_recordings(self.workspace)}, **list_workspace_registry(self.workspace)}
        self.rows, options = [], []
        if not groups["recordings"]:
            groups["example"] = [self.workspace / "data" / example.NAME]
        for group in ("recordings", "example", *TOOLS, "unclassified", "root"):
            files = groups.get(group) or []
            if not files and group not in TOOLS:
                continue
            title = TOOLS[group].name if group in TOOLS else PLACES[group]
            key = f"{list(TOOLS).index(group) + 1} " if group in TOOLS else ""
            self.rows.append(None)
            options.append(Option(Text.assemble((key, f"bold {SECOND}"), (title, MUTED), ("" if files else "  none yet", MUTED)),
                                  disabled=True, id=f"group-{group}"))
            for file in files:
                self.rows.append((group, file))
                options.append(Option(Text(f"  {file.name}", no_wrap=True, overflow="ellipsis")))
        listing = self.query_one(OptionList)
        listing.clear_options()
        listing.add_options(options)
        paths = [row[1] if row else None for row in self.rows]
        first = next((k for k, row in enumerate(self.rows) if row), None)
        listing.highlighted = paths.index(chosen) if chosen and chosen in paths else first
        self.look()

    def go_to(self, tool: str) -> None:
        """Jump to a framework's first file, or offer to make one."""
        at = next((k for k, row in enumerate(self.rows) if row and row[0] == tool), None)
        if at is None:
            self.action_new(tool)
            return
        listing = self.query_one(OptionList)
        listing.highlighted = at
        listing.focus()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        self.look()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()

    def on_resize(self, event: events.Resize) -> None:
        self.look()

    def look(self) -> None:
        self.app.refresh_bindings()
        if not self.current or not self.size.width:
            return
        width = max(30, self.query_one("#files-right").size.width - 3)
        self.load(*self.current, width)

    @aside("look")
    def load(self, group: str, file: Path, width: int) -> None:
        try:
            shown: Any = (self.offer(file) if group == "example" else
                          self.heard(file, width) if group == "recordings" else self.read(file))
        except Exception as error:  # noqa: BLE001 - a strange file must not close the dashboard
            shown = Group(heading(file.name), Text(), soft(str(error), WARM))
        tell(self.app, lambda: self.query_one("#files-view", Static).update(shown))

    def offer(self, file: Path) -> Any:
        return Group(heading(file.name, "not made yet"), Text(), Text("Press enter to make a recording to try things with."), Text(),
                     soft(example.ABOUT), Text(), soft(f"Your own recordings appear here once they are in {self.workspace.name}/data/."))

    def read(self, file: Path) -> Any:
        place = str(file.parent.relative_to(self.workspace)) if file.is_relative_to(self.workspace) else str(file.parent)
        top = heading(file.name, "" if place == "." else place + "/")
        if file.suffix == ".ipynb":
            import json

            cells = json.loads(file.read_text(encoding="utf-8")).get("cells", [])
            first = next(("".join(c.get("source", [])) for c in cells if c.get("cell_type") == "markdown"), "")
            return Group(top, Text(), Text(first[:1500]), Text(), soft(f"{len(cells)} cells. Enter opens it in JupyterLab."))
        with file.open(encoding="utf-8", errors="replace") as source:
            text = source.read(6000)
        dark = self.app.current_theme.dark
        return Group(top, Text(), Syntax(text, "python" if file.suffix == ".py" else "c", word_wrap=True, background_color="default",
                                         theme="nord" if dark else "friendly"))

    def heard(self, file: Path, width: int) -> Any:
        from ..engine.files.importer import open_recording
        from ..engine.analysis.measure import describe, measure
        from ..engine.analysis.trust import check_data

        size = file.stat().st_size
        if size > PREVIEW_LIMIT:
            return Group(heading(file.name), Text(), soft(f"{size / 1e6:,.0f} MB. Press enter to read it and open the report."))
        rec = open_recording(file)
        notes = rec.meta.get("notes") or []
        return Group(heading(file.name, time_text(rec.duration)), Text(), *picture(rec, width, 8), Text(),
                     sentences(describe(rec, measure(rec))), Text(), checks_text(check_data(rec)), Text(),
                     soft(" ".join(notes)))

    # -- what you can do ---------------------------------------------------------

    def check_action(self, action: str, parameters: Tuple[object, ...]) -> Optional[bool]:
        row = self.current if self.is_mounted else None
        if action == "fit":
            return bool(row and row[0] == "recordings")
        if action == "gui":
            return bool(row and row[0] == "nengo")
        if action == "edit":
            return bool(row and row[0] not in ("recordings", "example"))
        return True

    def action_go(self) -> None:
        if not self.current:
            return
        group, file = self.current
        if group == "example":
            self.fill(example.write_example(file))
            self.app.say(f"Made {file.name}. Press t to fit a neuron to it.")
        elif group == "recordings":
            self.keep(file)
        else:
            self.app.outside(lambda: run_script_interactive(file, workspace=self.workspace, pause=True))
            self.fill()

    def action_edit(self) -> None:
        if self.current:
            file = self.current[1]
            self.app.outside(lambda: open_in_editor(file))
            self.look()

    def action_gui(self) -> None:
        if self.current:
            file = self.current[1]
            self.app.outside(lambda: launch_nengo_gui(file))

    def action_new(self, tool: str = "") -> None:
        here = tool or (self.current[0] if self.current and self.current[0] in TOOLS else "brian2")

        def made(file: Optional[Path]) -> None:
            if file:
                self.fill(file)
                self.query_one(OptionList).focus()
                self.app.say(f"Made {file.name}. Press enter to run it, or e to edit it.")

        self.app.push_screen(NewFile(self.workspace, here), made)

    def action_fit(self) -> None:
        if self.current and self.current[0] == "recordings":
            self.fitted(self.current[1])

    @aside("work", replace=False)
    def keep(self, file: Path) -> None:
        """Save the recording as a run and open its report."""
        from ..engine.files.importer import open_recording
        from ..engine.history import Source, rows_of
        from ..engine.runs import save_run
        from ..engine.analysis.trust import check_data

        try:
            source = Source.of_file(file, self.workspace)
            rec = open_recording(file)
            rec.meta["command"] = f"lab open {shlex.quote(source.path)}"
            run = save_run(rec, self.workspace / "results", checks=check_data(rec), extra={"notes": rec.meta.get("notes") or [], "inputs": rows_of([source])})
        except (ValueError, ImportError, OSError) as error:
            tell(self.app, self.app.say, str(error), True)
            return
        tell(self.app, self.app.saved, run, True)

    @aside("work", replace=False)
    def fitted(self, file: Path) -> None:
        from ..core.actions import fit_as_run
        from ..engine.analysis.fit import fit
        from ..engine.files.importer import open_recording
        from ..engine.history import Source, rows_of
        from ..engine.runs import save_run

        view, bar = self.query_one("#files-view", Static), 30
        shown = [0]

        def tick(done: float, *_: Any) -> None:
            keep_going()
            if int(done * bar) > shown[0]:
                shown[0] = int(done * bar)
                tell(self.app, view.update, Group(
                    heading(f"Fitting a neuron to {file.name}", "adaptive exponential"), Text(),
                    Text.assemble(("━" * shown[0], ACCENT), ("─" * (bar - shown[0]), MUTED), (f"  {done:.0%}", MUTED)), Text(),
                    soft("The last 30% is kept back and used as an exam, so the score is honest.")))

        try:
            source = Source.of_file(file, self.workspace)
            both, extra = fit_as_run(fit(open_recording(file), progress=tick), file.name)
            both.meta["command"] = f"lab fit {shlex.quote(source.path)}"
            run = save_run(both, self.workspace / "results", extra={**extra, "inputs": rows_of([source])})
        except (ValueError, ImportError, OSError) as error:
            tell(self.app, self.app.say, str(error), True)
            tell(self.app, self.look)
            return
        tell(self.app, self.app.saved, run)
