"""Show results in the terminal: a plot, plain sentences, and how far to trust them."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from rich.console import Console, Group, RenderableType
from rich.table import Table
from rich.text import Text

from ..engine.analysis.measure import describe, measure
from ..engine.recording import Recording, Trace
from ..engine.runs import Run
from .figure import draw_panel
from .ink import ACCENT, FAINT, HOT, MUTED, SECOND, SERIES, WARM
from .term import plot_brain, plot_raster, plot_trace, plot_xy, soft

MARKS = {"pass": ("✓", ACCENT), "warn": ("!", WARM), "fail": ("✗", HOT)}


def heading(title: str, note: str = "") -> Text:
    out = Text(no_wrap=True, overflow="ellipsis")
    out.append("▍", style=ACCENT)
    out.append(title, style="bold")
    if note:
        out.append("   " + note, style=MUTED)
    return out


def time_text(ms: float) -> str:
    return f"{ms / 1000:.4g} s" if ms >= 1000 else f"{ms:.4g} ms"


def _cut(trace: Trace, start: float, stop: float) -> Trace:
    first, last = (int(round((t - trace.start) / trace.dt)) for t in (start, stop))
    return replace(trace, data=trace.data[:, max(0, first):max(2, last)], start=max(start, trace.start))


def readable(rec: Recording, width: int) -> Tuple[float, float]:
    """The stretch of time to draw, so that spikes stay separate instead of filling the plot.

    A fit shows the start of its exam: the part that the model never saw.
    """
    columns = max(10, width - 9)
    busiest = max((t.size for t in rec.trains()), default=0)
    # About four characters for each spike.
    span = rec.duration if busiest * 4 <= columns else rec.duration * columns / (busiest * 4)
    start = min(float(rec.meta.get("split") or 0.0), rec.duration - span)
    size = 10.0 ** np.floor(np.log10(span))
    span = min(rec.duration, float(np.floor(span / size) * size)) if span < rec.duration else span
    return max(0.0, start), max(0.0, start) + span


def same_part(a: Recording, b: Recording, width: int) -> Tuple[float, float]:
    """A stretch of time that shows both recordings well, for putting them under each other."""
    start, stop = min((readable(rec, width) for rec in (a, b)), key=lambda p: p[1] - p[0])
    end = min(a.duration, b.duration)
    return (start, stop) if stop <= end else (0.0, min(stop - start, end))


def picture(rec: Recording, width: int, height: int = 9, part: Optional[Tuple[float, float]] = None) -> List[RenderableType]:
    """The one or two plots that show this recording best. ``part`` sets the stretch of time for voltage."""
    kind = rec.meta.get("kind", "")
    sweep = rec.meta.get("sweep")
    if kind == "analysis":
        out_: List[RenderableType] = []
        for k, panel in enumerate(rec.meta["panels"]):
            out_ += ([Text()] if k else []) + draw_panel(panel, width, height + 2)
        return out_
    if kind == "brain" and rec.trace("activity") is not None:
        return [plot_brain(rec, width, height + 5)]
    if sweep and rec.units == len(sweep["values"]):
        rates = [t.size / rec.duration * 1000.0 for t in rec.trains()]
        unit = f" ({sweep['unit']})" if sweep.get("unit") not in ("", "a.u.", None) else ""
        out: List[RenderableType] = [plot_xy(sweep["values"], rates, width, height, f"{sweep['name']}{unit}", "Hz")]
        if rec.units <= 16:
            out += [Text(), plot_raster(rec, width, rec.units)]
        return out
    volts = rec.trace("voltage")
    if kind == "connectome":
        out = [plot_raster(rec, width, height + 2)] if rec.spike_times.size else [plot_trace(rec.traces[0], width, height + 2)] if rec.traces else []
        for panel in (rec.meta.get("extra_panels") or [])[:1]:
            out += [Text(), *draw_panel(panel, width, height + 2)]
        return out
    if kind in ("network", "circuit") or (rec.units > 4 and rec.spike_times.size):
        out = [plot_raster(rec, width, height + 2)]
        for panel in rec.meta.get("extra_panels") or []:
            out += [Text(), *draw_panel(panel, width, height + 2)]
        return out
    if volts is None and rec.spike_times.size:
        return [plot_raster(rec, width, height)]
    out = []
    current = rec.trace("current")
    if volts is not None:
        start, stop = part or readable(rec, width)
        if stop - start < rec.duration:
            volts, current = _cut(volts, start, stop), _cut(current, start, stop) if current is not None else None
            out.append(soft(f"{start:g} to {time_text(stop) if stop < 1000 else f'{stop:g} ms'}, of {time_text(rec.duration)}"))
    if kind == "fit" and volts is not None and volts.data.shape[0] == 2:
        for row, name in enumerate(volts.labels):
            one = replace(volts, data=volts.data[row:row + 1], labels=[name])
            out += [Text.assemble(("● ", SERIES[row]), (name, MUTED)), plot_trace(one, width, max(4, height * 2 // 3), colors=[row])]
        return out
    for trace in ([volts] if volts is not None else rec.traces[:2]):
        out.append(plot_trace(trace, width, height))
    if volts is not None and current is not None and np.ptp(current.data) > 0:
        out += [Text(), plot_trace(current, width, 3, most=1, axis=False, colors=[1])]
    return out


def number(value: Any) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.3g}"
    return str(value)


def table(columns: Sequence[str], rows: Iterable[Sequence[Any]], right: Sequence[int] = ()) -> Table:
    out = Table(box=None, padding=(0, 2, 0, 0), header_style=MUTED, pad_edge=False, show_header=any(columns))
    for i, name in enumerate(columns):
        out.add_column(name, justify="right" if i in right else "left", overflow="fold")
    for row in rows:
        out.add_row(*[c if isinstance(c, Text) else Text(number(c)) for c in row])
    return out


def key_numbers(rows: Sequence[Sequence[Any]]) -> List[RenderableType]:
    if not rows:
        return []
    return [table(["", "", ""], [[Text(str(r[0]), style=MUTED), Text(number(r[1]), style="bold"), str(r[2] or "")] for r in rows], (1,)), Text()]


def neurons_table(numbers: Dict[str, Any], most: int = 12) -> Optional[Table]:
    rows = numbers.get("neurons") or []
    if len(rows) < 2:
        return None
    return table(["neuron", "spikes", "rate (Hz)", "irregularity", "pattern"],
                 [[r["label"], r["spikes"], r["rate_hz"], r["isi_cv"], r["pattern"]] for r in rows[:most]], (1, 2, 3))


def sentences(lines: Iterable[str]) -> Text:
    return Text("\n").join(Text(line) for line in lines)


def checks_text(checks: Iterable[Any]) -> Table:
    out = Table.grid(padding=(0, 1))
    out.add_column(no_wrap=True)
    out.add_column(overflow="fold")
    for c in checks:
        # Saved checks are dictionaries, fresh ones are objects.
        name, mark, detail = (c["name"], c["result"], c["detail"]) if isinstance(c, dict) else (c.name, c.mark, c.detail)
        sign, color = MARKS.get(mark, MARKS["warn"])
        out.add_row(Text(sign, style=f"bold {color}"), Text.assemble((name, "bold"), (f"  {detail}", MUTED)))
    return out


def show_recording(console: Console, rec: Recording, *, title: str = "", numbers: Optional[Dict[str, Any]] = None,
                   checks: Optional[Sequence[Any]] = None, height: int = 9, notes: Sequence[str] = ()) -> None:
    width = min(console.width, 120)
    numbers = numbers or measure(rec)
    note = f"{time_text(rec.duration)}" if rec.meta.get("kind") != "analysis" else ""
    if rec.units > 1 and note:
        note += f", {rec.units:,} neurons"
    parts: List[RenderableType] = [Text(), heading(title or rec.name, note), Text()]
    if rec.meta.get("kind") == "analysis":  # an answer first, then the charts it rests on
        parts += [sentences(describe(rec, numbers)), Text(), *key_numbers(numbers.get("key") or []), *picture(rec, width, height)]
        notes = notes or rec.meta.get("notes") or []
        if notes:
            parts += [Text(), Text("\n").join(Text(n, style=MUTED) for n in notes)]
            notes = ()
    else:
        parts += picture(rec, width, height)
        parts += [Text(), sentences(describe(rec, numbers))]
    if "sweep" not in numbers:
        rows = neurons_table(numbers)
        if rows is not None:
            parts += [Text(), rows]
    if rec.meta.get("kind") in ("circuit", "connectome") and rec.meta.get("notes"):
        parts += [Text(), Text("\n").join(Text(n, style=MUTED) for n in rec.meta["notes"])]
    if notes:
        parts += [Text(), Text("How the file was read: " + "; ".join(n.rstrip(".") for n in notes) + ".", style=MUTED)]
    if checks:
        parts += [Text(), checks_text(checks)]
    console.print(Group(*parts))


def runs_table(runs: Sequence[Run], first: int = 1) -> Table:
    out = Table(box=None, padding=(0, 2, 0, 0), header_style=MUTED, pad_edge=False)
    out.add_column("", justify="right", style=MUTED, no_wrap=True)
    out.add_column("when", style=MUTED, no_wrap=True)
    out.add_column("run", no_wrap=True, overflow="ellipsis", ratio=2)
    out.add_column("what happened", no_wrap=True, overflow="ellipsis", ratio=3, style=MUTED)
    out.add_column("", no_wrap=True)
    for k, run in enumerate(runs, first):
        when = str(run.info.get("when", ""))[:16].replace("T", " ")
        summary = run.info.get("summary") or [""]
        out.add_row(str(k), when, Text(run.title), Text(str(summary[0])), verdict_mark(run.info.get("checks") or []))
    out.expand = True
    return out


def verdict_mark(checks: Sequence[Dict[str, Any]]) -> Text:
    if not checks:
        return Text("·", style=FAINT)
    results = {c.get("result") for c in checks}
    worst = "fail" if "fail" in results else "warn" if "warn" in results else "pass"
    return Text(MARKS[worst][0], style=f"bold {MARKS[worst][1]}")


def comparison_table(rows: Sequence[Dict[str, Any]], a: str, b: str) -> Table:
    def change(row: Dict[str, Any]) -> Text:
        value = row["change"]
        if value is None:
            same = row["a"] == row["b"]
            return Text("same" if same else ("" if row["name"].startswith("Spike timing") else "different"),
                        style=MUTED if same else WARM)
        if abs(value) < 5e-4:
            return Text("same", style=MUTED)
        if value >= 2:
            return Text(f"{value + 1:.3g} times", style=WARM)
        return Text(f"{value:+.1%}", style=WARM if abs(value) > 0.05 else MUTED)

    return table(["", a, b, "change"], [
        [row["name"] + (f" ({row['unit']})" if row["unit"] else ""), row["a"], row["b"], change(row)] for row in rows], (1, 2, 3))


__all__ = ["ACCENT", "SECOND", "checks_text", "comparison_table", "heading", "picture", "runs_table", "same_part", "show_recording",
           "table", "time_text"]
