"""A neuron that runs while you watch. Turn its knobs, touch it, keep what you find."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Deque, List, Optional, Tuple

import numpy as np
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Static

from ..core.actions import Request, command_line
from ..engine.language import library
from ..engine.neurons.cells import Param
from ..engine.analysis.measure import PATTERN_WORDS, measure_train
from ..engine.neurons.simulate import LiveCell, Stimulus
from ..views.ink import ACCENT, FAINT, HOT, MUTED, SECOND
from ..views.term import Canvas, draw_lines, frame, soft

SAMPLE = 0.5  # ms between points on the screen


class Knob(Widget):
    """One parameter. Click or drag its bar, or use the arrow keys."""

    DEFAULT_CSS = "Knob { height: 1; width: 1fr; }"

    class Turned(Message):
        def __init__(self, name: str, value: float) -> None:
            super().__init__()
            self.param, self.value = name, value

    class Picked(Message):
        def __init__(self, name: str) -> None:
            super().__init__()
            self.param = name

    def __init__(self, spec: Param, value: float) -> None:
        super().__init__()
        self.spec, self.value, self.chosen, self.dragging = spec, value, False, False
        self.tooltip = f"{spec.help} ({spec.low:g} to {spec.high:g} {spec.unit})"

    @property
    def bar(self) -> int:
        return max(4, self.size.width - 20)

    def render(self) -> Text:
        share = (self.value - self.spec.low) / (self.spec.high - self.spec.low)
        full = int(round(min(max(share, 0.0), 1.0) * (self.bar - 1)))
        color = ACCENT if self.chosen else SECOND
        out = Text(no_wrap=True)
        out.append("▸" if self.chosen else " ", style=f"bold {ACCENT}")
        out.append(f"{self.spec.name:<8}", style="bold" if self.chosen else "")
        out.append("━" * full, style=color)
        out.append("●", style=color)
        out.append("─" * (self.bar - 1 - full), style=FAINT)
        out.append(f" {self.value:>7.4g}", style="bold" if self.chosen else MUTED)
        return out

    def place(self, x: int) -> None:
        share = (x - 9) / max(1, self.bar - 1)
        raw = self.spec.low + min(max(share, 0.0), 1.0) * (self.spec.high - self.spec.low)
        step = self.spec.step / 2
        self.post_message(self.Turned(self.spec.name, round(raw / step) * step))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        self.post_message(self.Picked(self.spec.name))
        if event.x >= 8:
            self.dragging = True
            self.capture_mouse()
            self.place(event.x)

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self.dragging:
            self.place(event.x)

    def on_mouse_up(self) -> None:
        self.dragging = False
        self.release_mouse()


class LivePane(Horizontal, can_focus=True):
    """The voltage on the left, the knobs on the right."""

    BINDINGS = [
        Binding("space", "poke", "Touch it"),
        Binding("up", "pick(-1)", "Knob", key_display="↑↓"),
        Binding("down", "pick(1)", "Next knob", show=False),
        Binding("left", "turn(-1)", "Turn", key_display="←→"),
        Binding("right", "turn(1)", "Turn up", show=False),
        Binding("shift+left", "turn(-5)", "Turn down fast", show=False),
        Binding("shift+right", "turn(5)", "Turn up fast", show=False),
        Binding("m", "model", "Model"),
        Binding("p", "preset", "Preset"),
        Binding("n", "noise", "Noise"),
        Binding("s", "keep", "Save as a run"),
        Binding("x", "restart", "Restart", show=False),
    ]
    class Keep(Message):
        """Asks for a proper, checked run with these settings."""

        def __init__(self, ask: Request) -> None:
            super().__init__()
            self.ask = ask

    def __init__(self, workspace: Optional[Path] = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.workspace = workspace
        self.cell = LiveCell("izhikevich", "chattering")
        self.points: Deque[float] = deque(maxlen=int(self.span / SAMPLE))
        self.spikes: Deque[float] = deque(maxlen=2000)
        self.touched: Deque[float] = deque(maxlen=20)
        self.orbit: Deque[Tuple[float, float]] = deque(maxlen=700)
        self.chosen = 0
        self.frame = 0
        self.file = ""  # the path of the model, if it is one of your own

    def compose(self) -> ComposeResult:
        with Vertical(id="live-left"):
            yield Static(id="live-title")
            yield Static(id="live-plot")
            yield Static(id="live-facts")
            yield Static(id="live-command")
        with VerticalScroll(id="live-right", can_focus=False):
            yield Static(id="live-model")
            yield Vertical(id="knobs")
            yield Static(id="live-help")
            yield Static(id="live-orbit")

    def on_mount(self) -> None:
        self.fill()
        self.set_interval(1 / 12, self.step)

    # -- the neuron ------------------------------------------------------------

    @property
    def span(self) -> float:
        """Neuron time across the screen, in ms."""
        return 200.0 if self.cell.cell.dt < 0.05 else 600.0

    @property
    def pace(self) -> float:
        """Neuron time per frame, in ms. Models with real channels need many small steps."""
        return 4.0 if self.cell.cell.dt < 0.05 else 10.0

    def step(self) -> None:
        if not self.is_on_screen or self.app.screen is not self.screen or not self.size.width or self.app.left_alone(10):
            return
        volts, spikes = self.cell.run(self.pace, SAMPLE)
        self.points.extend(volts.tolist())
        self.spikes.extend(spikes)
        self.orbit.extend(self.cell.orbit)
        self.frame += 1
        self.draw()
        if self.frame % 4 == 1:  # numbers that change twelve times a second cannot be read
            self.draw_facts()
            self.draw_orbit()

    def draw(self) -> None:
        plot = self.query_one("#live-plot", Static)
        width, height = plot.size.width, plot.size.height
        if width < 20 or height < 4:
            return
        cell = self.cell
        low, high = cell.cell.v_range
        inner, most = width - 7, self.points.maxlen or 1
        canvas = Canvas(inner, height - 2)
        wide = np.full(most, np.nan)
        if self.points:
            wide[-len(self.points):] = self.points
        shown = np.isfinite(wide)
        if shown.any():
            first = int(np.argmax(shown))
            part = Canvas(max(1, inner - first * inner // most), height - 2)
            draw_lines(part, [wide[first:]], low, high, [0])
            canvas.bits[:, -part.width:], canvas.ink[:, -part.width:] = part.bits, part.ink
        axis = Text(f"{'-' + format(self.span, 'g') + ' ms':<{inner - 3}}now", style=MUTED)
        plot.update(frame(canvas.rows(), low, high, "mV", axis), layout=False)

    def draw_facts(self) -> None:
        """What the neuron did in the last second of its life."""
        now = self.cell.time
        recent = np.array([t for t in self.spikes if t > now - 1000.0]) - max(0.0, now - 1000.0)
        life = min(now, 1000.0) or 1.0
        facts = Text(no_wrap=True, overflow="ellipsis")
        if now < 150:
            facts.append("Starting up", style=MUTED)
        else:
            row = measure_train(recent, life)
            facts.append(f"{recent.size / life * 1000:.0f}", style=f"bold {ACCENT}")
            facts.append(" spikes a second   ", style=MUTED)
            facts.append(PATTERN_WORDS[row["pattern"]].capitalize())
        if self.touched and now - self.touched[-1] < 60:
            facts.append("   touched", style=f"bold {HOT}")
        self.query_one("#live-facts", Static).update(facts, layout=False)

    def draw_orbit(self) -> None:
        """Voltage against the slow variable. Every spike is one trip around the loop."""
        view = self.query_one("#live-orbit", Static)
        width, height = view.size.width, view.size.height
        if height < 9 or width < 20:
            return
        name, unit = self.cell.cell.slow_name
        if not name or len(self.orbit) < 2:
            view.update("")
            return
        points = np.array(self.orbit)
        (low, high), (bottom, top) = self.cell.cell.v_range, (points[:, 1].min(), points[:, 1].max())
        pad = max(0.08 * (top - bottom), 1e-3 * max(1.0, abs(top)))
        bottom, top = bottom - pad, top + pad
        canvas = Canvas(width - 7, height - 5)
        across, down = canvas.dots
        x = ((points[:, 0] - low) / (high - low) * (across - 1)).round().astype(int)
        y = ((top - points[:, 1]) / (top - bottom) * (down - 1)).round().astype(int)
        canvas.scatter(x, y, 1)
        canvas.scatter(x[-1] + np.array([0, 1, 0, 1]), y[-1] + np.array([0, 0, 1, 1]), 2)
        axis = Text.assemble((f"{low:<8g}{'voltage':^{max(7, width - 23)}}{high:>8g}", MUTED))
        view.update(Text("\n").join([soft(f"{name} against voltage"), frame(canvas.rows(), bottom, top, unit, axis, 2)]), layout=False)

    # -- the controls ------------------------------------------------------------

    def fill(self) -> None:
        """Show the current model: its story, its knobs, its command."""
        cell = self.cell.cell
        holder = self.query_one("#knobs", Vertical)
        holder.remove_children()
        holder.mount(*[Knob(p, self.cell.values[p.name]) for p in cell.params])
        self.chosen = min(self.chosen, len(cell.params) - 1)
        self.points = deque(maxlen=int(self.span / SAMPLE))
        self.spikes.clear()
        self.touched.clear()
        self.orbit.clear()
        self.call_after_refresh(self.mark)

    def mark(self) -> None:
        cell = self.cell.cell
        preset = next((p for p in cell.presets if p.name == self.cell.preset), None)
        for k, knob in enumerate(self.query(Knob)):
            knob.chosen, knob.value = k == self.chosen, self.cell.values[knob.spec.name]
            knob.refresh()
        self.query_one("#live-title", Static).update(Text.assemble(
            ("▍", ACCENT), (cell.name, "bold"), (f"   {preset.blurb if preset else cell.summary}", MUTED),
            no_wrap=True, overflow="ellipsis"))
        noise = "on" if self.cell.noise else "off"
        self.query_one("#live-model", Static).update(Text.assemble(
            ("m  ", f"bold {ACCENT}"), ("model   ", MUTED), cell.id, "\n",
            ("p  ", f"bold {ACCENT}"), ("preset  ", MUTED), preset.name if preset else "your own", "\n",
            ("n  ", f"bold {ACCENT}"), ("noise   ", MUTED), noise, "\n"))
        spec = cell.params[self.chosen]
        self.query_one("#live-help", Static).update(soft(f"\n{spec.name}: {spec.help}" + (f", in {spec.unit}" if spec.unit else "")))
        self.query_one("#live-command", Static).update(soft(command_line(self.request())))

    def request(self) -> Request:
        cell = self.cell.cell
        base = cell.resolve(self.cell.preset)
        changed = {k: v for k, v in self.cell.values.items() if v != float(base[k])}
        return Request(self.name_of(cell.id), self.cell.preset, changed, duration=1000.0,
                       stimulus=Stimulus(noise=self.cell.noise) if self.cell.noise else Stimulus())

    def name_of(self, usual: str) -> str:
        """What to type to get this model."""
        if not self.file or self.workspace is None:
            return usual
        return Path(self.file).relative_to(self.workspace / "models").with_suffix("").as_posix()

    def set_value(self, name: str, value: float) -> None:
        self.cell.turn(name, float(f"{value:.6g}"))
        self.mark()

    def on_knob_turned(self, event: Knob.Turned) -> None:
        event.stop()
        self.set_value(event.param, event.value)

    def on_knob_picked(self, event: Knob.Picked) -> None:
        event.stop()
        names = [p.name for p in self.cell.cell.params]
        self.chosen = names.index(event.param)
        self.focus()
        self.mark()

    def on_click(self, event: events.Click) -> None:
        if event.widget is not None and event.widget.id == "live-plot":
            self.action_poke()

    def action_pick(self, by: int) -> None:
        self.chosen = (self.chosen + by) % len(self.cell.cell.params)
        self.mark()
        knobs: List[Knob] = list(self.query(Knob))
        knobs[self.chosen].scroll_visible()

    def action_turn(self, by: int) -> None:
        spec = self.cell.cell.params[self.chosen]
        self.set_value(spec.name, self.cell.values[spec.name] + by * spec.step)

    def action_poke(self) -> None:
        self.cell.poke()
        self.touched.append(self.cell.time)

    def action_model(self) -> None:
        """The next model: the built-in ones, the library, then your own files."""
        names = [*library.names(), *[str(p) for p in library.own_files(self.workspace)]]
        at = next((k for k, n in enumerate(names) if n in (self.cell.cell.id, self.file)), -1)
        for step in range(1, len(names) + 1):
            following = names[(at + step) % len(names)]
            try:
                cell = library.find_model(following, self.workspace)
                self.cell.load(cell, cell.presets[0].name if cell.presets else "")
            except (ValueError, KeyError, OSError) as error:
                self.app.say(f"{Path(following).name}: {error.args[0] if error.args else error}", True)
                continue
            self.file = following if following.endswith(".toml") else ""
            break
        self.chosen = 0
        self.fill()

    def action_preset(self) -> None:
        names = [p.name for p in self.cell.cell.presets]
        at = names.index(self.cell.preset) if self.cell.preset in names else -1
        self.cell.load(self.cell.cell.id, names[(at + 1) % len(names)])
        self.fill()

    def action_noise(self) -> None:
        self.cell.noise = 0.0 if self.cell.noise else float(f"{0.2 * self.cell.cell.param('I').high:.3g}")
        self.mark()

    def action_restart(self) -> None:
        self.cell.reset()
        self.cell.time = 0.0
        self.fill()

    def action_keep(self) -> None:
        self.post_message(self.Keep(self.request()))
