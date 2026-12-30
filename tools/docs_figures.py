"""Make the charts of the documentation again, from the commands that the text shows.

    python tools/docs_figures.py WORKSPACE [name ...]

Runs every command in WORKSPACE, or uses the run that is there already, and keeps the
numbers of one chart in src/neurolab/docs/figures. Charts of recordings that may not be
passed on (Allen Institute, Human Connectome Project) hold only what NeuroLab measured
in them, never the recording.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from neurolab.engine.analysis import panels as pn  # noqa: E402
from neurolab.engine.recording import Recording  # noqa: E402
from neurolab.engine.runs import Run, list_runs  # noqa: E402

OUT = HERE / "src" / "neurolab" / "docs" / "figures"


def panel(title: str, new: str = "", note: str = "") -> Callable[[Recording], List[Any]]:
    """The charts whose title starts like this."""
    def pick(rec: Recording) -> List[Any]:
        found = [dict(p) for p in pn.of_recording(rec) if p["title"].startswith(title)][:1]
        if not found:
            raise SystemExit(f"No chart called '{title}' in {rec.name}: {[p['title'] for p in pn.of_recording(rec)]}")
        if new:
            found[0]["title"] = new
        if note:
            found[0]["note"] = "" if note == "-" else note
        return found
    return pick


def voltage(title: str, until: float = 0.0) -> Callable[[Recording], List[Any]]:
    def pick(rec: Recording) -> List[Any]:
        t = rec.trace("voltage")
        n = int(until / t.dt) if until else t.data.shape[1]
        return [pn.xy(title, [pn.line("", t.times[:n], t.data[0][:n])], "Time (ms)", "mV")]
    return pick


def spikes(title: str, start: float, stop: float, rows: int = 100, note: str = "") -> Callable[[Recording], List[Any]]:
    def pick(rec: Recording) -> List[Any]:
        pickd = np.unique(np.linspace(0, rec.units - 1, rows).astype(int))
        colors = np.zeros(rec.units, dtype=int)
        for k, (_, lo, hi) in enumerate(rec.groups):
            colors[int(lo):int(hi)] = k
        trains = rec.trains()
        return [pn.raster(title, [trains[i][(trains[i] >= start) & (trains[i] < stop)] for i in pickd], colors=colors[pickd], span=(start, stop), note=note)]
    return pick


def numbers(title: str) -> Callable[[Recording], List[Any]]:
    """A table of `lab accuracy`, without its last two columns."""
    def pick(rec: Recording) -> List[Any]:
        found = panel(title, "", "-")(rec)[0]
        return [{**found, "columns": found["columns"][:5], "rows": [r[:5] for r in found["rows"]]}]
    return pick


FIGURES: Dict[str, Tuple[str, Callable[[Recording], List[Any]]]] = {
    "regular": ("lab sim izhikevich regular", voltage("A regular spiking neuron")),
    "chattering": ("lab sim izhikevich chattering", voltage("A chattering neuron")),
    "fi-adex": ("lab sim adex --sweep I=0:1000:21", panel("Firing rate against", "Firing rate against input, adaptive exponential neuron")),
    "fi-class1": ("lab sim morris-lecar class-1 --sweep I=30:60:31", panel("Firing rate against", "Class 1: it can fire as slowly as you like")),
    "fi-hh": ("lab sim hh --sweep I=0:20:21", panel("Firing rate against", "Hodgkin-Huxley: nothing, then all at once")),
    "phase-rest": ("lab phase morris-lecar -p I=60", panel("The phase plane", "Input 60: it comes to rest")),
    "phase-fire": ("lab phase morris-lecar", panel("The phase plane", "Input 100: it never comes to rest")),
    "bifurcation": ("lab bifurcation morris-lecar", panel("What the neuron can do")),
    "bifurcation-rate": ("lab bifurcation morris-lecar", panel("How fast it fires")),
    "map": ("lab map izhikevich --x I=0:40 --y d=0:12 --measure pattern", panel("Firing pattern")),
    "sensitivity": ("lab sensitivity adex", panel("How much the firing rate")),
    "gamma-spikes": ("lab sim gamma", spikes("300 ms of the gamma network", 400, 700, 120, "One row for each neuron, 120 of 200. Teal excites, violet inhibits.")),
    "balance": ("lab sim balance", panel("Firing rate", "Inhibition learns to hold a network in check", "Average firing rate of each group while the inhibiting synapses learn.")),
    "decision": ("lab sim decision", panel("Firing rate", "Two groups compete until one wins", "-")),
    "human-gain": ("lab analyze cell human-neuron", panel("Firing rate for each step", "A living human neuron: firing rate for each step of current")),
    "human-resistance": ("lab analyze cell human-neuron", panel("Voltage for each step", "The same neuron below its threshold")),
    "alpha": ("lab analyze rhythm eeg-rest --against eeg-rest/eyes-open", panel("Power at each frequency", "", "")),
    "alpha-head": ("lab analyze rhythm eeg-rest --against eeg-rest/eyes-open", panel("Where the")),
    "links": ("lab analyze pairs practice/links", panel("The clearest pair")),
    "crowd": ("lab analyze crowd practice/arm", panel("How much each pattern")),
    "imagine-when": ("lab decode eeg-imagine", panel("When the answer")),
    "imagine-head": ("lab decode eeg-imagine", panel("Where the rhythm is stronger for both hands")),
    "arm-true": ("lab decode practice/arm", panel("Where the hand went")),
    "arm-said": ("lab decode practice/arm", panel("Where the decoder says")),
    "arm-ways": ("lab decode practice/arm", panel("How much of the movement")),
    "sorted-shapes": ("lab sort practice/tetrode", panel("The shape of each unit")),
    "sorted-wire": ("lab sort practice/tetrode", panel("200 ms of channel")),
    "sorted-truth": ("lab sort practice/tetrode", panel("The same 200 ms")),
    "nerve-duration": ("lab stim nerve", panel("Strength needed for each pulse length")),
    "nerve-distance": ("lab stim nerve", panel("Strength needed for each distance")),
    "pulse": ("lab stim cell hh", panel("Strength needed")),
    "loop": ("lab stim loop beta", panel("What a pulse does")),
    "brain-match": ("lab brain build", None),
    "lesion": ("lab brain lesion \"right superior frontal\"", panel("Where the change is most certain")),
    "brain-waves": ("lab brain build", panel("Brain waves at the back")),
    "accuracy": ("lab accuracy", panel("Digits that agree", "", "-")),
    "accuracy-exact": ("lab accuracy", numbers("Solved on paper")),
    "accuracy-papers": ("lab accuracy", numbers("Printed in papers")),
    "accuracy-simulators": ("lab accuracy", numbers("Other simulators")),
    "zoom": ("lab brain zoom \"right superior parietal\"", spikes("One region, rebuilt from copies of human neurons", 500, 1000, 120)),
}


def brain_match(rec: Recording) -> List[Any]:
    """Three numbers that NeuroLab computed, not the measured matrices."""
    key = {k[0]: k[1] for k in rec.meta["key"]}
    return [pn.bars("How well each brain matches fMRI of real people", ["Sketched wiring", "Measured wiring, no simulation", "Measured wiring, simulated"],
                    [key["The same brain with the sketched wiring"], key["The wiring alone, without a simulation"], key["Match with fMRI"]], "match, 1 is perfect")]


def run_of(command: str, workspace: Path) -> Run:
    """The run of a command, made now or earlier. A small file remembers which is which."""
    book = workspace / "docs-runs.json"
    known = json.loads(book.read_text()) if book.is_file() else {}
    for run in list_runs(workspace / "results"):
        if run.folder.name == known.get(command):
            return run
    print("running", command, flush=True)
    code = "from neurolab.cli import main; main(prog_name='lab')"
    done = subprocess.run([sys.executable, "-c", code, "-w", str(workspace), *shlex.split(command)[1:]], cwd=workspace, capture_output=True, text=True,
                          env={**__import__("os").environ, "PYTHONPATH": str(HERE / "src")})
    if done.returncode:
        raise SystemExit(done.stderr or done.stdout)
    run = list_runs(workspace / "results")[0]
    known[command] = run.folder.name
    book.write_text(json.dumps(known, indent=1))
    return run


def small(p: Dict[str, Any], most: int = 700) -> Dict[str, Any]:
    """Fewer points and digits: a chart in a page is at most 800 pixels wide."""
    if p["type"] == "xy":
        for s in p["series"]:
            if "low" not in s and "labels" not in s and None not in s["y"] and None not in s["x"] and len(s["x"]) > most and s["style"] == "line":
                x, y = pn.thin(np.array(s["x"]), np.array(s["y"]), most)
                s["x"], s["y"] = pn._digits(x, 5), pn._digits(y, 4)
            else:
                for k in ("x", "y", "low", "high"):
                    if k in s:
                        s[k] = pn._digits([np.nan if v is None else v for v in s[k]], 4)
    elif p["type"] == "heat":
        p["grid"] = pn._digits([np.nan if v is None else v for v in p["grid"]], 3)
    elif p["type"] == "raster":
        p["trains"] = [[round(v, 1) for v in t] for t in p["trains"]]
    return p


def fly_taste() -> List[Any]:
    """How strongly the fly's feeding neurons fire for each taste. Five runs of one second each."""
    import neurolab as nl
    from neurolab.engine.connectomes.run import let_run

    fly = nl.connectome("fly")
    tastes = [("sugar", {"sugar-shiu": 100}), ("bitter", {"bitter-shiu": 100}), ("sugar, water", {"sugar-shiu": 100, "water-shiu": 100}),
              ("sugar, bitter", {"sugar-shiu": 100, "bitter-shiu": 100}), ("sugar, much bitter", {"sugar-shiu": 100, "bitter-shiu": 200})]
    who = sorted(fly.find("MN9"), key=lambda i: str(fly.labels["side"][int(i)]))
    values = [let_run(fly, drive, trials=5).rate[who] for _, drive in tastes]
    return [pn.bars("The two feeding neurons of the fly", [name for name, _ in tastes], np.array(values).T.tolist(), "spikes per second", names=["left", "right"])]


