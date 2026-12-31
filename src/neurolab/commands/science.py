"""Commands that do science: simulate, open recordings, fit, check, compare."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, List, Optional, Tuple

import click

from ..views import ink

# numpy and the engine are imported inside the commands that need them, so that
# `lab --help` and `lab new` stay instant.


class Typed(click.ParamType):
    """Read a value with a function that explains what is wrong when it fails."""

    def __init__(self, name: str, reader: str) -> None:
        self.name, self.reader = name, reader

    def convert(self, value: Any, param: Any, ctx: Any) -> Any:
        if not isinstance(value, str):
            return value
        from ..core import actions

        try:
            return getattr(actions, self.reader)(value)
        except (ValueError, KeyError) as error:
            self.fail(message(error), param, ctx)


TIME = Typed("time", "read_time")
FILE = click.Path(exists=True, dir_okay=False, path_type=Path)


def message(error: BaseException) -> str:
    # str(KeyError("x")) adds quotes around the text.
    return str(error.args[0]) if isinstance(error, KeyError) and error.args else str(error)


@contextmanager
def explained() -> Iterator[None]:
    """Turn problems a person can fix into one clear line, without a traceback."""
    try:
        yield
    except (ValueError, KeyError, LookupError, FloatingPointError, OSError) as error:
        raise click.ClickException(message(error)) from None
    except ImportError as error:
        raise click.ClickException(f"This needs a package that is not installed: {error.name or error}") from None


@contextmanager
def progress(text: str) -> Iterator[Callable[..., None]]:
    """A progress bar on stderr, only when a person is watching."""
    if os.environ.get("NEUROLAB_PROGRESS"):  # the dashboard reads this and draws its own line
        def report(done: float, *_: Any) -> None:
            print(f"\x1e{done:.3f} {text}", file=sys.stderr, flush=True)

        report(0.0)
        yield report
        return
    if not sys.stderr.isatty():
        yield lambda *_: None
        return
    from rich.console import Console
    from rich.progress import BarColumn, Progress, TextColumn, TimeRemainingColumn

    with Progress(TextColumn("{task.description}"), BarColumn(width=32, complete_style=ink.ACCENT), TimeRemainingColumn(),
                  console=Console(stderr=True), transient=True) as bar:
        task = bar.add_task(text, total=1.0)
        yield lambda done, *_: bar.update(task, completed=done)


def screen() -> Any:
    from rich.console import Console

    return Console(highlight=False)


def results_folder(ctx: click.Context) -> Path:
    return ctx.obj["workspace"] / "results"


def short(path: Path) -> str:
    """A path the way a person would type it from here."""
    path = Path(path)
    for base, prefix in ((Path.cwd(), ""), (Path.home(), "~/")):
        try:
            return prefix + str(path.relative_to(base))
        except ValueError:
            continue
    return str(path)


def in_studio() -> bool:
    """True when NeuroLab Studio started this command. It then shows runs and pages in its own window."""
    return bool(os.environ.get("NEUROLAB_STUDIO"))


def mark(what: str, text: Any) -> None:
    """Tell the Studio something that is not for people to read."""
    print(f"\x1e{what} {text}", file=sys.stderr, flush=True)


def open_page(path: Path) -> bool:
    """Show a local page in the browser. False when there is no browser to show it in."""
    if in_studio():
        mark("SHOW", path.resolve())
        return True
    try:
        return webbrowser.open(path.resolve().as_uri())
    except webbrowser.Error:
        return False


def show_page(console: Any, path: Path) -> None:
    if not open_page(path):
        console.print(f"No browser could be opened. The page is here: {short(path)}", highlight=False, markup=False)


def find_result(ctx: click.Context, text: str, data: bool = True) -> Any:
    """What TEXT names: the path of a recording, or a saved run by its number, its name or 'last'.

    With DATA, runs that hold spikes or signals go before those that hold only an answer.
    """
    from ..engine.runs import find_run

    path = Path(text).expanduser()
    if not path.is_file() and not (path / "run.json").is_file():
        asked = ctx.obj["workspace"] / text
        if asked.is_file():
            path = asked
        elif (shared := shared_data(text)) is not None:
            return shared
        elif path.suffix and not text.isdigit() and "/" in text:
            raise click.ClickException(f"There is no file at {text}")
        else:
            return find_run(results_folder(ctx), text, data)
    return path if path.is_file() else find_run(results_folder(ctx), str(path))


def shared_data(text: str) -> Optional[Path]:
    """The recording that an open data set holds: ``eeg-rest`` or ``eeg-rest/eyes-open``. Nothing if TEXT is no data set."""
    from ..engine.files import opendata

    name, _, file = text.strip("/").partition("/")
    if name.lower() not in opendata.DATASETS:
        return None
    try:
        data = opendata.need(name)
    except LookupError as error:
        raise click.ClickException(str(error)) from None
    if data.parts:
        return data.path()
    files = [f.name for f in data.files if f.name.endswith(".edf")]
    if not files:
        raise click.ClickException(f"'{name}' holds no recording. It is used by: {data.use}")
    picked = [f for f in files if f.startswith(file)] if file else files[:1]
    if not picked:
        raise click.ClickException(f"'{name}' has no part called '{file}'. It has: {', '.join(f'{name}/{Path(f).stem}' for f in files)}")
    return data.path(picked[0])


def shared_sweep(text: str, sweep: str) -> str:
    """The sweeps that a part such as ``human-neuron/noise`` stands for, unless --sweep says otherwise."""
    from ..engine.files import opendata

    name, _, part = text.strip("/").partition("/")
    data = opendata.DATASETS.get(name.lower())
    if data is None or not data.parts or sweep or Path(text).is_file():
        return sweep
    parts = dict(data.parts)
    if part and part not in parts:
        raise click.ClickException(f"'{name}' has no part called '{part}'. It has: {', '.join(f'{name}/{p}' for p in parts)}")
    return parts[part] if part else data.parts[0][1]


def reads(ctx: click.Context, what: Any, kind: str = "") -> None:
    """Note what this command reads: a file, a saved run, or the name of a practice recording. ``keep`` writes it into the
    result, with a fingerprint, so that the result can always say what it was made from."""
    from ..engine.files import opendata
    from ..engine.history import Source
    from ..engine.runs import Run

    if isinstance(what, str):
        sources = [Source("practice", what.lower())]
    elif isinstance(what, Run):
        sources = [Source.of_run(what)] if (what.folder / "recording.npz").is_file() else []
    else:
        shared = Path(what).resolve().is_relative_to(opendata.folder().resolve())
        sources = [Source.of_file(what, ctx.obj["workspace"], kind or ("data" if shared else "file"), f"{Path(what).parent.name}/{Path(what).name}" if shared else "")]
    ctx.obj.setdefault("inputs", []).extend(sources)


def load_result(ctx: click.Context, text: str, data: bool = True, **reading: Any) -> Any:
    """The recording inside a saved run or a file. For DATA, see ``find_result``."""
    from ..engine.files import opendata
    from ..engine.files.importer import open_recording
    from ..engine.files.practice import is_practice, practice

    if is_practice(text):
        reads(ctx, text)
        return practice(text)
    found = find_result(ctx, text, data)
    whole = opendata.DATASETS.get(text.strip().lower())
    joined = whole is not None and whole.one and isinstance(found, Path) and found.parent == whole.folder
    for one in [whole.path(f.name) for f in whole.files] if joined and whole is not None else [found]:
        reads(ctx, one)
    if whole is not None and whole.one and isinstance(found, Path) and found.parent == whole.folder:
        return opendata.joined(whole.name)
    if isinstance(found, Path):
        _from_the_project(ctx, text, found)
        reading["sweep"] = shared_sweep(text, reading.get("sweep") or "")
        rec = open_recording(found, **reading)
        if found.parent.parent == opendata.folder():
            rec.name = text
        return rec
    if text != found.folder.name:
        # Tomorrow "last" or a part of a name can mean another run, so the command that is kept names this one.
        ctx.obj.setdefault("meant", {})[text] = found.folder.name
    if data and find_result(ctx, text, False).folder != found.folder:
        click.secho(f"The newest one that holds spikes or signals is: {found.title}", err=True, dim=True)
    rec = found.load()
    rec.name = found.title
    return rec


def _from_the_project(ctx: click.Context, text: str, file: Path) -> None:
    """A path that was typed in another folder is kept as it is called from the folder of the project."""
    home, file = Path(ctx.obj["workspace"]).resolve(), Path(file).resolve()
    if file.is_relative_to(home) and (home / Path(text).expanduser()).resolve() != file:
        ctx.obj.setdefault("meant", {})[text] = file.relative_to(home).as_posix()


# Whether and where an answer is shown or kept does not change it.
ASIDE = {"save", "report", "as_json", "title", "check", "browser", "output", "explore", "force"}


def complete(ctx: click.Context, command: str) -> str:
    """The command with every setting that was given, so that it makes the same result again.

    A command writes down its own sentence. What is missing there, such as how to read the file, is added here, and
    names with spaces get their quotes."""
    from click.core import ParameterSource

    path, here = [], ctx
    while here.parent is not None:
        path, here = [here.info_name or "", *path], here.parent
    head = " ".join(["lab", *path])
    if not command.startswith(head + " "):
        return command
    command = command[len(head):]                                  # the name of the command may be the name of a file as well
    meant = {k: str(v) for k, v in ctx.obj.get("meant", {}).items()}
    given: List[Tuple[Any, Any]] = [(p, ctx.params.get(p.name)) for p in ctx.command.params if p.name in ctx.params and p.name not in ASIDE]
    for value in [str(v) for _, many in given for v in (many if isinstance(many, tuple) else (many,)) if isinstance(v, (str, Path))] + list(meant):
        if value and (said := shlex.quote(meant.get(value, value))) != value:
            command = re.sub(rf"(?<!\S){re.escape(value)}(?!\S)", lambda _, said=said: said, command, count=1)
    try:
        words = shlex.split(command)
    except ValueError:
        return head + command
    for p, value in given:
        if not isinstance(p, click.Option) or ctx.get_parameter_source(p.name or "") != ParameterSource.COMMANDLINE or value == p.default:
            continue
        if any(w == o or w.startswith(f"{o}=") for w in words for o in (*p.opts, *p.secondary_opts)):
            continue
        flag = max(p.opts, key=len)
        if isinstance(value, bool):
            command += f" {flag}" if value else f" {max(p.secondary_opts, key=len)}" if p.secondary_opts else ""
            continue
        for one in value if p.multiple else (value,):
            if isinstance(one, (str, int, float, Path)):
                command += f" {flag} " + (f"{one:.12g}" if isinstance(one, float) else shlex.quote(str(one)))
    return head + command


def program_or_result(ctx: click.Context, text: str) -> Any:
    """What to translate: a program in Neuro, a network file, or a run."""
    path = Path(text).expanduser()
    if path.suffix == ".neuro" and path.is_file():
        from ..engine.language.neuro import compile_file

        return compile_file(path)
    return load_result(ctx, text)


def the_model(rec: Any) -> Any:
    """In a fit, the neuron to compare with others is the fitted one, not the recording beside it."""
    if rec.meta.get("kind") != "fit":
        return rec
    model = rec.single(1)
    model.name, model.meta = f"{rec.name}: the model", {}
    return model


def print_json(value: Any) -> None:
    from ..engine.recording import plain

    click.echo(json.dumps(plain(value), indent=2, ensure_ascii=False))


def keep(ctx: click.Context, console: Any, rec: Any, *, title: str = "", checks: Any = None, extra: Any = None,
         report: bool = False, quiet: bool = False) -> Any:
    """Save a run and say where it is."""
    from ..engine.history import SLOW, rows_of
    from ..engine.runs import save_run

    if rec.meta.get("command"):
        rec.meta["command"] = complete(ctx, rec.meta["command"])
    sources = ctx.obj.get("inputs", [])
    if any(s.stamp[0] > SLOW for s in sources):
        with progress("Taking the fingerprint of the recording, which takes a moment for a large one") as tell:
            inputs = rows_of(sources, tell)
    else:
        inputs = rows_of(sources)
    run = save_run(rec, results_folder(ctx), title=title, checks=checks, extra={"inputs": inputs, **(extra or {})})
    if in_studio():
        mark("SAVED", run.folder)
        from ..engine import stage

        stage.send(rec)
    elif not quiet:
        console.print()
        line = f"Saved in {short(run.folder)}"
        console.print(line, style="grey58", markup=False, soft_wrap=True)
        if not report:
            console.print("See it in the browser with: lab show last --report", style="grey58", markup=False)
    if report and not in_studio():
        show_page(console, run.report)
    return run


# -- commands -----------------------------------------------------------------------


@click.command()
@click.argument("model")
@click.argument("preset", required=False, default="")
@click.option("-p", "--param", "params", multiple=True, type=Typed("name=value", "read_setting"),
              help="Change a parameter, such as -p I=300. Repeat it for more.")
@click.option("--sweep", type=Typed("name=from:to:count", "read_sweep"),
              help="Try many values at once: I=0:500:11, or I=100,200,400.")
@click.option("-t", "--time", "duration", type=TIME, help="How long to simulate: 500 (ms) or 2s.")
@click.option("--seed", type=int, default=1, show_default=True, help="Starts the random numbers. Same seed, same result.")
@click.option("--dt", type=click.FloatRange(min=0, min_open=True), help="Time step in ms. Smaller is slower and finer.")
@click.option("--stimulus", type=click.Choice(["step", "ramp", "pulses", "sine", "noise"]), default="step",
              show_default=True, help="Shape of the current given to a single neuron.")
@click.option("--start", type=TIME, default=0.0, help="When the stimulus starts.")
@click.option("--stop", type=TIME, help="When the stimulus stops.")
@click.option("--frequency", type=click.FloatRange(min=0, min_open=True), default=8.0, help="Pulses or sine waves per second.")
@click.option("--width", type=TIME, default=5.0, help="Length of one pulse.")
@click.option("--noise", type=click.FloatRange(min=0), default=0.0, help="Random current, as its spread over 1 ms.")
@click.option("--inject", type=FILE, help="Drive the neuron with the current from a recording.")
@click.option("--poke", "pokes", multiple=True, type=Typed("region@from-to", "read_poke"),
              help="Brain: extra input to a region, such as 'left precentral@1000-1200'.")
@click.option("--silence", multiple=True, help="Brain: switch a region off.")
@click.option("--overexcite", multiple=True, help="Brain: push a region towards a seizure.")
@click.option("--split", is_flag=True, help="Brain: cut the connections between the two halves.")
@click.option("--wiring", type=FILE, help="Brain: use your own 76 x 76 connection matrix (.csv or .npy).")
@click.option("--check/--no-check", default=None, help="Repeat with a finer time step to see if the result holds. "
              "On by default for single neurons, except hh.")
@click.option("--save/--no-save", default=True, help="Keep the run in results/.", show_default=True)
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.option("--title", default="", help="A name for the saved run.")
@click.option("--json", "as_json", is_flag=True, help="Print the measurements as JSON.")
@click.pass_context
def sim(ctx, model, preset, params, sweep, duration, seed, dt, stimulus, start, stop, frequency, width, noise, inject,
        pokes, silence, overexcite, split, wiring, check, save, report, title, as_json):
    """Simulate a neuron, a network or a whole brain.

    \b
    lab sim izhikevich chattering
    lab sim lif -p I=300 --time 1s
    lab sim adex adapting --sweep I=300:900:7
    lab sim hh --stimulus ramp -p I=30
    lab sim network slow-waves
    lab sim brain rest --silence "left lateral occipital"
    lab sim decision -p evidence_left.rate=60
    lab sim my-cell

    MODEL is a name from `lab models`, or a file of your own. Make one with
    `lab new cell` or `lab new network`.
    """
    from ..core import actions
    from ..engine.analysis.measure import measure
    from ..engine.neurons.simulate import Stimulus
    from ..views.present import show_recording

    console = screen()
    with explained():
        names = [name for name, _ in params]
        twice = next((n for n in names if names.count(n) > 1), None)
        if twice:
            raise ValueError(f"'{twice}' is set twice")
        ask = actions.Request(
            model, preset, dict(params), sweep, duration, seed, dt,
            Stimulus(stimulus, start, stop, frequency, width, noise), inject, pokes, silence, overexcite, split, wiring,
            ctx.obj["workspace"])
        kind = ask.kind
        for file in (kind.file if kind.file and Path(kind.file).resolve().is_relative_to(Path(ctx.obj["workspace"]).resolve()) else None, inject, wiring):
            if file:
                reads(ctx, file, "file" if file is inject else "program")
        with progress(f"Simulating {kind.name.lower()}") as tick:
            rec = actions.run_request(ask, tick)
        checks = None
        if check or (check is None and kind.quick and rec.units <= 50):
            with progress("Checking the result"):
                checks = actions.checks_for(rec)
        numbers = measure(rec)
        if as_json:
            run = keep(ctx, console, rec, title=title, checks=checks, report=report, quiet=True) if save else None
            print_json({"title": rec.name, "command": rec.meta.get("command"), "folder": str(run.folder) if run else None,
                        "numbers": numbers, "checks": as_rows(checks)})
            return
        show_recording(console, rec, numbers=numbers, checks=checks)
        if checks is None:
            console.print("\nNot checked yet. Add --check to repeat it with a finer time step.", style="grey58", markup=False)
        if save:
            keep(ctx, console, rec, title=title, checks=checks, report=report)


def as_rows(checks: Any) -> Any:
    return None if checks is None else [c.row for c in checks]


READING = [
    click.option("--kind", type=click.Choice(["auto", "spikes", "voltage"]), default="auto", help="What the file holds."),
    click.option("--time-unit", type=click.Choice(["s", "ms", "us"]), default=None, help="Unit of the time values."),
    click.option("--rate", type=click.FloatRange(min=0, min_open=True), help="Samples per second, if the file has no time."),
    click.option("--threshold", type=float, help="Spike threshold in mV, instead of the automatic one."),
    click.option("--var", "variable", default="", help="Which column or variable to read."),
    click.option("--sweep", default="", metavar="N|all", help="Which sweep to read, when the file has several."),
]


def reading_options(command: Callable) -> Callable:
    for option in reversed(READING):
        command = option(command)
    return command


@click.command(name="open")
@click.argument("file", type=click.Path(path_type=Path))
@reading_options
@click.option("--reader", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Use this reader of your own, a Python file, and remember that you trust it.")
@click.option("--save", is_flag=True, help="Keep it in results/, next to your simulations.")
@click.option("--report", is_flag=True, help="Save it and open the interactive report in the browser.")
@click.option("--json", "as_json", is_flag=True, help="Print the measurements as JSON.")
@click.pass_context
def open_cmd(ctx, file, kind, time_unit, rate, threshold, variable, sweep, reader, save, report, as_json):
    """Open a recording and see what is in it.

    \b
    lab open cell1.abf
    lab open spikes.csv --time-unit s
    lab open voltage.npy --rate 20000
    lab open cell1.abf --sweep all
    lab open eeg-rest                 an open data set (lab data)

    Reads CSV and text tables, NumPy, MATLAB, and every format Neo knows (ABF,
    NWB, Spike2, Blackrock, Plexon and more). It says what it had to guess.
    Another kind of file needs a reader of your own: lab new reader NAME
    """
    from ..core import actions
    from ..engine.analysis.measure import measure
    from ..engine.analysis.trust import check_data
    from ..views.present import show_recording

    console = screen()
    with explained():
        from ..core.packs import trust
        from ..engine.files.importer import open_recording
        from ..engine.files.practice import is_practice, practice

        if reader:
            trust(reader)
        ours = is_practice(file) and not file.expanduser().is_file()
        path = file if ours or file.expanduser().is_file() else shared_data(str(file)) or locate(ctx, file)
        reads(ctx, str(file) if ours else path)
        if not ours:
            _from_the_project(ctx, str(file), path)
        with progress(f"Reading {path.name}"):
            rec = practice(str(file)) if ours else open_recording(path, kind=kind, time_unit=time_unit or "", rate=rate, threshold=threshold, variable=variable,
                                 sweep=shared_sweep(str(file), sweep), reader=str(reader or ""))
            if not ours and shared_data(str(file)) == path:
                rec.name = str(file)
        numbers, checks = measure(rec), check_data(rec)
        if as_json:
            print_json({"file": path.name, "numbers": numbers, "checks": as_rows(checks), "notes": rec.meta.get("notes")})
            return
        show_recording(console, rec, numbers=numbers, checks=checks, notes=rec.meta.get("notes") or [])
        if save or report:
            rec.meta["command"] = f"lab open {file}"
            if reader:
                reads(ctx, reader, "program")
            keep(ctx, console, rec, checks=checks, report=report, extra={"notes": rec.meta.get("notes") or []})
        else:
            console.print()
            name = str(file) if ours or rec.name == str(file) else shlex.quote(short(path))
            console.print("Next: " + "   ".join([*actions.what_next(rec, name), f"lab open {name} --report"]),
                          style="grey58", markup=False, soft_wrap=True)


@click.command(name="example")
@click.option("--force", is_flag=True, help="Make it again if it exists.")
@click.pass_context
def example_cmd(ctx, force):
    """Make an example recording, to try things before you have your own."""
    from ..engine.files.example import ABOUT, NAME, write_example

    console, path = screen(), ctx.obj["workspace"] / "data" / NAME
    with explained():
        if force or not path.exists():
            write_example(path)
            console.print(f"Made {short(path)}", markup=False)
        else:
            console.print(f"{short(path)} is there already. Add --force to make it again.", markup=False)
    console.print(ABOUT, style="grey58", markup=False)
    console.print()
    console.print(f"Next: lab open {short(path)}   lab fit {short(path)}", style="grey58", markup=False, soft_wrap=True)


def locate(ctx: click.Context, file: Path) -> Path:
    from ..core.workspace import locate_file

    found = locate_file(str(file), ctx.obj["workspace"])
    if not found:
        raise click.ClickException(f"There is no file called {file} here or in the workspace.")
    return found


@click.command()
@click.argument("recording")
@click.option("-m", "--model", default="adex", show_default=True, help="Which model to fit: adex, lif, izhikevich or hh.")
@click.option("--neuron", type=click.IntRange(min=0), default=0, help="Which neuron to fit, counting from 0.")
@click.option("--effort", type=click.FloatRange(0.2, 10), default=1.0, show_default=True, help="Search longer (2) or shorter (0.5).")
@click.option("--seed", type=int, default=1, show_default=True)
@reading_options
@click.option("--save/--no-save", default=True, show_default=True, help="Keep the fit in results/.")
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.option("--json", "as_json", is_flag=True, help="Print the fit as JSON.")
@click.pass_context
def fit(ctx, recording, model, neuron, effort, seed, kind, time_unit, rate, threshold, variable, sweep, save, report, as_json):
    """Find the model neuron that behaves like a recorded one.

    \b
    lab fit cell1.abf
    lab fit cell1.csv --model lif
    lab fit last --model izhikevich

    RECORDING is a file or a saved run. With voltage and current, the last 30%
    is kept back and used as an exam, so the score is honest. With spike times
    alone, many neurons can explain the data, and it says so.
    """
    from ..core import actions
    from ..engine.analysis.fit import fit as fit_model
    from ..views.present import heading, picture, sentences, table

    console = screen()
    with explained():
        rec = load_result(ctx, recording, kind=kind, time_unit=time_unit or "", rate=rate, threshold=threshold,
                          variable=variable, sweep=sweep)
        name = Path(recording).name if Path(recording).suffix else rec.name
        with progress(f"Fitting {model} to {name}") as tick:
            fitted = fit_model(rec, model, unit=neuron, seed=seed, effort=effort, progress=tick)
        both, extra = actions.fit_as_run(fitted, name)
        both.meta["command"] = f"lab fit {recording} --model {fitted.model}" + (f" --neuron {neuron}" if neuron else "")
        if as_json:
            print_json({"model": fitted.model, "params": fitted.params, "scores": fitted.scores, "verdict": fitted.verdict,
                        "notes": fitted.notes})
            if save:
                keep(ctx, console, both, extra=extra, report=report, quiet=True)
            return
        width = min(console.width, 120)
        console.print()
        console.print(heading(both.name))
        console.print()
        for part in picture(both, width, 10):
            console.print(part)
        console.print()
        console.print(fitted.verdict, style="bold", markup=False)
        if fitted.notes:
            console.print(sentences(fitted.notes))
        console.print()
        console.print(table(["", "value", "unit", ""], extra["fit"]["params"], (1,)))
        console.print()
        console.print("Use this neuron:", style="grey58")
        console.print(actions.use_fit_command(fitted), markup=False, soft_wrap=True)
        if save:
            keep(ctx, console, both, extra=extra, report=report)
            console.print("Spikes can be right while a value is not. See which values your data pins down with: lab check last",
                          style="grey58", markup=False, soft_wrap=True)


@click.command()
@click.argument("result", required=False)
@reading_options
@click.option("--json", "as_json", is_flag=True, help="Print the checks as JSON.")
@click.pass_context
def check(ctx, result, kind, time_unit, rate, threshold, variable, sweep, as_json):
    """Find out whether a result can be trusted.

    \b
    lab check              does the engine agree with known theory?
    lab check last         does a run survive a finer time step and other seeds?
                           for a fit: which values does the recording pin down?
    lab check cell1.abf    is this recording clean enough to use?

    The answer is kept with the run and in its report. Exits with code 1 when
    something fails, so scripts can rely on it.
    """
    from ..core import actions
    from ..engine.analysis.trust import verify
    from ..views.present import checks_text, heading

    console = screen()
    with explained():
        if result:
            rec = load_result(ctx, result, kind=kind, time_unit=time_unit or "", rate=rate, threshold=threshold,
                              variable=variable, sweep=sweep)
            with progress(f"Checking {rec.name}") as tick:
                found = actions.checks_for(rec, tick)
            title, run = rec.name, find_result(ctx, result)
            if not isinstance(run, Path):
                run.keep_checks(found)
        else:
            title, found = "The engine against known theory", []
            if not as_json:
                console.print()
                console.print(heading(title, "about 20 seconds"))
                console.print()
            for one in verify():
                found.append(one)
                if not as_json:
                    console.print(checks_text([one]))
        if as_json:
            print_json(as_rows(found))
        elif result:
            console.print()
            console.print(heading(title))
            console.print()
            console.print(checks_text(found))
        failed = sum(c.mark == "fail" for c in found)
        warned = sum(c.mark == "warn" for c in found)
        if not as_json:
            console.print()
            console.print("Everything agrees." if not failed + warned else
                          f"{failed} failed, {warned} to look at." if failed else f"{warned} to look at.", style="bold")
        ctx.exit(1 if failed else 0)


@click.command()
@click.argument("text", required=False, default="")
@click.option("-n", "--number", default=20, show_default=True, help="How many to show.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def results(ctx, text, number, as_json):
    """List your saved runs, newest first. TEXT filters by name."""
    from ..engine.runs import list_runs
    from ..views.present import heading, runs_table

    console = screen()
    runs = list_runs(results_folder(ctx))
    rows = [(k, r) for k, r in enumerate(runs, 1) if text.lower() in (r.title + " " + r.folder.name).lower()]
    if as_json:
        print_json([{"number": k, "folder": str(r.folder), **{f: r.info.get(f) for f in ("title", "when", "command", "summary")}}
                    for k, r in rows[:number]])
        return
    if not rows:
        console.print("No saved runs" + (f" match '{text}'." if text else " yet. Make one with: lab sim izhikevich chattering"),
                      markup=False)
        return
    console.print()
    console.print(heading("Saved runs", short(results_folder(ctx))))
    console.print()
    # Numbers stay those of the full list, because the other commands use them.
    if text:
        for k, run in rows[:number]:
            console.print(runs_table([run], k))
    else:
        console.print(runs_table([r for _, r in rows[:number]]))
    if len(rows) > number:
        console.print(f"\n{len(rows) - number} more. See them with -n {len(rows)}.", style="grey58")
    console.print("\nlab show 1   lab repeat 1   lab compare 1 2   lab check 1", style="grey58")


@click.command()
@click.argument("run", default="last")
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.option("--json", "as_json", is_flag=True, help="Print everything known about the run.")
@click.pass_context
def show(ctx, run, report, as_json):
    """Look at a saved run again. RUN is its number, its name, or last."""
    from ..engine.runs import find_run
    from ..views.present import show_recording

    console = screen()
    with explained():
        found = find_run(results_folder(ctx), run)
        if as_json:
            print_json({"folder": str(found.folder), **found.info})
            return
        if report:
            if not found.report.is_file():
                from ..views.report import write_report

                write_report(found.report, found.load(), found.info)
            show_page(console, found.report)
            return
        show_recording(console, found.load(), title=found.title, checks=found.info.get("checks") or None)
        info = found.info
        made = info.get("made_with") or {}
        console.print()
        if info.get("command"):
            console.print(f"Made with: {info['command']}", style="grey58", markup=False, soft_wrap=True)
        console.print(f"{info.get('when', '')}, NeuroLab {made.get('neurolab', '?')}, numpy {made.get('numpy', '?')}, "
                      f"in {short(found.folder)}", style="grey58", markup=False, soft_wrap=True)


@click.command()
@click.argument("run", default="last")
@click.option("-p", "--param", "params", multiple=True, type=Typed("name=value", "read_setting"),
              help="Repeat it with one thing changed, such as -p I=350.")
@click.option("--seed", type=int, help="Repeat it with other random numbers.")
@click.option("-t", "--time", "duration", type=TIME, help="Repeat it for longer or shorter.")
@click.option("--dt", type=click.FloatRange(min=0, min_open=True), help="Repeat it with another time step.")
@click.option("--save/--no-save", default=None, help="Keep the new run. On when something is changed.")
@click.pass_context
def repeat(ctx, run, params, seed, duration, dt, save):
    """Run a saved simulation again, exactly or with one thing changed.

    \b
    lab repeat last            is it still the same, to the last digit?
    lab repeat 3 -p I=350      the same run with a stronger current
    """
    from ..engine.runs import compare as compare_runs, find_run, rerun
    from ..engine.analysis.trust import identical
    from ..views.present import comparison_table, heading

    console = screen()
    with explained():
        found = find_run(results_folder(ctx), run)
        reads(ctx, found)
        old = found.load()
        changes = {k: v for k, v in (("seed", seed), ("duration", duration), ("dt", dt)) if v is not None}
        if params:
            changes["params"] = dict(params)
            unknown = [k for k, _ in params if k not in (old.meta.get("params") or {})]
            if unknown and old.meta.get("kind") != "circuit":  # a network explains its own numbers
                raise ValueError(f"This run has no parameter '{unknown[0]}'. It has: {', '.join(old.meta.get('params') or {})}")
        with progress(f"Repeating {found.title}"):
            new = rerun(old, **changes)
        console.print()
        if not changes:
            same = identical(new, old)
            console.print(heading(found.title))
            console.print()
            if same:
                console.print(f"[bold {ink.GOOD}]✓[/] Exactly the same result, to the last digit.")
            else:
                console.print(f"[bold {ink.BAD}]✗[/] The result is different now. The run was made with "
                              + ", ".join(f"{k} {v}" for k, v in (found.info.get("made_with") or {}).items()) + ".")
                console.print(comparison_table(compare_runs(old, new), "saved", "now"))
        else:
            said = [f"{k} = {v:g}" for k, v in dict(params).items()] + [f"{k} = {v:g}" for k, v in changes.items() if k != "params"]
            new.name = f"{found.title}, {', '.join(said)}"
            new.meta.pop("command", None)
            new.meta["command"] = f"lab repeat {found.folder.name} " + " ".join(
                [f"-p {k}={v:g}" for k, v in params] + [f"--{'time' if k == 'duration' else k} {v:g}" for k, v in changes.items() if k != "params"])
            console.print(heading(found.title, "changed: " + ", ".join(said)))
            console.print()
            console.print(comparison_table(compare_runs(old, new), "before", "after"))
        if save or (save is None and changes):
            keep(ctx, console, new)
        if not changes and not same:
            ctx.exit(1)


@click.command()
@click.argument("first")
@click.argument("second")
@reading_options
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def compare(ctx, first, second, kind, time_unit, rate, threshold, variable, sweep, as_json):
    """Put two results side by side: runs, recordings, or one of each.

    \b
    lab compare 1 2
    lab compare cell1.abf last

    It works across simulators too. In a Brian 2, NEURON, Nengo or snnTorch
    script, neurolab.save(...) puts the result in the same list.
    """
    from ..engine.runs import compare as compare_runs
    from ..views.present import comparison_table, heading, picture, same_part

    console = screen()
    with explained():
        options = dict(kind=kind, time_unit=time_unit or "", rate=rate, threshold=threshold, variable=variable, sweep=sweep)
        a, b = (the_model(load_result(ctx, text, **options)) for text in (first, second))
        rows = compare_runs(a, b)
        if as_json:
            print_json({"a": a.name, "b": b.name, "rows": rows})
            return
        width = min(console.width, 120)
        part = same_part(a, b, width)
        for letter, rec in (("A", a), ("B", b)):
            console.print()
            console.print(heading(f"{letter}  {rec.name}"))
            for row in picture(rec, width, 5, part):
                console.print(row)
        console.print()
        console.print(comparison_table(rows, "A", "B") if rows else "These two have nothing in common to compare.")


@click.command()
@click.argument("result")
@click.argument("output", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--signals", is_flag=True, help="Write the voltage and current instead of the spikes.")
@click.option("--to", "goal", default="", help="A language or simulator, where the ending does not say it: python, brian2, neuron, nest.")
@click.option("--check/--no-check", default=True, help="Put NeuroLab's own spikes into the program, so that it compares itself.")
@click.option("--force", is_flag=True, help="Replace the file if it exists.")
@reading_options
@click.pass_context
def export(ctx, result, output, signals, goal, check, force, kind, time_unit, rate, threshold, variable, sweep):
    """Take a result elsewhere: a table, a figure, or the model as a program.

    \b
    lab export last spikes.csv
    lab export cell1.abf trace.csv --signals
    lab export last figure.svg        every chart, as vectors
    lab export last model.py          the same neuron or network, for Brian 2
    lab export last model.rs          as one program: .rs .c .cs .jl .m .go .js
    lab export last model.py --to nest    or neuron, brian2, python
    lab export last model.ode         one neuron, for XPPAUT
    lab export mine.neuro model.rs    a program in Neuro, without a run
    lab export last how.sh            the steps that made it, to run again
    """
    from ..engine.files import export as exporter
    from ..engine.translate import anywhere

    console = screen()
    with explained():
        if output.exists() and not force:
            raise ValueError(f"{output} already exists. Choose another name, or add --force to replace it.")
        ending = output.suffix.lower()
        if goal or ending in anywhere.ENDINGS:
            written = anywhere.write(program_or_result(ctx, result), goal or ending, name=output.stem if result.endswith(".neuro") else "", check=check, stem=output.stem)
            if output.suffix != written.target.ending:
                raise ValueError(f"A file for {written.target.name} ends in {written.target.ending}.")
            output.write_text(written.text, encoding="utf-8")
            _exported(ctx, output, f"--to {goal}" if goal else "")
            console.print(f"Wrote {short(output)}: the model for {written.target.name}.", markup=False, soft_wrap=True)
            console.print(f"Needs    {written.needs}", markup=False, soft_wrap=True)
            console.print("Run it   " + "\n         ".join(line.replace(written.file, output.name) for line in written.run), markup=False, soft_wrap=True)
            console.print(f"Checks   {written.check}", markup=False, soft_wrap=True)
            return
        if ending == ".sh":
            from ..engine.history import Family, as_script

            family, run = Family(ctx.obj["workspace"]), find_result(ctx, result, False)
            if isinstance(run, Path):
                raise ValueError("The steps are written for a kept result, such as: lab export last how.sh")
            output.write_text(as_script(family, family.way(f"results/{run.folder.name}"), run.title), encoding="utf-8")
            console.print(f"Wrote {short(output)}: every step that made it, to keep with your data or to run again", markup=False, soft_wrap=True)
            return
        if ending not in (".csv", ".npz", ".svg"):
            raise ValueError("The new file should end in .csv (a table), .svg (a figure), .npz (NumPy), .sh (the steps that made it), or in the ending of a language: "
                             + " ".join(anywhere.ENDINGS) + ".")
        rec = load_result(ctx, result, data=signals, kind=kind, time_unit=time_unit or "", rate=rate, threshold=threshold,
                          variable=variable, sweep=sweep)
        if ending == ".svg":
            from ..engine.analysis.panels import of_recording
            from ..views.figure import write_svg

            output.write_text(write_svg(of_recording(rec)), encoding="utf-8")
            said = "a figure, 180 mm wide. Inkscape, Illustrator and browsers open it"
        elif ending == ".npz":
            rec.save(output)
            said = "everything in the recording"
        elif rec.meta.get("kind") == "analysis" and not rec.units:
            said = f"{exporter.write_figures(rec, output):,} numbers, every point of every chart"
        elif signals:
            said = f"{exporter.write_signals(rec, output):,} samples"
        else:
            if not rec.spike_times.size and rec.traces:
                raise ValueError("There are no spikes in it. Add --signals to export the voltage instead.")
            said = f"{exporter.write_spikes(rec, output):,} spikes"
        _exported(ctx, output, "--signals" if signals else "")
        console.print(f"Wrote {short(output)}: {said}", markup=False, soft_wrap=True)


def _exported(ctx: click.Context, output: Path, more: str = "") -> None:
    """Write it down with the result, so that a figure or a table can be traced back to it."""
    from ..engine.runs import find_run

    for source in [s for s in ctx.obj.get("inputs", []) if s.kind == "run"][:1]:
        find_run(results_folder(ctx), str(ctx.obj["workspace"] / source.path)).keep_export(output, ctx.obj["workspace"], more)


@click.command("import")
@click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("output", required=False, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--print", "only_show", is_flag=True, help="Print the program instead of writing it.")
@click.option("--force", is_flag=True, help="Replace the program if it exists.")
@click.pass_context
def import_cmd(ctx, file, output, only_show, force):
    """Open a model from another tool: it becomes a program in Neuro.

    \b
    lab import channel_cell.nml       NeuroML 2, also with files that it includes
    lab import LEMS_net.xml           the LEMS file that runs one
    lab import fhn.ode                XPPAUT
    lab import fhn.ode --print        only look

    The program goes to models/ of your workspace. Run it with lab sim NAME, or open it in the Station.
    """
    from ..engine.translate.incoming import arrive

    console, workspace = screen(), ctx.obj["workspace"]
    with explained():
        made = arrive(file)
        if only_show:
            click.echo(made.text, nl=False)
            return
        target = output or workspace / "models" / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', file.stem).strip('_') or 'model'}.neuro"
        if target.suffix != ".neuro":
            raise ValueError("The program should end in .neuro.")
        if target.exists() and not force:
            raise ValueError(f"{short(target)} already exists. Choose another name, or add --force to replace it.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(made.text, encoding="utf-8")
        console.print(f"Wrote {short(target)}: the {made.source} model as a program in Neuro.", markup=False, soft_wrap=True)
        for note in made.notes:
            console.print(f"- {note}", markup=False, soft_wrap=True)
        name = target.stem if target.parent == workspace / "models" else short(target)
        console.print(f"Run it   lab sim {name}\nSee it   lab studio", markup=False, soft_wrap=True)


@click.command()
@click.argument("name", required=False)
@click.option("--equations", is_flag=True, help="Print the model as a file that you can copy and change.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def models(ctx, name, equations, as_json):
    """List what can be simulated, with presets and parameters.

    \b
    lab models                    everything, with your own files
    lab models adex               presets, parameters and usual ranges
    lab models adex --equations   the same model as a text file
    """
    from rich.text import Text

    from ..core import actions
    from ..views.present import heading, table

    console, workspace = screen(), ctx.obj["workspace"]
    with explained():
        kinds = [actions.find_kind(name, workspace)] if name else actions.catalogue(workspace)
        if equations:
            if not name:
                raise ValueError("Say which model, such as: lab models adex --equations")
            click.echo(actions.source_of(kinds[0]).rstrip())
            return
        if as_json:
            print_json([{"id": k.id, "name": k.name, "sort": k.sort, "summary": k.summary, "reference": k.reference,
                         "presets": [{"name": p.name, "about": p.blurb} for p in k.presets],
                         "params": [{"name": p.name, "default": p.default, "low": p.low, "high": p.high, "unit": p.unit,
                                     "about": p.help} for p in k.params] or
                                   [{"name": n, "default": v} for n, v in (k.numbers().items() if name else ())]} for k in kinds])
            return
        console.print()
        if not name:
            for title, note, some in actions.shelves(kinds):
                console.print(heading(title, note))
                rows = []
                for k in some:
                    about = Text(k.summary)
                    if k.presets:
                        about.append("\n" + "  ".join(p.name for p in k.presets), style=ink.ACCENT)
                    rows.append([Text(k.id, style="bold"), about])
                console.print(table(["", ""], rows))
                console.print()
            console.print("lab models adex   its parameters         lab sim adex adapting   run it\n"
                          "lab new cell      write your own model   lab new network         connect neurons", style="grey58")
            return
        kind = kinds[0]
        console.print(heading(kind.id, kind.name if kind.name != kind.id else ""))
        console.print(f"  {kind.summary}\n", markup=False)
        if kind.sort == "circuit":
            numbers = list(kind.numbers().items())
            console.print(table(["change with -p", "now"], [[Text(n, style="bold"), v] for n, v in numbers], (1,)))
            console.print(f"\nSee the whole file with: lab models {kind.id} --equations", style="grey58", markup=False)
            if kind.reference:
                console.print(f"\n{kind.reference}", style="grey58", markup=False)
            return
        if kind.presets:
            console.print(table(["preset", ""], [[Text(p.name, style=ink.ACCENT), p.blurb] for p in kind.presets]))
            console.print()
        console.print(table(["parameter", "default", "usual range", "unit", ""], [
            [Text(p.name, style="bold"), p.default, f"{p.low:g} to {p.high:g}", p.unit, p.help] for p in kind.params], (1,)))
        if kind.id == "brain":
            from ..engine.brains.brain import regions, roles

            about = roles()
            console.print()
            console.print(table(["region", "side", "lobe", "what it is known for"], [
                [r.name, {"L": "left", "R": "right"}.get(r.side, r.side), r.lobe, about.get(r.name, "")]
                for r in regions() if r.side == "L"]))
            console.print("\nThe right half has the same regions.", style="grey58")
        console.print(f"\n{kind.reference}", style="grey58", markup=False)


COMMANDS = (sim, open_cmd, fit, check, results, show, repeat, compare, export, import_cmd, models, example_cmd)
