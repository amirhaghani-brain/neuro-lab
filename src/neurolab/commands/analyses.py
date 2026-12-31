"""Commands that look deeper into a recording."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List

import click

from .brainlab import _present
from .expert import JSON, REPORT, SAVE
from .science import explained, load_result, progress, reading_options, reads, screen

NEURONS = click.option("--neuron", "neurons", type=click.IntRange(min=0), multiple=True, help="Only this neuron, counting from 0. Repeat it for more.")
CHANNELS = click.option("-c", "--channel", "channels", multiple=True, metavar="NAME", help="Which channel, by its label or number. Repeat it for more.")


def shared(command: Callable) -> Callable:
    """What every analysis takes: how to read the file, and what to do with the answer."""
    for option in (SAVE, JSON, REPORT):
        command = option(command)
    return reading_options(command)


def _load(ctx: click.Context, recording: str, reading: Dict[str, Any]) -> Any:
    reading["time_unit"] = reading.get("time_unit") or ""
    with progress(f"Reading {recording}"):
        return load_result(ctx, recording, **reading)


def _finish(ctx: click.Context, rec: Any, command: str, report: bool, as_json: bool, save: bool) -> None:
    rec.meta["command"] = command
    _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@click.group()
def analyze():
    """Look deeper into a recording: cells, spikes, pairs, rhythms, events, crowds.

    \b
    RECORDING is a file, a saved run ('last' or its number), or open data:
      lab analyze cell cell1.abf              the properties of one neuron
      lab analyze trains last                 how regularly each neuron fires
      lab analyze pairs units.csv             which neurons drive which
      lab analyze rhythm eeg-rest             the rhythms, and where they are
      lab analyze trigger eeg-hands -c C3     what follows an event
      lab analyze crowd last                  what the whole population does
    """


@analyze.command()
@click.argument("recording")
@shared
@click.pass_context
def cell(ctx, recording, report, as_json, save, **reading):
    """Measure one neuron from steps of current, as a patch-clamp lab does.

    Reads every sweep of the file. Works on simulations too:

    \b
    lab sim hh --sweep I=-10:40:11
    lab analyze cell last
    """
    from ..engine.analysis.analyze import cell as work

    reading["sweep"] = reading.get("sweep") or ("" if "human-neuron" in recording else "all")
    with explained():
        rec = work(_load(ctx, recording, reading))
        _finish(ctx, rec, f"lab analyze cell {recording}", report, as_json, save)


@analyze.command()
@click.argument("recording")
@NEURONS
@shared
@click.pass_context
def trains(ctx, recording, neurons, report, as_json, save, **reading):
    """Regularity, bursts and refractory period of every neuron."""
    from ..engine.analysis.analyze import trains as work

    with explained():
        rec = work(_load(ctx, recording, reading), neurons)
        _finish(ctx, rec, " ".join([f"lab analyze trains {recording}", *[f"--neuron {k}" for k in neurons]]), report, as_json, save)


@analyze.command()
@click.argument("recording")
@NEURONS
@click.option("--most", type=click.IntRange(2, 200), default=40, show_default=True, help="Compare at most this many, the busiest first.")
@click.option("--reach", type=click.FloatRange(10, 500), default=50.0, show_default=True, help="Longest delay to look at, in ms.")
@shared
@click.pass_context
def pairs(ctx, recording, neurons, most, reach, report, as_json, save, **reading):
    """Find neurons that fire together, and links from one to another."""
    from ..engine.analysis.analyze import pairs as work

    with explained():
        source = _load(ctx, recording, reading)
        with progress("Comparing every pair"):
            rec = work(source, neurons, reach, most)
        _finish(ctx, rec, " ".join([f"lab analyze pairs {recording}", *[f"--neuron {k}" for k in neurons]]), report, as_json, save)


@analyze.command()
@click.argument("recording")
@CHANNELS
@click.option("--against", metavar="RECORDING", help="Compare with this one, such as eeg-rest/eyes-open.")
@click.option("--low", type=click.FloatRange(min=0.1), default=1.0, show_default=True, help="Lowest frequency, in Hz.")
@click.option("--high", type=click.FloatRange(min=1), help="Highest frequency, in Hz.")
@shared
@click.pass_context
def rhythm(ctx, recording, channels, against, low, high, report, as_json, save, **reading):
    """Find rhythms, how sure they are, and where on the head.

    \b
    lab analyze rhythm eeg-rest --against eeg-rest/eyes-open
    lab analyze rhythm last --high 200
    """
    from ..engine.analysis.analyze import rhythm as work

    with explained():
        source = _load(ctx, recording, reading)
        other = _load(ctx, against, reading) if against else None
        with progress("Looking for rhythms"):
            rec = work(source, channels, other, low, high or 0.0)
        _finish(ctx, rec, " ".join([f"lab analyze rhythm {recording}", *[f"-c {c}" for c in channels], *([f"--against {against}"] if against else [])]),
                report, as_json, save)


@analyze.command()
@click.argument("recording")
@CHANNELS
@click.option("--at", metavar="T1,T2,...", help="Times of the event, in ms.")
@click.option("--every", type=click.FloatRange(min=1), metavar="MS", help="The event comes back every so many ms.")
@click.option("--file", "table", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="A table of events: the time in ms, then a name if you like.")
@click.option("--neuron", type=click.IntRange(min=0), help="Use the spikes of this neuron as the event.")
@click.option("--before", type=click.FloatRange(min=1), default=200.0, show_default=True, help="How much to show before it, in ms.")
@click.option("--after", type=click.FloatRange(min=1), default=800.0, show_default=True, help="How much to show after it, in ms.")
@shared
@click.pass_context
def trigger(ctx, recording, channels, at, every, table, neuron, before, after, report, as_json, save, **reading):
    """Average what happens around an event, or around a spike.

    \b
    lab analyze trigger eeg-hands -c C3 -c C4
    lab analyze trigger units.csv --at 1000,2000,3000
    lab analyze trigger last --neuron 0 --before 50 --after 10
    """
    from ..engine.analysis.analyze import trigger as work

    with explained():
        source = _load(ctx, recording, reading)
        if table:
            reads(ctx, table)
        times = events_from(at, every, table, source.duration)
        rec = work(source, times, neuron=neuron, channels=channels, before=before, after=after)
        more = [f"-c {c}" for c in channels] + ([f"--at {at}"] if at else []) + ([f"--every {every:g}"] if every else []) + (
            [f"--file {table}"] if table else []) + ([f"--neuron {neuron}"] if neuron is not None else []) + [f"--before {before:g} --after {after:g}"]
        _finish(ctx, rec, " ".join([f"lab analyze trigger {recording}", *more]), report, as_json, save)


def events_from(at: str, every: float, table: Any, duration: float) -> Any:
    """The events that a person named, or None to use the marks in the recording."""
    import csv

    import numpy as np

    if at:
        try:
            return {"the event": np.array([float(x) for x in at.split(",")])}
        except ValueError:
            raise ValueError("--at takes times in ms, such as --at 1000,2000,3000") from None
    if every:
        return {f"every {every:g} ms": np.arange(every, duration, every)}
    if table is None:
        return None
    out: Dict[str, List[float]] = {}
    with table.open(newline="", encoding="utf-8-sig") as handle:
        for k, row in enumerate(csv.reader(handle)):
            if not row or not row[0].strip():
                continue
            try:
                out.setdefault(row[1].strip() if len(row) > 1 else "the event", []).append(float(row[0]))
            except ValueError:
                if k:
                    raise ValueError(f"{table.name}, line {k + 1}: '{row[0]}' is not a time in ms") from None
    if not out:
        raise ValueError(f"{table.name} holds no events. Give one line for each: the time in ms, a comma, and a name")
    return {k: np.array(v) for k, v in out.items()}


@analyze.command()
@click.argument("recording")
@click.option("--smooth", type=click.FloatRange(1, 1000), default=20.0, show_default=True, help="Width of the smoothing, in ms.")
@shared
@click.pass_context
def crowd(ctx, recording, smooth, report, as_json, save, **reading):
    """The main patterns of a population, and the path it takes."""
    from ..engine.analysis.analyze import crowd as work

    with explained():
        rec = work(_load(ctx, recording, reading), smooth)
        _finish(ctx, rec, f"lab analyze crowd {recording}" + (f" --smooth {smooth:g}" if smooth != 20 else ""), report, as_json, save)


COMMANDS = (analyze,)
