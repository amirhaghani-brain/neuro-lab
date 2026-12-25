"""Commands of the brain workshop: open data in, a tested brain out."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional

import click

from ..views import ink
from .science import FILE, TIME, explained, keep, print_json, progress, results_folder, screen, short, show_page


def findings(rec: Any) -> Dict[str, Any]:
    """An analysis for another program: the answer in words, the numbers behind it, and every table."""
    meta = rec.meta
    return {"name": rec.name, "summary": meta["summary"], "key": {k: {"value": v, "unit": u} for k, v, u in meta["key"]}, "notes": meta["notes"],
            "tables": {p["title"]: [dict(zip(p["columns"], row)) for row in p["rows"]] for p in meta["panels"] if p["type"] == "table"},
            "data": meta["data"], "reference": meta["reference"], "command": meta["command"]}


def _present(ctx: click.Context, console: Any, rec: Any, *, title: str = "", report: bool = False, as_json: bool = False, save: bool = True) -> Any:
    """Show an analysis, keep it, and hand back the saved run."""
    from ..engine.analysis.measure import measure
    from ..views.present import show_recording

    if as_json:
        print_json(findings(rec) if rec.meta.get("kind") == "analysis" else measure(rec))
    else:
        show_recording(console, rec)
    return keep(ctx, console, rec, title=title or rec.name, report=report, quiet=as_json) if save else None


@click.group(invoke_without_command=True)
@click.option("--wiring", type=FILE, help="Use your own 76 x 76 connection matrix (.csv or .npy).")
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), help="Write the page here instead of results/.")
@click.option("--browser/--no-browser", default=True, help="Open it in the browser.")
@click.pass_context
def brain(ctx, wiring, output, browser):
    """Explore a living 3D brain, or build one from real measurements.

    \b
    lab brain                          the plain living brain, no data needed
    lab brain build                    one with measured wiring, tested against fMRI and EEG
    lab brain build my-brain           the same from your own recipe (lab new brain my-brain)
    lab brain tune my-brain            search for the settings that match fMRI best
    lab brain learn my-brain           let the links learn from fMRI
    lab brain zoom "left precentral"   rebuild one region from copies of human neurons

    The page shows the real brain of one person (Colin 27), with a simulated
    rhythm in each of 76 regions. It works without internet.
    """
    if ctx.invoked_subcommand:
        if wiring or output:
            raise click.UsageError("--wiring and --output belong to the plain 'lab brain'. A recipe names its own wiring.")
        ctx.obj["browser"] = browser
        return
    from ..engine.brains.brain import read_connectome
    from ..views.alone import write_brain

    console = screen()
    with explained():
        path = output or results_folder(ctx) / "living-brain.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_brain(path, read_connectome(wiring) if wiring else None)
        console.print(f"The living brain is in {short(path)}", markup=False, soft_wrap=True)
        if not wiring:
            console.print("Its wiring is a sketch. For measured wiring, tested against real brains: lab brain build", style="grey58", markup=False)
        if browser:
            show_page(console, path)


def _recipe(ctx: click.Context, name: Optional[str]) -> Any:
    from ..core import actions
    from ..engine.brains import workshop

    if not name:
        return workshop.measured_brain()
    path = actions.locate(name, ctx.obj["workspace"])
    if path is None:
        raise ValueError(f"There is no recipe called '{name}'. Start one with: lab new brain {name}")
    return workshop.read_recipe(path)


def _get(console: Any, names: List[str], again: bool = False) -> None:
    """Fetch the data sets that are not here yet, and say whose they are."""
    from ..engine.files import opendata

    for name in names:
        data = opendata.find(name)
        if data.here and not again:
            continue
        console.print(f"Fetching {data.title.lower() if data.title[1:2].islower() else data.title}: {opendata.size_text(data.size)} from {data.files[0].url.split('/')[2]}", markup=False)
        console.print(f"  {data.licence}", style="grey58", markup=False)
        with progress("Downloading") as tell:
            opendata.fetch(name, again=again, progress=tell)
        console.print(f"  Kept in {short(data.folder)}", style="grey58", markup=False, soft_wrap=True)


@brain.command()
@click.argument("recipe", required=False)
@click.option("--minutes", type=click.FloatRange(1, 10), help="Simulated minutes in the scanner. The recipe says how many when you do not.")
@click.option("--seed", type=int, default=1, show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Print the numbers as JSON.")
@click.pass_context
def build(ctx, recipe, minutes, seed, as_json):
    """Build a brain from measurements and test it against real ones.

    Puts wiring from diffusion MRI into the whole-brain model, looks at it with
    a simulated fMRI scanner, and compares the result with the fMRI and the brain
    waves of real people. Then it opens the finished brain in 3D.
    Open data that is missing is fetched first.
    """
    from ..engine.brains import workshop
    from ..views.alone import write_brain

    console = screen()
    with explained():
        plan = _recipe(ctx, recipe)
        _get(console if not as_json else _quiet(), plan.needs)
        with progress("Building and scanning the brain") as tell:
            built = workshop.build(plan, minutes=minutes, seed=seed, progress=tell)
        built.result.meta["command"] = "lab brain build" + (f" {recipe}" if recipe else "")
        run = _present(ctx, console, built.result, as_json=as_json)
        page = write_brain(run.folder / "living-brain.html", built.wiring, workshop.story(built))
        if as_json:
            return
        console.print(f"The living brain with this wiring: {short(page)}", style="grey58", markup=False, soft_wrap=True)
        if ctx.obj.get("browser", True):
            show_page(console, page)


def _quiet() -> Any:
    from rich.console import Console

    return Console(stderr=True, highlight=False)


@brain.command()
@click.argument("recipe", required=False)
@click.option("--minutes", type=click.FloatRange(1, 10), default=4, show_default=True, help="Simulated minutes for each setting.")
@click.option("--seed", type=int, default=1, show_default=True)
@click.option("--write", is_flag=True, help="Put the best settings into the recipe.")
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.pass_context
def tune(ctx, recipe, minutes, seed, write, report):
    """Search for the settings that match fMRI best.

    Tries 20 combinations of coupling and bridge. They are chosen on one half of
    the pairs of regions and tested on the other half, so the score is honest.
    """
    from ..engine.brains import workshop

    console = screen()
    with explained():
        plan = _recipe(ctx, recipe)
        if write and plan.file is None:
            raise ValueError("--write needs a recipe of your own. Start one with: lab new brain my-brain")
        _get(console, plan.needs)
        with progress("Trying 20 settings") as tell:
            values, rec = workshop.tune(plan, minutes=minutes, seed=seed, progress=tell)
        rec.meta["command"] = "lab brain tune" + (f" {recipe}" if recipe else "")
        _present(ctx, console, rec, report=report)
        if write:
            text = plan.file.read_text(encoding="utf-8-sig")
            for section, numbers in values.items():
                text = workshop.with_values(text, section, numbers)
            plan.file.write_text(text, encoding="utf-8")
            console.print(f"Written into {short(plan.file)}", markup=False)


@brain.command()
@click.argument("regions", nargs=-1, required=True)
@click.option("--recipe", help="The brain to take it out of. Default: the measured one.")
@click.option("--repeats", type=click.IntRange(4, 20), default=6, show_default=True, help="How often to scan each brain.")
@click.option("--minutes", type=click.FloatRange(1, 10), default=4.0, show_default=True, help="Simulated minutes in each scan.")
@click.option("--seed", type=int, default=1, show_default=True)
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.option("--json", "as_json", is_flag=True, help="Print the findings as JSON.")
@click.pass_context
def lesion(ctx, regions, recipe, repeats, minutes, seed, report, as_json):
    """Take regions out of a brain and see what changes elsewhere.

    \b
    lab brain lesion "left thalamus"
    lab brain lesion "left insula" "left superior temporal" --repeats 10

    Scans the whole brain and the damaged one several times, and reports only
    changes that are larger than those from one scan to the next. Put each name
    in quotation marks.
    """
    from ..engine.brains import workshop

    console = screen()
    with explained():
        plan = _recipe(ctx, recipe)
        if not as_json:
            _get(console, [n for n in plan.needs if n == plan.source])
        with progress(f"Scanning two brains, {repeats} times each") as tell:
            rec = workshop.lesion(plan, regions, repeats=repeats, minutes=minutes, seed=seed, progress=tell)
        rec.meta["command"] = shlex.join(["lab", "brain", "lesion", *regions, *(["--recipe", recipe] if recipe else []), *(["--repeats", str(repeats)] if repeats != 6 else []),
                                          *(["--minutes", f"{minutes:g}"] if minutes != 4 else []), *(["--seed", str(seed)] if seed != 1 else [])])
        _present(ctx, console, rec, report=report, as_json=as_json)


@brain.command()
@click.argument("recipe", required=False)
@click.option("--rounds", type=click.IntRange(1, 20), default=6, show_default=True)
@click.option("--minutes", type=click.FloatRange(1, 10), default=4, show_default=True, help="Simulated minutes in each of four scans per round.")
@click.option("--seed", type=int, default=1, show_default=True, help="Also decides which pairs are kept for the test.")
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), help="Where the learned wiring goes. Default: models/NAME-learned.csv")
@click.option("--force", is_flag=True, help="Replace the output file when it exists.")
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.pass_context
def learn(ctx, recipe, rounds, minutes, seed, output, force, report):
    """Let the links learn from fMRI, and test them on pairs they never saw.

    MRI shows which regions are joined, but not how strongly they act on each
    other. This makes links a little stronger or weaker, round after round, until
    the regions move together more like those of real people. It never adds a link.
    """
    from ..engine.brains import workshop

    console = screen()
    with explained():
        plan = _recipe(ctx, recipe)
        goal = output or ctx.obj["workspace"] / "models" / f"{plan.file.stem if plan.file else 'measured-brain'}-learned.csv"
        if goal.exists() and not force:
            raise ValueError(f"{short(goal)} already exists. Choose another --output, or add --force to replace it.")
        _get(console, plan.needs)
        with progress(f"Learning, {rounds} rounds") as tell:
            links, rec = workshop.learn(plan, rounds=rounds, minutes=minutes, seed=seed, progress=tell)
        rec.meta["command"] = "lab brain learn" + (f" {recipe}" if recipe else "")
        _present(ctx, console, rec, report=report)
        goal.parent.mkdir(parents=True, exist_ok=True)
        workshop.write_wiring(goal, links)
        console.print(f"The learned wiring is in {short(goal)}. Use it in a recipe with: from = \"{goal.name}\", bridge = 0", markup=False, soft_wrap=True)


@brain.command()
@click.argument("region")
@click.option("--recipe", help="The brain around the region. Default: the measured one.")
@click.option("--exciting", type=click.IntRange(50, 4000), default=400, show_default=True, help="How many exciting cells.")
@click.option("--inhibiting", type=click.IntRange(10, 1000), default=100, show_default=True, help="How many inhibiting cells.")
@click.option("-t", "--time", "duration", type=TIME, default=4000.0, help="How long to simulate, such as 4s.")
@click.option("--rate", type=click.FloatRange(0.5, 30), default=4.0, show_default=True, help="Spikes per second to aim for in exciting cells.")
@click.option("--seed", type=int, default=1, show_default=True)
@click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
@click.option("--json", "as_json", is_flag=True, help="Print the numbers as JSON.")
@click.pass_context
def zoom(ctx, region, recipe, exciting, inhibiting, duration, rate, seed, report, as_json):
    """Rebuild one region from copies of human neurons.

    Every model neuron copies a living one that the Allen Institute measured.
    The rest of the brain keeps running and drives them.
    """
    from ..engine.brains import workshop

    console = screen()
    with explained():
        plan = _recipe(ctx, recipe)
        if not as_json:
            _get(console, [*(n for n in (plan.source,) if n in plan.needs), "human-cells"])
        with progress("Growing the region") as tell:
            rec = workshop.zoom(plan, region, exciting=exciting, inhibiting=inhibiting, duration=duration, rate=rate, seed=seed, progress=tell)
        rec.meta["command"] = shlex.join(["lab", "brain", "zoom", region]) + (f" --recipe {shlex.quote(recipe)}" if recipe else "") + "".join(
            f" {option} {value:g}" for option, value, usual in (("--exciting", exciting, 400), ("--inhibiting", inhibiting, 100), ("--time", duration, 4000), ("--rate", rate, 4), ("--seed", seed, 1)) if value != usual)
        _present(ctx, console, rec, report=report, as_json=as_json)


@click.group(invoke_without_command=True)
@click.pass_context
def data(ctx):
    """Open measurements of real brains and neurons.

    \b
    lab data               what there is, and what you have
    lab data about hcp     where it comes from, licence, how to cite it
    lab data get hcp       fetch it from the people who published it
    """
    if ctx.invoked_subcommand:
        return
    from rich.text import Text

    from ..engine.files import opendata
    from ..engine.files.practice import PRACTICE
    from ..views.present import heading, table

    console = screen()
    console.print()
    console.print(heading("Open data", "real measurements, fetched when you ask"))
    rows = []
    for d in opendata.DATASETS.values():
        here = Text("here", style=ink.ACCENT) if d.here else Text("not yet", style="grey58")
        rows.append([Text(d.name, style="bold"), Text(d.title).append(f"\n{d.use}", style=ink.ACCENT), opendata.size_text(d.size), here])
    console.print(table(["", "", "size", ""], rows, (2,)))
    console.print()
    console.print(heading("Practice recordings", "made by NeuroLab, so the true answer is known"))
    console.print(table(["", ""], [[Text(f"practice/{n}", style="bold"), Text(title).append(f"\n{use}", style=ink.ACCENT)] for n, (title, use, _) in PRACTICE.items()]))
    console.print(f"\nlab data about hcp   source and licence      lab data get hcp   fetch it\nKept in {short(opendata.folder())}", style="grey58", markup=False)


@data.command()
@click.argument("name")
def about(name):
    """Say where a data set comes from and how to cite it."""
    from rich.text import Text

    from ..engine.files import opendata
    from ..views.present import heading, table

    with explained():
        d = opendata.find(name)
    console = screen()
    console.print()
    console.print(heading(d.name, d.title))
    console.print(table(["", ""], [[Text(label, style="grey58"), text] for label, text in (
        ("What it is", d.about), ("Used by", d.use), ("Licence", d.licence), ("Cite", d.cite), ("Home", d.home),
        ("Size", opendata.size_text(d.size)), ("Files", ", ".join(f.name for f in d.files)),
        ("Here", short(d.folder) if d.here else f"not yet. Get it with: lab data get {d.name}"))]))


@data.command()
@click.argument("names", nargs=-1, required=True)
@click.option("--again", is_flag=True, help="Fetch it again, even when it is here.")
def get(names, again):
    """Fetch data sets. NAMES can be several, or 'all'."""
    from ..engine.files import opendata

    console = screen()
    with explained():
        wanted = list(opendata.DATASETS) if [n.lower() for n in names] == ["all"] else [opendata.find(n).name for n in names]
        have = [n for n in wanted if opendata.DATASETS[n].here and not again]
        _get(console, wanted, again)
        if have:
            console.print(f"Already here: {', '.join(have)}", markup=False)


COMMANDS = (brain, data)
