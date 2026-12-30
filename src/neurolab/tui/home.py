"""The first page: a living brain, what you can do, and where your work is."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, List, Optional

import numpy as np
from rich.segment import Segment
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from ..core.telemetry import get_daily_concept
from ..core.workspace import TOOLS, list_tool_files
from ..engine.runs import list_runs
from ..views.art import wordmark
from ..views.present import verdict_mark
from ..views.ink import ACCENT, MUTED, SECOND
from ..views.term import soft
from .background import aside, keep_going, tell


@lru_cache(maxsize=30_000)
def on(back: Style, style: Style) -> Style:
    return back + style


class BrainView(Widget):
    """The anatomical brain, turning slowly while its simulated waves pass over it."""

    DEFAULT_CSS = "BrainView { width: 1fr; height: 1fr; }"
    FRAMES_PER_SECOND = 8

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.turn, self.tilt, self.moment = -1.35, 0.16, 0
        self.light: Optional[np.ndarray] = None
        self.grid: Optional[np.ndarray] = None
        self.hand: Optional[tuple] = None
        self.back: Optional[Style] = None

    def on_mount(self) -> None:
        self.think()
        self.set_interval(1 / self.FRAMES_PER_SECOND, self.step)

    @aside("think")
    def think(self) -> None:
        from ..engine.brains.brain import simulate_brain
        from ..views.braincast import glow

        light = glow(simulate_brain(5000.0, preset="rest", progress=keep_going).trace("activity").data)
        tell(self.app, setattr, self, "light", light)

    def step(self) -> None:
        # Draw only what can be seen, so an idle dashboard costs nothing.
        if not self.is_on_screen or self.app.screen is not self.screen or not self.size.width or self.app.left_alone(2):
            return
        if self.hand is None and not self.app.calm:
            self.turn += 0.022
        # 24 ms of brain time per frame: about a fifth of real speed, slow enough to follow.
        self.moment += 6
        self.draw()

    def draw(self) -> None:
        from ..views.braincast import cast

        now = None
        if self.light is not None:
            span = self.light.shape[1] - 300
            now = self.light[:, 250 + self.moment % span]
        self.grid = cast(self.size.width, self.size.height, self.turn, self.tilt, now)
        self.refresh()

    def render_line(self, y: int) -> Strip:
        from ..views.braincast import row_segments

        width = self.size.width
        if self.grid is None or self.grid.shape != (2 * self.size.height, width):
            return Strip.blank(width, self.rich_style)
        if y == 0 or self.back is None:
            self.back = Style(bgcolor=self.rich_style.bgcolor)
        return Strip([Segment(text, on(self.back, style)) for text, style in row_segments(self.grid, y)], width)

    def on_mouse_down(self, event: events.MouseDown) -> None:
        self.capture_mouse()
        self.hand = (event.screen_x, event.screen_y, self.turn, self.tilt)

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self.hand:
            x, y, turn, tilt = self.hand
            self.turn = turn - (event.screen_x - x) * 0.045
            self.tilt = float(np.clip(tilt + (event.screen_y - y) * 0.07, -1.3, 1.45))
            self.draw()

    def on_mouse_up(self) -> None:
        self.release_mouse()
        self.hand = None


JOBS = (
    ("studio", "Open the Studio: learn, build and see it", "o"),
    ("live", "Touch a living neuron", "l"),
    ("docs", "Learn it: lessons, guides, every command", "d"),
    ("bench", "Use a tool, from phase planes to decoding", "w"),
    ("files", "Open a recording or a script", "f"),
    ("runs", "Look at your saved runs", "r"),
    ("check", "Check that the results can be trusted", "c"),
    ("brain", "Explore the 3D brain in your browser", "b"),
)


class HomePane(Horizontal):
    """Brain on the left, everything you can start on the right."""

    class Chosen(Message):
        def __init__(self, job: str) -> None:
            super().__init__()
            self.job = job

    def __init__(self, workspace: Path, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.workspace = workspace

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="home-left", can_focus=False):
            yield BrainView(id="brain")
            yield Static(soft("Real anatomy, simulated rhythm. Drag it."), id="brain-note")
        with VerticalScroll(id="home-right", can_focus=False):
            yield Static(id="home-title")
            yield OptionList(*[Option(Text.assemble((f"{key}  ", f"bold {ACCENT}"), text), id=job) for job, text, key in JOBS],
                             id="jobs")
            yield Static(id="home-tools")
            yield Static(id="home-today")
            yield Static(id="home-recent")

    def on_mount(self) -> None:
        self.fill()

    def fill(self) -> None:
        place = str(self.workspace).replace(str(Path.home()), "~", 1)
        self.query_one("#home-title", Static).update(Text.assemble(wordmark(), (f"   {place}", MUTED), no_wrap=True, overflow="ellipsis"))
        tools = Table.grid(padding=(0, 2))
        cells: List[Text] = []
        for key, tool in enumerate(TOOLS.values(), 1):
            count = len(list_tool_files(tool.id, self.workspace, include_unclassified=False))
            cells.append(Text.assemble((f"{key}  ", f"bold {SECOND}"), tool.name.split(" &")[0].split(" /")[0],
                                       (f"  {count or ''}", MUTED)))
        for left, right in zip(cells[:3], cells[3:]):
            tools.add_row(left, right)
        self.query_one("#home-tools", Static).update(tools)
        today = get_daily_concept()
        self.query_one("#home-today", Static).update(Text.assemble(
            ("Today  ", MUTED), (today["title"], "bold"), "\n", (today["formula"], ACCENT), "\n", (today["desc"], MUTED)))
        recent = list_runs(self.workspace / "results")[:6]
        lines = [Text.assemble(verdict_mark(run.info.get("checks") or []), "  ", run.title) for run in recent]
        self.query_one("#home-recent", Static).update(Text("\n").join([soft("Your last runs"), *lines]) if recent else Text())

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.post_message(self.Chosen(str(event.option.id)))
