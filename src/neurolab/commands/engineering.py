"""Commands for neuroengineering: put signals into neurons, take spikes out of wires, and read what they say."""

from __future__ import annotations

from pathlib import Path
from typing import Any, List

import click

from .analyses import CHANNELS, _finish, _load, events_from, shared
from .brainlab import _present
from .expert import JSON, PARAM, REPORT, SAVE
from .science import TIME, explained, progress, reads, screen


@click.group()
def stim():
    """Stimulate: a nerve fibre, one neuron, or a rhythm.

    \b
    lab stim nerve                  an electrode beside a nerve fibre
    lab stim cell hh                strength and duration, for any neuron model
    lab stim loop beta              pulses timed by the rhythm they should calm
    """


@stim.command()
@click.option("--fibre", type=click.FloatRange(1, 30), default=10.0, show_default=True, metavar="UM", help="Thickness of the fibre with its myelin.")
@click.option("--distance", type=click.FloatRange(0.05, 50), default=1.0, show_default=True, metavar="MM", help="From the electrode to the fibre.")
@click.option("--width", type=click.FloatRange(0.005, 50), default=0.1, show_default=True, metavar="MS", help="How long one phase of the pulse lasts.")
@click.option("--shape", type=click.Choice(["cathodic", "anodic", "biphasic", "anodic-first"]), default="cathodic", show_default=True, help="The form of the pulse.")
@click.option("--pause", type=click.FloatRange(0, 10), default=0.0, metavar="MS", help="Time between the two phases.")
@click.option("--area", type=click.FloatRange(0.00001, 1000), default=1.0, show_default=True, metavar="MM2", help="Surface of the electrode, for the safety check.")
@click.option("--current", type=click.FloatRange(0.0001, 1000), metavar="MA", help="Strength to show. Default: 1.2 times what is needed.")
@click.option("--resistivity", type=click.FloatRange(10, 5000), default=300.0, show_default=True, metavar="OHM-CM", help="Of the tissue.")
@click.option("--offset", type=click.FloatRange(0, 0.5), default=0.0, show_default=True, help="Where the electrode sits between two nodes. 0 is right above one.")
@REPORT
@JSON
@SAVE
@click.pass_context
def nerve(ctx, fibre, distance, width, shape, pause, area, current, resistivity, offset, report, as_json, save):
    """Find the pulse that excites a nerve fibre, and whether it is safe.

    \b
    lab stim nerve --fibre 12 --distance 2
    lab stim nerve --shape biphasic --width 0.06 --area 6
    """
    from ..engine.neurons import electrode

    with explained():
        with progress("Finding thresholds") as tell:
            rec = electrode.nerve(electrode.Fibre(fibre, distance, resistivity, offset=offset), electrode.Pulse(shape, width, pause), area, current=current, progress=tell)
        rec.meta["command"] = " ".join([f"lab stim nerve --fibre {fibre:g} --distance {distance:g} --width {width:g} --shape {shape} --area {area:g}",
                                        *([f"--pause {pause:g}"] if pause else []), *([f"--current {current:g}"] if current else []),
                                        *([f"--resistivity {resistivity:g}"] if resistivity != 300 else []), *([f"--offset {offset:g}"] if offset else [])])
        _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@stim.command()
@click.argument("model")
@click.argument("preset", required=False, default="")
@PARAM
@REPORT
@JSON
@SAVE
@click.pass_context
def cell(ctx, model, preset, params, report, as_json, save):
    """Strength against duration for a pulse into one neuron.

    MODEL is any neuron of 'lab models', or your own file.
    """
    from ..engine.neurons import electrode

    with explained():
        with progress("Finding thresholds") as tell:
            rec = electrode.pulse_cell(model, preset, dict(params), workspace=ctx.obj["workspace"], progress=tell)
        rec.meta["command"] = " ".join(["lab stim cell", model, *([preset] if preset else []), *[f"-p {k}={v:g}" for k, v in params]])
        _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@stim.command()
