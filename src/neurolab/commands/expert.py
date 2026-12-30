"""Commands for looking under the hood: phase planes, bifurcations, maps and what matters."""

from __future__ import annotations

from typing import Any, List, Tuple

import click

from .brainlab import _present
from .science import TIME, Typed, explained, progress, screen, short, show_page

PARAM = click.option("-p", "--param", "params", multiple=True, type=Typed("name=value", "read_setting"),
                     help="Change a parameter, such as -p I=300. Repeat it for more.")
REPORT = click.option("--report", is_flag=True, help="Open the interactive report in the browser.")
JSON = click.option("--json", "as_json", is_flag=True, help="Print the findings as JSON.")
SAVE = click.option("--save/--no-save", default=True, help="Keep the result in results/.", show_default=True)


class Range(click.ParamType):
    """``I=0:40`` or ``I=0:40:81``, or only ``0:40`` when the name is clear."""

    name = "name=from:to[:count]"

    def convert(self, value: Any, param: Any, ctx: Any) -> Tuple[str, float, float, int]:
        if not isinstance(value, str):
            return value
        name, _, span = value.rpartition("=")
        parts = span.split(":")
        try:
            low, high = float(parts[0]), float(parts[1])
            count = int(parts[2]) if len(parts) > 2 else 0
            if len(parts) > 3 or not low < high or count < 0 or count == 1:
                raise ValueError
        except (ValueError, IndexError):
            self.fail(f"'{value}' should look like I=0:40 or I=0:40:81", param, ctx)
        return name or "I", low, high, count


def _said(model: str, preset: str, params: Any, *more: str) -> str:
    return " ".join(["lab", more[0], model, *([preset] if preset else []), *more[1:], *[f"-p {k}={v:g}" for k, v in params]])


@click.command()
@click.argument("model")
@click.argument("preset", required=False, default="")
@PARAM
@click.option("--against", default="", help="The second variable. Default: the slow one.")
@click.option("--from", "starts", multiple=True, metavar="V,W", help="Also draw the path from this point, such as --from -40,0.1")
@click.option("-t", "--time", "duration", type=TIME, default=400.0, help="How long to follow the paths.")
@click.option("--explore", is_flag=True, help="Open a page where you can move every parameter and click to start a path.")
@click.option("--browser/--no-browser", default=True, hidden=True)
@REPORT
@JSON
@SAVE
@click.pass_context
def phase(ctx, model, preset, params, against, starts, duration, explore, browser, report, as_json, save):
    """Draw the phase plane: why this neuron fires, or rests.

    \b
    lab phase morris-lecar                  one model, as it is
    lab phase morris-lecar class-1 -p I=30  a preset with less current
    lab phase morris-lecar --explore        move the parameters and watch
    """
    from ..engine.analysis import dynamics

    console = screen()
    with explained():
        s = dynamics.setting(model, preset, dict(params), ctx.obj["workspace"])
        if explore:
            from ..views.explore import write_explorer

            path = write_explorer(ctx.obj["workspace"] / "results" / f"explore-{s.model.id}.html", s, dynamics.find_model(model, ctx.obj["workspace"]))
            console.print(f"The explorer is in {short(path)}", markup=False, soft_wrap=True)
            if browser:
                show_page(console, path)
            return
        points: List[Tuple[float, float]] = []
        for text in starts:
            try:
                a, b = (float(x) for x in text.split(","))
            except ValueError:
                raise ValueError(f"--from {text}: give two numbers, such as --from -40,0.1") from None
            points.append((a, b))
        rec = dynamics.phase(s, against=against, starts=points, duration=duration)
        rec.meta["command"] = _said(model, preset, params, "phase", *[f"--from {t}" for t in starts], *([f"--against {against}"] if against else []))
        _present(ctx, console, rec, report=report, as_json=as_json, save=save)