def worm_swing() -> List[Any]:
    """How far the voltage of a motor neuron swings once the start is over, for each current into the touch neurons."""
    import neurolab as nl
    from neurolab.engine.connectomes.run import let_run

    worm = nl.connectome("worm-1986")
    currents = np.arange(0, 3001, 200)
    most = []
    for pA in currents:
        most.append(float(let_run(worm, {"PLML, PLMR": float(pA)}, ms=8000).spread[worm.find("VB*, DB*")].max()))       # in the second half of the run
    return [pn.xy("The swing begins at one strength", [pn.line("", currents, np.array(most), style="both")], "Current into the two touch neurons (pA)", "Largest swing (mV)")]


def axon_pieces() -> List[Any]:
    """The speed of a spike in the squid axon of 1952, for finer and finer pieces and steps."""
    from neurolab.engine.accuracy.published import axon_speed

    pieces = [30, 60, 120, 240, 480, 960]
    speeds = [axon_speed(n, 0.6 / n) for n in pieces]
    return [pn.xy("Finer pieces, better answer", [pn.line("NeuroLab", pieces, speeds, style="both")], "Pieces for 6 cm of axon", "Speed of the spike (m/s)", log_x=True, marks=[{"y": 18.8, "label": "Hodgkin and Huxley 1952: 18.8"}], y_range=[14, 19.4])]