@click.argument("network", default="beta")
@PARAM
@click.option("--reads", multiple=True, metavar="GROUP", help="The group whose rhythm the device listens to. Default: the first one.")
@click.option("--into", multiple=True, metavar="GROUP", help="The group that gets the pulses. Default: the first one.")
@click.option("--current", type=float, default=0.0, metavar="I", help="Strength of a pulse, in the unit of the neuron. Default: 60% of its usual range.")
@click.option("--width", type=click.FloatRange(0.1, 50), default=2.0, show_default=True, metavar="MS", help="Length of a pulse.")
@click.option("--phases", type=click.IntRange(3, 24), default=8, show_default=True, help="How many moments of the cycle to try.")
@click.option("--repeats", type=click.IntRange(1, 20), default=3, show_default=True, help="How often to run each, with new noise.")
@click.option("-t", "--time", "duration", type=TIME, default=3000.0, help="Length of a run.")
@click.option("--seed", type=int, default=1, show_default=True)
@REPORT
@JSON
@SAVE
@click.pass_context
def loop(ctx, network, params, reads, into, current, width, phases, repeats, duration, seed, report, as_json, save):
    """Time pulses by the rhythm they should calm.

    A simulated device listens to the network, waits for one moment of the cycle
    and gives a pulse. Every moment is tried, and held against the same pulses at
    random moments. NETWORK is any of 'lab models' or a file of your own.

    \b
    lab stim loop beta
    lab stim loop beta --reads STN --into GPe --width 1
    """
    from ..core import actions
    from ..engine.networks.circuit import read_circuit
    from ..engine.networks.loop import closed_loop

    with explained():
        kind = actions.find_kind(network, ctx.obj["workspace"])
        if kind.sort != "circuit" or kind.file is None:
            raise ValueError(f"'{network}' is not a network from a file. Use one of: {', '.join(actions.examples())}, or start your own with: lab new network my-net")
        spec = read_circuit(kind.file)
        with progress("Trying every moment of the rhythm") as tell:
            rec = closed_loop(spec, params=dict(params), reads=reads, into=into, current=current, width=width, phases=phases, duration=duration, repeats=repeats, seed=seed, progress=tell)
        rec.meta["command"] = " ".join([f"lab stim loop {network}", *[f"-p {k}={v:g}" for k, v in params], *[f"--reads {g}" for g in reads], *[f"--into {g}" for g in into],
                                        *([f"--current {current:g}"] if current else []), f"--width {width:g} --phases {phases} --repeats {repeats} -t {duration:g} --seed {seed}"])
        _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@click.command()
@click.argument("recording")
@click.option("--level", type=click.FloatRange(2.5, 12), default=4.5, show_default=True, help="How far a spike stands out, in units of the noise.")
@click.option("--low", type=click.FloatRange(50, 2000), default=300.0, show_default=True, metavar="HZ", help="Lower edge of the band that holds spikes.")
@click.option("--high", type=click.FloatRange(1000, 20000), default=6000.0, show_default=True, metavar="HZ", help="Upper edge.")
@click.option("--seed", type=int, default=1, show_default=True)
@shared
@click.pass_context
def sort(ctx, recording, level, low, high, seed, report, as_json, save, **reading):
    """Tell apart the neurons in an extracellular recording.

    Filters, finds spikes, groups them by shape on all wires at once, then goes
    through the signal again to catch spikes that lie on top of each other. Every
    unit gets a verdict on whether it is one neuron.

    \b
    lab sort practice/tetrode           a practice recording with a known answer
    lab sort tetrode.nwb --level 5
    lab analyze pairs last              then look for links between the units
    lab export last units.csv           or take the spikes elsewhere
    """
    from ..engine.analysis.sorting import sort as work

    with explained():
        source = _load(ctx, recording, reading)
        with progress("Sorting spikes") as tell:
            rec = work(source, level=level, low=low, high=high, seed=seed, progress=tell)
        _finish(ctx, rec, " ".join([f"lab sort {recording}", *([f"--level {level:g}"] if level != 4.5 else []), *([f"--low {low:g}"] if low != 300 else []),
                                    *([f"--high {high:g}"] if high != 6000 else []), *([f"--seed {seed}"] if seed != 1 else [])]), report, as_json, save)