@click.command()
@click.argument("model")
@click.argument("preset", required=False, default="")
@PARAM
@click.option("--along", type=Range(), help="The parameter to move, and how far: I=0:200. Default: the current, over its usual range.")
@click.option("-t", "--time", "duration", type=TIME, default=1000.0, help="Simulated time at each value.")
@REPORT
@JSON
@SAVE
@click.pass_context
def bifurcation(ctx, model, preset, params, along, duration, report, as_json, save):
    """Find where a neuron changes its behaviour for good.

    Follows every equilibrium while one parameter moves, marks the points where
    they appear, vanish or lose their hold, and simulates the firing in between.

    \b
    lab bifurcation morris-lecar                 along the injected current
    lab bifurcation hh --along I=0:180           further than usual
    lab bifurcation adex --along b=0:200 -p I=500
    """
    from ..engine.analysis import dynamics

    console = screen()
    with explained():
        s = dynamics.setting(model, preset, dict(params), ctx.obj["workspace"])
        if along:
            name, low, high, count = along
        else:
            row = s.model.param("I")
            name, low, high, count = "I", row.low, row.high, 0
        with progress("Following the equilibria") as tell:
            rec = dynamics.bifurcation(s, name, low, high, count=count or 81, duration=duration, tell=tell)
        rec.meta["command"] = _said(model, preset, params, "bifurcation", f"--along {name}={low:g}:{high:g}")
        _present(ctx, console, rec, report=report, as_json=as_json, save=save)


@click.command(name="map")
@click.argument("model")
@click.argument("preset", required=False, default="")
@PARAM
@click.option("--x", "x", type=Range(), required=True, help="First parameter: I=0:40 or I=0:40:60 for 60 steps.")
@click.option("--y", "y", type=Range(), required=True, help="Second parameter, the same way.")
@click.option("--measure", default="", help="For neurons: rate, pattern, latency, irregularity, adaptation or burst. "
              "For networks: rate, rhythm, synchrony or irregularity. For the brain: rhythm, size or coherence.")
@click.option("--group", default="", help="Networks: the group to measure. Default: the first one.")
@click.option("-t", "--time", "duration", type=TIME, help="Simulated time for every point.")
@click.option("--seed", type=int, default=1, show_default=True)
@REPORT
@JSON
@SAVE
@click.pass_context
def map_cmd(ctx, model, preset, params, x, y, measure, group, duration, seed, report, as_json, save):
    """Map what happens for every combination of two parameters.

    \b
    lab map izhikevich --x I=0:40 --y d=0:12 --measure pattern
    lab map starter --x IE.weight=1:8:6 --y noise.rate=1000:3000:5 --measure irregularity
    lab map brain --x coupling=0:60:8 --y drive=60:200:8 --measure rhythm
    """
    import numpy as np

    from ..core import actions
    from ..engine.analysis import dynamics
    from ..engine.networks import maps

    console = screen()
    with explained():
        kind = actions.find_kind(model, ctx.obj["workspace"])
        cells = kind.sort == "cell"
        axes = [(n, np.linspace(a, b, c or (41 if cells else 7))) for n, a, b, c in (x, y)]
        with progress(f"Simulating {axes[0][1].size * axes[1][1].size:,} settings") as tell:
            if cells:
                rec = dynamics.neuron_map(model, *axes, preset=preset, params=dict(params), measure=measure or "rate", duration=duration or 1000.0,
                                          workspace=ctx.obj["workspace"], tell=tell)
            else:
                rec = maps.wide_map(kind, *axes, preset=preset, params=dict(params), what=measure, group=group, duration=duration, seed=seed,
                                    workspace=ctx.obj["workspace"], tell=tell)
        rec.meta["command"] = _said(model, preset, params, "map", *[f"--{w} {n}={v[0]:g}:{v[-1]:g}:{v.size}" for w, (n, v) in zip("xy", axes)],
                                    *([f"--measure {measure}"] if measure else []))
        _present(ctx, console, rec, report=report, as_json=as_json, save=save)


@click.command()
@click.argument("model")
@click.argument("preset", required=False, default="")
@PARAM
@click.option("--change", type=click.FloatRange(0.001, 0.9), default=0.1, show_default=True, help="By how much each parameter moves: 0.1 is 10%.")
@click.option("-t", "--time", "duration", type=TIME, default=2000.0, help="Simulated time for each.")
@REPORT
@JSON
@SAVE
@click.pass_context
def sensitivity(ctx, model, preset, params, change, duration, report, as_json, save):
    """Find out which parameters matter.

    Moves every parameter a little, one at a time, and ranks them by how much
    the firing rate changes. What does not matter does not need a precise value.
    """
    from ..engine.analysis import dynamics

    console = screen()
    with explained():
        rec = dynamics.sensitivity(model, preset=preset, params=dict(params), change=change, duration=duration, workspace=ctx.obj["workspace"])
        rec.meta["command"] = _said(model, preset, params, "sensitivity")
        _present(ctx, console, rec, report=report, as_json=as_json, save=save)


COMMANDS = (phase, bifurcation, map_cmd, sensitivity)