def extend_tool() -> List[Any]:
    """What the first tool of your own draws, by running the file that ``lab new tool`` writes."""
    from neurolab.engine.files.practice import practice
    from neurolab.engine.owntools import read_tool, run_tool

    rec = run_tool(read_tool(HERE / "src" / "neurolab" / "templates" / "tool.py"), {"recording": practice("practice/arm"), "fewest": 20})
    return [rec.meta["panels"][0]]


#: Charts that take more than one run. The wiring diagrams have to be there: lab connectome get fly worm-1986
COMPUTED: Dict[str, Callable[[], List[Any]]] = {"fly-taste": fly_taste, "worm-swing": worm_swing, "axon-pieces": axon_pieces, "extend-tool": extend_tool}


def main() -> None:
    workspace, wanted = Path(sys.argv[1]).resolve(), sys.argv[2:]
    workspace.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (command, pick) in FIGURES.items():
        if wanted and name not in wanted:
            continue
        rec = run_of(command, workspace).load()
        shown = brain_match(rec) if pick is None else pick(rec)
        text = json.dumps([small(dict(p)) for p in shown], separators=(",", ":"), ensure_ascii=False)
        (OUT / f"{name}.json").write_text(text, encoding="utf-8")
        print(f"{name:18} {len(text) / 1000:6.1f} kB  {shown[0]['title']}")
    for name, compute in COMPUTED.items():
        if not wanted or name in wanted:
            shown = [small(dict(p)) for p in compute()]
            (OUT / f"{name}.json").write_text(json.dumps(shown, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            print(f"{name:18} {shown[0]['title']}")


if __name__ == "__main__":
    main()
