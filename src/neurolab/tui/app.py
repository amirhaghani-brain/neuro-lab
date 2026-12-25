"""The dashboard."""

from __future__ import annotations

import webbrowser
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Iterable, Optional

from rich.table import Table
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult, SuspendNotSupported, SystemCommand
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import Footer, OptionList, Static, TabbedContent, TabPane

from ..core.actions import Request, catalogue, checks_for, run_request
from ..core.workspace import TOOLS, resolve_workspace_root
from ..engine.runs import Run, save_run
from ..views.term import ACCENT, soft
from .background import aside, keep_going, tell
from .bench import BenchPane
from .check import CheckPane
from .files import FilesPane
from .home import HomePane
from .live import LivePane
from .runs import RunsPane

DARK = Theme(name="neurolab", primary="#0ea5a0", secondary="#7c7ff2", accent="#0ea5a0", foreground="#dbe4f0", background="#070c18",
             surface="#0b1220", panel="#131d30", success="#0ea5a0", warning="#c98a12", error="#e8637a", dark=True,
             variables={"footer-key-foreground": "#0ea5a0", "border": "#24324a", "block-cursor-background": "#16424d",
                        "block-cursor-foreground": "#f2f7fb", "block-cursor-text-style": "none",
                        "block-cursor-blurred-background": "#14243a", "block-cursor-blurred-foreground": "#dbe4f0",
                        "scrollbar": "#24324a", "scrollbar-background": "#0b1220", "scrollbar-background-hover": "#0b1220",
                        "scrollbar-background-active": "#0b1220", "scrollbar-hover": "#0ea5a0", "scrollbar-active": "#0ea5a0"})
LIGHT = Theme(name="neurolab-light", primary="#0d9488", secondary="#4f46e5", accent="#0d9488", foreground="#16202e",
              background="#f7f9fc", surface="#ffffff", panel="#e9eef5", success="#0d9488", warning="#b7791f", error="#db4c6a", dark=False,
              variables={"border": "#c9d4e2", "footer-key-foreground": "#0d9488", "block-cursor-background": "#cfeae7",
                         "block-cursor-foreground": "#16202e", "block-cursor-text-style": "none",
                         "block-cursor-blurred-background": "#e3ecf3", "block-cursor-blurred-foreground": "#16202e"})

TABS = (("home", "h", "Home"), ("live", "l", "Live neuron"), ("bench", "w", "Workbench"), ("runs", "r", "Runs"), ("files", "f", "Files"), ("check", "c", "Check"))

KEYS = (
    ("Anywhere", (("h l w r f c", "go to a page"), ("d", "the documentation, in your browser"), ("b", "the 3D brain, in your browser"), ("1 to 6", "a framework's files"),
                  ("ctrl+p", "type what you want, such as chattering"), ("q", "leave"))),
    ("Live neuron", (("space", "touch it"), ("up down", "choose a knob"), ("left right", "turn it, with shift for bigger steps"),
                     ("m  p  n", "next model, next preset, noise on or off"), ("s", "keep it as a run"), ("x", "start again"))),
    ("Workbench", (("enter", "run the command"), ("e", "change it"), ("n", "the next example"), ("g", "get the open data it needs"), ("escape", "stop it"))),
    ("Runs", (("enter", "open the interactive report"), ("m", "compare with another run"), ("a", "repeat: is it still the same?"),
              ("t", "can I trust it?"), ("x", "write it as a Brian 2 script"))),
    ("Files", (("enter", "run a script, or open a recording"), ("e", "edit"), ("n", "new file from a working example"),
               ("t", "fit a neuron to a recording"))),
)


class Help(ModalScreen[None]):
    BINDINGS = [Binding("escape,q,question_mark,enter", "dismiss(None)", "Close")]

    def compose(self) -> ComposeResult:
        rows = Table.grid(padding=(0, 2))
        for place, keys in KEYS:
            rows.add_row(Text(place, style="bold"), "")
            for key, what in keys:
                rows.add_row(Text("  " + key, style=ACCENT), Text(what))
        with VerticalScroll(classes="dialog"):
            yield Static(rows)
            yield Static(soft("\nEverything here is also a command: lab --help"))