@click.command()
@click.argument("recording")
@click.option("--between", metavar="A,B,...", help="The kinds of event to tell apart. Default: all of them except rest.")
@click.option("--file", "table", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="A table of events: the time in ms, then its name.")
@click.option("--follow", metavar="RECORDING", help="Follow this signal instead, such as the path of a hand. It needs the same clock.")
@CHANNELS
@click.option("--low", type=click.FloatRange(0.5, 500), default=8.0, show_default=True, metavar="HZ", help="EEG: lowest frequency to use.")
@click.option("--high", type=click.FloatRange(1, 1000), default=30.0, show_default=True, metavar="HZ", help="EEG: highest frequency.")
@click.option("--begin", type=float, metavar="MS", help="Start of the time after the event to use.")
@click.option("--end", type=float, metavar="MS", help="End of it.")
@click.option("--step", type=click.FloatRange(5, 1000), default=50.0, show_default=True, metavar="MS", help="Following: time between two guesses.")
@click.option("--shuffles", type=click.IntRange(0, 10000), default=200, show_default=True, help="How often to try with shuffled answers.")
@click.option("--seed", type=int, default=1, show_default=True)
@shared
@click.pass_context
def decode(ctx, recording, between, table, follow, channels, low, high, begin, end, step, shuffles, seed, report, as_json, save, **reading):
    """Read out what a brain signal says.

    Tells kinds of event apart, from brain waves or from spikes. Or follows a
    movement from spikes. Every score comes from data that the decoder has not
    seen, next to what luck gives.

    \b
    lab decode eeg-imagine                       hands or feet, from thoughts alone
    lab decode practice/arm                      follow a hand from 40 neurons
    lab decode practice/arm --between left,right
    lab decode units.csv --follow hand.csv
    """
    from ..engine.analysis import decode as work

    with explained():
        source = _load(ctx, recording, reading)
        said: List[str] = [f"lab decode {recording}"]
        names = [b.strip() for b in between.split(",") if b.strip()] if between else []
        moves = follow or (not names and table is None and any(t.name == "movement" for t in source.traces))
        if moves:
            other: Any = None
            if follow:
                other = _load(ctx, follow, {k: None if k != "time_unit" else "" for k in reading})
                if channels:
                    from ..engine.analysis.analyze import _rows, _signal

                    trace = _signal(other)
                    rows = _rows(other, trace, channels)
                    trace.data, trace.labels = trace.data[rows], [trace.labels[r] for r in rows] if trace.labels else trace.labels
                said.append(f"--follow {follow}")
            with progress("Following the movement") as tell:
                rec = work.movement(source, other, width=step, progress=tell)
            said += [f"--step {step:g}"] if step != 50 else []
        else:
            if table:
                reads(ctx, table)
            times = events_from("", 0.0, table, source.duration)
            with progress("Decoding, and trying with shuffled answers") as tell:
                rec = work.choices(source, times, between=names, channels=channels, low=low, high=high, begin=begin, end=end, shuffles=shuffles, seed=seed, progress=tell)
            said += [f'--between "{between}"'] if between else []
            said += [f"--file {table}"] if table else []
            said += [f"--{k} {v:g}" for k, v, usual in (("low", low, 8), ("high", high, 30), ("begin", begin, None), ("end", end, None), ("seed", seed, 1)) if v is not None and v != usual]
        said += [f"-c {c}" for c in channels]
        _finish(ctx, rec, " ".join(said), report, as_json, save)


COMMANDS = (stim, sort, decode)
