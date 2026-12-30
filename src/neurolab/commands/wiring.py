"""``lab connectome``: open wiring diagrams of real brains, search, change and grow them, and let them run."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, List, Sequence, Tuple

import click

from ..views import ink
from .brainlab import _present
from .expert import JSON, REPORT, SAVE
from .science import FILE, TIME, explained, progress, screen, short


class Drive(click.ParamType):
    """``"sugar-shiu=100"``: who is driven, and with how many spikes per second (or pA, for the worm)."""

    name = "neurons=strength"

    def convert(self, value: Any, param: Any, ctx: Any) -> Tuple[str, float]:
        if not isinstance(value, str):
            return value
        who, sign, much = value.rpartition("=")
        much = much.strip().removesuffix("Hz").removesuffix("hz").removesuffix("pA").strip()
        try:
            if not (sign and who.strip()):
                raise ValueError
            return who.strip(), float(much.replace(",", ""))
        except ValueError:
            self.fail(f"'{value}' should say who and how strongly, such as sugar-shiu=100 or \"PLML, PLMR=2000\"", param, ctx)


HERTZ = click.option("--drive", "-d", "drive", multiple=True, type=Drive(), metavar="NEURONS=STRENGTH",
                     help="Whom to drive, and how strongly: spikes per second, or pA for neurons without spikes. Repeat it for more.")
WAY = click.option("--how", type=click.Choice(["spikes", "graded"]), help="Neurons that fire, or neurons without spikes as in the worm. Without it, the diagram decides.")
TO = click.option("--to", "to", metavar="NAME", help="Keep the result as your own diagram with this name.")
FORCE = click.option("--force", is_flag=True, help="Replace a diagram of yours that has this name.")


CHANGE = click.option("--change", "-c", "changes", multiple=True, metavar="SENTENCE", help="Change the diagram first, only for this once, such as \"remove AVAL\". Repeat it for more. `lab connectome edit` lists the kinds.")


def _open(ctx: click.Context, name: str, changes: Sequence[str] = ()) -> Any:
    from ..engine.connectomes.edits import change
    from ..engine.connectomes.shelf import open_connectome

    c = open_connectome(name, ctx.obj["workspace"])
    return change(c, *changes) if changes else c


def _changed(changes: Sequence[str]) -> List[str]:
    return [w for text in changes for w in ("--change", text)]


def _said(*words: Any) -> str:
    return " ".join(["lab connectome", *(shlex.quote(str(w)) for w in words if str(w))])


def _keep(ctx: click.Context, console: Any, c: Any, to: str, force: bool) -> None:
    from ..engine.connectomes.shelf import keep_own

    path = keep_own(c, to, ctx.obj["workspace"], force)
    console.print(f"Kept as '{to}' in {short(path)}: {len(c):,} neurons, {c.chemical.size:,} connections"
                  + (f", {c.electrical.size:,} pairs with gap junctions" if c.electrical.size else "") + ".", markup=False, soft_wrap=True)
    console.print(f"Look at it   lab connectome show {to}", style="grey58", markup=False)


@click.group("connectome", invoke_without_command=True)
@click.pass_context
def connectome(ctx):
    """Open the wiring of real brains: search it, change it, let it run.

    \b
    lab connectome                                  what there is, and what you have
    lab connectome get worm                         fetch a published diagram
    lab connectome show worm                        how it is joined
    lab connectome show worm AVAL                   one neuron and its partners
    lab connectome path fly sugar-shiu MN9          the strongest way between two
    lab connectome run fly -d sugar-shiu=100        drive some neurons and see who answers
    lab connectome edit fly "around MN9, 2 steps, from, at least 5" --to feeding
    lab connectome grow mine --rule ring            a new one from a rule

    Neurons can be named by name, type, id or group: AVAL, "MN*", "class=motor side=left".
    """
    if ctx.invoked_subcommand:
        return
    from rich.text import Text

    from ..engine.connectomes.diagram import Connectome
    from ..engine.connectomes.shelf import own
    from ..engine.connectomes.sources import PUBLISHED, shelf
    from ..engine.files.opendata import size_text
    from ..views.present import heading, table

    console = screen()
    console.print()
    console.print(heading("Published wiring diagrams", "fetched from their authors when you ask"))
    console.print(table(["", "", "to fetch", ""], [[Text(p.name, style="bold"), Text(p.title).append(f"\n{p.size}", style=ink.ACCENT), size_text(p.bytes),
                                                    Text("here", style=ink.ACCENT) if p.here else Text("not yet", style="grey58")] for p in PUBLISHED.values()], (2,)))
    mine = own(ctx.obj["workspace"])
    if mine:
        console.print()
        console.print(heading("Yours", "in connectomes/"))
        rows: List[List[Any]] = []
        for path in mine[:40]:
            try:
                c = Connectome.load(path)
                rows.append([Text(path.stem, style="bold"), f"{len(c):,} neurons, {c.chemical.size:,} connections", (c.notes or ("",))[-1]])
            except (ValueError, OSError):
                rows.append([Text(path.stem, style="bold"), "cannot be read", ""])
        console.print(table(["", "", ""], rows))
    console.print(f"\nlab connectome get worm   fetch it      lab connectome about worm   source, licence\nPublished ones are kept in {short(shelf())}", style="grey58", markup=False)


@connectome.command()
@click.argument("name")
def about(name):
    """Say where a published diagram comes from and how to cite it."""
    from rich.text import Text

    from ..engine.connectomes.sources import find
    from ..engine.files.opendata import size_text
    from ..views.present import heading, table

    with explained():
        p = find(name)
    console = screen()
    console.print()
    console.print(heading(p.name, p.title))
    console.print(table(["", ""], [[Text(a, style="grey58"), b] for a, b in (("What it is", p.about), ("Size", p.size), ("Licence", p.licence), ("Cite", p.cite), ("Home", p.home), ("To fetch", size_text(p.bytes)),
                                                                          ("Here", short(p.path) if p.here else f"not yet. Get it with: lab connectome get {p.name}"))]))


@connectome.command()
@click.argument("names", nargs=-1, required=True)
@click.option("--again", is_flag=True, help="Fetch it again, even when it is here.")
def get(names, again):
    """Fetch published diagrams."""
    from ..engine.connectomes.sources import fetch, find

    console = screen()
    with explained():
        for p in [find(n) for n in names]:
            if p.here and not again:
                console.print(f"Already here: {p.name}", markup=False)
                continue
            with progress(f"Fetching {p.name}") as told:
                c = fetch(p.name, again=again, progress=told)
            console.print(f"{p.title}: {len(c):,} neurons, {c.chemical.size:,} connections.", markup=False)
            console.print(f"Licence: {p.licence}\nCite: {p.cite}", style="grey58", markup=False)
            start, _, end = p.try_.partition(" to ")
            console.print(f"Try   lab connectome show {p.name}" + (f"\n      lab connectome path {p.name} {start} {end}" if end else ""), markup=False)


@connectome.command()
@click.argument("name")
@click.argument("neurons", nargs=-1)
@click.option("--chance", type=click.IntRange(0, 100), default=0, metavar="N", help="Compare with N diagrams joined at random.")
@CHANGE
@REPORT
@JSON
@SAVE
@click.pass_context
def show(ctx, name, neurons, chance, changes, report, as_json, save):
    """Describe a diagram, or some of its NEURONS and their partners.

    \b
    lab connectome show worm --chance 10     is its wiring more than chance?
    lab connectome show worm AVAL            whom it hears and whom it tells
    lab connectome show fly type=MN9
    """
    from ..engine.connectomes.findings import card, overview
    from ..engine.connectomes.sources import PUBLISHED

    with explained():
        c = _open(ctx, name, changes)
        who = ", ".join(neurons)
        rec = card(c, who) if who else overview(c, chance)
    rec.meta["command"] = _said("show", name, *neurons, *(["--chance", chance] if chance else []), *_changed(changes))
    _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)
    if not (who or as_json) and name in PUBLISHED and PUBLISHED[name].tries:
        console = screen()
        console.print("Experiments to begin with", style="bold")
        for t in PUBLISHED[name].tries:
            console.print(f"  {t.title}", markup=False)
            console.print("  " + _said("run", name, *(w for d, much in t.drive for w in ("-d", f"{d}={much:g}")), *(["--silence", t.silent] if t.silent else []), "--watch", t.watch), style="grey58", markup=False, soft_wrap=True)


@connectome.command()
@click.argument("name")
@click.argument("words", nargs=-1, required=True)
@click.option("--most", type=click.IntRange(1, 100_000), default=40, show_default=True, help="How many to list.")
@click.pass_context
def find(ctx, name, words, most):
    """List the neurons that WORDS mean: a name, "MN*", class=motor, an id or a group."""
    from ..views.present import heading, table

    console = screen()
    with explained():
        c = _open(ctx, name)
        text = " ".join(words)
        who = c.find(text)
        rows = c.told(who[:most])
    known = [k for k in c.labels if any(r[k] for r in rows)]
    console.print()
    console.print(heading(f"{who.size:,} neuron{'s' * (who.size != 1)} of {c.name}", text))
    console.print(table([*known, "out", "in", "id"], [[*[r[k] for k in known], r["out"], r["in"], r["id"] if r["id"] != r["name"] else ""] for r in rows], (len(known), len(known) + 1)))
    if who.size > most:
        console.print(f"... and {who.size - most:,} more. List them with --most {who.size}", style="grey58", markup=False)


@connectome.command()
@click.argument("name")
@click.argument("start")
@click.argument("end")
@CHANGE
@REPORT
@JSON
@SAVE
@click.pass_context
def path(ctx, name, start, end, changes, report, as_json, save):
    """Follow the strongest way from START to END."""
    from ..engine.connectomes.findings import way

    with explained(), progress("Looking for the way"):
        rec = way(_open(ctx, name, changes), start, end)
    rec.meta["command"] = _said("path", name, start, end, *_changed(changes))
    _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@connectome.command()
@click.argument("name")
@HERTZ
@click.option("--silence", "-s", "silent", default="", metavar="NEURONS", help="These send nothing. The run is compared with one where all work.")
@click.option("--watch", "-w", default="", metavar="NEURONS", help="Say how these answer.")
@click.option("--time", "-t", "ms", type=TIME, help="How long, such as 1s.  [default: 1s, or 4s without spikes]")
@click.option("--until", type=TIME, help="Stop driving at this time.")
@click.option("--trials", type=click.IntRange(1, 200), default=5, show_default=True, help="How often, for neurons that fire.")
@click.option("--seed", type=int, default=1, show_default=True)
@WAY
@CHANGE
@REPORT
@JSON
@SAVE
@click.pass_context
def run(ctx, name, drive, silent, watch, ms, until, trials, seed, how, changes, report, as_json, save):
    """Drive some neurons and see who answers.

    \b
    lab connectome run fly -d sugar-shiu=100 --watch MN9
    lab connectome run fly -d sugar-shiu=100 --watch MN9 --silence "CB0880*"
    lab connectome run worm-1986 -d "PLML, PLMR=2000" --watch "VB*"

    Every neuron is the same simple one, so the answer comes from the wiring alone.
    """
    from ..engine.connectomes.findings import outcome
    from ..engine.connectomes.run import best_way, let_run

    with explained():
        c = _open(ctx, name, changes)
        if not drive:
            sets = ", ".join(list(c.sets)[:6])
            raise ValueError(f"Say whom to drive, such as -d \"{next(iter(c.sets), c.names(0))}={100 if (how or best_way(c)) == 'spikes' else 10}\"." + (f" Groups with a name: {sets}." if sets else ""))
        ms = ms or (1000.0 if (how or best_way(c)) == "spikes" else 4000.0)
        with progress(f"Running {c.name}") as told:
            both = 2 if silent else 1
            answer = let_run(c, list(drive), silent=silent, ms=ms, trials=trials, seed=seed, how=how or "", until=until, progress=lambda p: told(p / both))
            intact = let_run(c, list(drive), ms=ms, trials=trials, seed=seed, how=how or "", until=until, progress=lambda p: told((1 + p) / both)) if silent else None
        rec = outcome(answer, intact, watch)
        rec.meta["edits"] = list(changes)
    words: List[Any] = ["run", name]
    for who, much in drive:
        words += ["-d", f"{who}={much:g}"]
    for flag, value in (("--silence", silent), ("--watch", watch), ("--time", f"{ms:g}ms"), ("--until", f"{until:g}ms" if until else ""), ("--trials", trials if trials != 5 else ""), ("--seed", seed if seed != 1 else ""), ("--how", how or "")):
        words += [flag, value] if value else []
    rec.meta["command"] = _said(*words, *_changed(changes))
    _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@connectome.command()
@click.argument("name")
@HERTZ
@click.option("--watch", "-w", required=True, metavar="NEURONS", help="Whose answer counts.")
@click.option("--among", default="", metavar="NEURONS", help="Try these. Without it: the busiest ones on the way.")
@click.option("--most", type=click.IntRange(1, 300), default=20, show_default=True, help="How many to try.")
@click.option("--time", "-t", "ms", type=TIME, default="1s", show_default=True)
@click.option("--trials", type=click.IntRange(1, 200), default=5, show_default=True)
@click.option("--seed", type=int, default=1, show_default=True)
@WAY
@CHANGE
@REPORT
@JSON
@SAVE
@click.pass_context
def needs(ctx, name, drive, watch, among, most, ms, trials, seed, how, changes, report, as_json, save):
    """Silence one neuron after another: whom does an answer need?

    \b
    lab connectome needs fly -d sugar-shiu=100 --watch MN9
    """
    from ..engine.connectomes.findings import needed

    with explained():
        c = _open(ctx, name, changes)
        if not drive:
            raise ValueError("Say whom to drive, such as -d sugar-shiu=100.")
        with progress("Silencing one after another") as told:
            rec = needed(c, list(drive), watch, among=among, most=most, ms=ms, trials=trials, seed=seed, how=how or "", progress=told)
    words: List[Any] = ["needs", name]
    for who, much in drive:
        words += ["-d", f"{who}={much:g}"]
    rec.meta["command"] = _said(*words, "--watch", watch, *(["--among", among] if among else []), *(["--most", most] if most != 20 else []), *(["--seed", seed] if seed != 1 else []), *_changed(changes))
    _present(ctx, screen(), rec, report=report, as_json=as_json, save=save)


@connectome.command()
@click.argument("name")
@click.argument("changes", nargs=-1)
@TO
@FORCE
@click.pass_context
def edit(ctx, name, changes, to, force):
    """Change a diagram and keep the result under a new name.

    \b
    lab connectome edit worm "keep class=motor" --to motor
    lab connectome edit worm "remove AVAL, AVAR" "AVBL -> AVBR = 30" --to altered
    lab connectome edit fly "around MN9, 2 steps, from, at least 5" --to feeding

    Without changes it lists every kind of change. The original stays as it is,
    and the new diagram remembers what was done.
    """
    from ..engine.connectomes.edits import change, listed
    from ..views.present import heading, table

    console = screen()
    if not changes:
        console.print()
        console.print(heading("Changes you can make", "one after another, in the order you write them"))
        console.print(table(["", ""], [list(r) for r in listed()]))
        return
    with explained():
        if not to:
            raise ValueError("Give the new diagram a name with --to NAME. The original is never changed.")
        c = change(_open(ctx, name), *changes)
        _keep(ctx, console, c, to, force)


@connectome.command()
@click.argument("name")
@click.option("--rule", type=click.Choice(["space", "chance", "layers", "ring"]), default="space", show_default=True, help="How neurons find each other.")
@click.option("--neurons", "-n", type=click.IntRange(2, 20_000), default=200, show_default=True)
@click.option("--partners", type=float, default=12, show_default=True, help="How many others each one sends to, on average.")
@click.option("--calming", type=click.FloatRange(0, 1), default=0.2, show_default=True, help="The share of neurons that hold others back.")
@click.option("--synapses", type=float, default=20, show_default=True, help="Synapses of a connection, on average.")
@click.option("--reach", type=float, default=40, show_default=True, help="How far connections go in micrometres, for 'space'.")
@click.option("--layers", type=click.IntRange(2, 50), default=4, show_default=True, help="For 'layers'.")
@click.option("--seed", type=int, default=1, show_default=True)
@FORCE
@click.pass_context
def grow(ctx, name, rule, neurons, partners, calming, synapses, reach, layers, seed, force):
    """Grow a new diagram from a rule.

    \b
    space    neighbours are joined more often than far ones
    chance   every pair with the same chance
    layers   groups in a row, from the senses to the muscles
    ring     neighbours on a circle excite each other, the far side is held back
    """
    from ..engine.connectomes.grow import grow as grown
    from ..engine.connectomes.shelf import named

    with explained():
        c = grown(named(name), rule, neurons, partners=partners, calming=calming, synapses=synapses, reach=reach, layers=layers, seed=seed)
        _keep(ctx, screen(), c, name, force)


@connectome.command("open")
@click.argument("file", type=FILE)
@click.option("--neurons", type=FILE, help="A second table with what is known about the neurons. NAME-neurons.csv beside the file is found by itself.")
@TO
@FORCE
@click.pass_context
def open_(ctx, file, neurons, to, force):
    """Open a diagram from a file: a table of connections, a square table, .graphml or .npz.

    \b
    lab connectome open edges.csv            pre, post, synapses and maybe kind, in columns
    lab connectome open brain.graphml --to mine
    """
    from ..engine.connectomes.tables import clean, open_diagram

    with explained():
        c = open_diagram(file, neurons)
        _keep(ctx, screen(), c, to or clean(file.stem), force)


@connectome.command()
@click.argument("name")
@click.argument("file", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--force", is_flag=True, help="Replace the file.")
@click.pass_context
def save(ctx, name, file, force):
    """Write a diagram for other programs: .csv, .tsv, .graphml or .npz."""
    from ..engine.connectomes.tables import save_diagram

    console = screen()
    with explained():
        c = _open(ctx, name)
        if file.exists() and not force:
            raise ValueError(f"{short(file)} already exists. Choose another name, or add --force to replace it.")
        for p in save_diagram(c, file):
            console.print(f"Wrote {short(p)}", markup=False, soft_wrap=True)
        if c.licence:
            console.print(f"Licence of the data: {c.licence}\nCite: {c.source}", style="grey58", markup=False)


COMMANDS: Tuple[Any, ...] = (connectome,)