class NeuroLabApp(App[None]):
    """Neurons, runs, files and checks in one place."""

    CSS_PATH = "styles.tcss"
    TITLE = "NeuroLab"
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (100, "-wide")]
    VERTICAL_BREAKPOINTS = [(0, "-short"), (30, "-tall")]
    BINDINGS = [
        *[Binding(key, f"page('{page}')", title, show=False) for page, key, title in TABS],
        *[Binding(str(k), f"tool('{tool}')", TOOLS[tool].name, show=False) for k, tool in enumerate(TOOLS, 1)],
        Binding("b", "brain", "3D brain", show=False),
        Binding("d", "docs", "Documentation", show=False),
        Binding("question_mark", "keys", "Keys", key_display="?"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, workspace_path: Optional[Path] = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.touched_at = monotonic()
        self.workspace = Path(workspace_path or resolve_workspace_root()).resolve()

    @property
    def calm(self) -> bool:
        """TEXTUAL_ANIMATIONS=none also stops the brain from turning."""
        return self.animation_level == "none"

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.InputEvent):
            self.touched_at = monotonic()
        await super().on_event(event)

    def left_alone(self, minutes: float) -> bool:
        """True when nobody has touched the dashboard for a while, so moving pictures can rest."""
        return monotonic() - self.touched_at > 60 * minutes

    def compose(self) -> ComposeResult:
        with TabbedContent(initial="home"):
            for page, key, title in TABS:
                at = title.lower().index(key)
                with TabPane(f"{title[:at]}[u]{title[at]}[/u]{title[at + 1:]}", id=page):
                    yield CheckPane() if page == "check" else {"home": HomePane, "live": LivePane, "bench": BenchPane, "runs": RunsPane, "files": FilesPane}[page](self.workspace)
        yield Footer(show_command_palette=False)

    def on_mount(self) -> None:
        self.register_theme(DARK)
        self.register_theme(LIGHT)
        self.theme = "neurolab"
        self.query_one("#jobs").focus()

    # -- moving around -------------------------------------------------------------

    def action_page(self, page: str) -> None:
        self.query_one(TabbedContent).active = page

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        page = event.pane.id
        # Another terminal may have added files or runs since this page was last seen.
        if page in ("runs", "files"):
            event.pane.query_one({"runs": RunsPane, "files": FilesPane}[page]).fill()
        elif page == "home":
            self.query_one(HomePane).fill()
        target = {"live": LivePane, "check": CheckPane}.get(str(page), OptionList)
        event.pane.query(target).first().focus()

    def action_tool(self, tool: str) -> None:
        self.action_page("files")
        self.call_after_refresh(self.query_one(FilesPane).go_to, tool)

    def on_home_pane_chosen(self, event: HomePane.Chosen) -> None:
        {"brain": self.action_brain, "docs": self.action_docs}.get(event.job, lambda: self.action_page(event.job))()

    def action_keys(self) -> None:
        self.push_screen(Help())

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield SystemCommand("Explore the 3D brain", "Opens in your browser", self.action_brain)
        yield SystemCommand("Read the documentation", "Opens in your browser", self.action_docs)
        for kind in catalogue():
            for preset in kind.presets:
                yield SystemCommand(f"Simulate: {preset.name} ({kind.id})", preset.blurb,
                                    lambda k=kind.id, p=preset.name: self.simulate(Request(k, p)))
        yield SystemCommand("Light or dark", "Switch the colours", self.action_light)
        yield SystemCommand("Keys", "What every key does", self.action_keys)
        yield SystemCommand("Quit", "Leave the dashboard", self.action_quit)

    def action_light(self) -> None:
        self.theme = "neurolab-light" if self.theme == "neurolab" else "neurolab"

    # -- shared by the pages -------------------------------------------------------

    def say(self, text: str, bad: bool = False) -> None:
        self.notify(text, severity="warning" if bad else "information", markup=False)

    def outside(self, job: Callable[[], Any]) -> None:
        """Give the terminal to another program, and take it back afterwards."""
        try:
            with self.suspend():
                job()
        except SuspendNotSupported:
            self.say("This terminal cannot hand over to another program. Use the lab command instead.", True)

    def show_file(self, page: Path) -> None:
        try:
            opened = webbrowser.open(page.resolve().as_uri())
        except webbrowser.Error:
            opened = False
        self.say(f"Opening {'the documentation' if page.name == 'docs.html' else page.parent.name} in your browser" if opened else f"No browser could be opened. The page is {page}", not opened)

    def saved(self, run: Run, report: bool = False) -> None:
        """A page finished something worth keeping: show it."""
        self.query_one(RunsPane).fill(run.folder)
        self.action_page("runs")
        if report:
            self.show_file(run.report)

    def on_bench_pane_finished(self) -> None:
        self.query_one(RunsPane).fill()

    def on_live_pane_keep(self, event: LivePane.Keep) -> None:
        self.simulate(event.ask)

    @aside("work", replace=False)
    def simulate(self, ask: Request) -> None:
        tell(self, self.say, f"Simulating {ask.preset or ask.model}")
        try:
            rec = run_request(ask, progress=keep_going)
            run = save_run(rec, self.workspace / "results", checks=checks_for(rec) if ask.model in ("lif", "izhikevich", "adex") else None)
        except (ValueError, KeyError, FloatingPointError, OSError) as error:
            tell(self, self.say, str(error.args[0] if error.args else error), True)
            return
        tell(self, self.saved, run)

    @aside("docs")
    def action_docs(self, start: str = "") -> None:
        from ..views.docs import write_docs

        tell(self, self.show_file, write_docs(start=start))

    @aside("brain")
    def action_brain(self) -> None:
        from ..views.brain_page import write_brain

        page = self.workspace / "results" / "living-brain.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        write_brain(page)
        tell(self, self.show_file, page)
