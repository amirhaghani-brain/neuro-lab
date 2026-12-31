"""Save runs so they can be found, repeated and compared later.

A run is a folder in ``results/``: the numbers (``recording.npz``), how they
were made (``run.json``), and a report to read (``report.html``).
"""

from __future__ import annotations

import json
import platform
import re
import shlex
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .. import __version__
from .brains.brain import Poke, simulate_brain, unpack
from .networks.circuit import simulate_circuit
from .language.library import model_of
from .analysis.measure import describe, measure
from .networks.network import Light, simulate_network
from .recording import Recording, plain
from .neurons.simulate import Stimulus, simulate


@dataclass(frozen=True)
class Run:
    """A saved run on disk."""

    folder: Path
    info: Dict[str, Any]

    @property
    def title(self) -> str:
        return str(self.info.get("title") or self.folder.name)

    @property
    def report(self) -> Path:
        return self.folder / "report.html"

    @property
    def holds_data(self) -> bool:
        """Spikes or signals to work on, and not only the answer of an analysis."""
        return self.info.get("kind") != "analysis" or bool((self.info.get("numbers") or {}).get("units"))

    def load(self) -> Recording:
        rec = Recording.load(self.folder / "recording.npz")
        if rec.meta.get("kind") == "connectome":
            rec.home = self.folder.parent.parent           # the diagram is a file of the same project
        return rec

    def keep_checks(self, checks: List[Any]) -> None:
        """The answer belongs to the run, so keep it there and in its report."""
        from ..views.report import write_report

        self.info["checks"] = [c.row for c in checks]
        (self.folder / "run.json").write_text(_as_text(self.info), encoding="utf-8")
        write_report(self.report, self.load(), self.info)

    def keep_export(self, file: Path, workspace: Path, more: str = "") -> None:
        """A figure, a table or a program that was made from this run, with its fingerprint, so that it can be traced back."""
        from .history import Source, fingerprint

        path = Source.of_file(file, workspace).path
        rows = [r for r in self.info.get("exports") or [] if r.get("path") != path]
        self.info["exports"] = [*rows, {"path": path, "sha256": fingerprint(file), "bytes": Path(file).stat().st_size, "when": datetime.now().isoformat(timespec="milliseconds"),
                                        "command": " ".join(q for q in ("lab export", self.folder.name, shlex.quote(path), more) if q)}]
        (self.folder / "run.json").write_text(_as_text(self.info), encoding="utf-8")


def rerun(rec: Recording, **changes: Any) -> Recording:
    """Run a simulation again from its own description.

    ``changes`` may replace ``dt``, ``seed``, ``duration`` or ``params``.
    """
    m = rec.meta
    kind = m.get("kind")
    if kind == "analysis":
        raise ValueError(f"'{rec.name}' is an analysis. Make it again with: {m.get('command') or 'the same command'}")
    if kind == "shape" or m.get("scripted"):
        raise ValueError(f"'{rec.name}' came from a script. What the script did on the way is not in the result, so run the script again to repeat it.")
    params = {**(m.get("params") or {}), **changes.get("params", {})}
    duration = float(changes.get("duration", rec.duration))
    seed, dt = int(changes.get("seed", m.get("seed", 1))), float(changes.get("dt", m.get("dt", 0.1)))
    if kind == "cell":
        wave = None
        if m.get("waveform"):
            wave = rec.trace("injected")
            if wave is None:
                raise ValueError("This run used a recorded current that was not saved with it, so it cannot be repeated.")
        volts = rec.trace("voltage")
        out = simulate(model_of(m), duration, params=params, stimulus=Stimulus(**(m.get("stimulus") or {})),
                       seed=seed, dt=dt, waveform=wave, traces=volts is not None,
                       sample=volts.dt if volts is not None else None,
                       labels=rec.unit_labels if any(np.ndim(v) for v in params.values()) else None)
        if wave is not None:
            out.traces.append(wave)
    elif kind == "circuit":  # the run holds the whole description, with every change already in it
        out = simulate_circuit(m["circuit"], params=changes.get("params"), duration=duration, seed=seed, dt=dt)
    elif kind == "network":
        out = simulate_network(duration, params=params, seed=seed, dt=dt,
                               lights=[Light(**x) for x in m.get("lights") or []])
    elif kind == "brain":
        if m.get("wiring") != "sketch" and not m.get("matrix"):  # runs from before 0.4
            raise ValueError("This run used your own wiring matrix. Repeat it with the same --wiring file.")
        out = simulate_brain(duration, preset="", params=params, seed=seed, dt=dt,
                             pokes=[Poke(**x) for x in m.get("pokes") or []], lesions=m.get("lesions") or (),
                             overexcited=m.get("overexcited") or (), split=bool(m.get("split")),
                             connectome=unpack(m["matrix"]) if m.get("matrix") else None, wiring_name=m.get("wiring", ""))
    elif kind == "connectome":
        from .connectomes.findings import again

        out = again(rec, rec.home, **{k: v for k, v in changes.items() if k != "params"})
        out.home = rec.home
        out.name = rec.name
        return out
    else:
        raise ValueError(f"'{rec.name}' was not simulated by NeuroLab, so it cannot be repeated from here.")
    sweep = m.get("sweep")
    if sweep and np.ndim(params.get(sweep["name"])):
        out.meta["sweep"] = sweep
    out.meta["preset"] = "" if changes.get("params") else m.get("preset", "")
    out.name = rec.name
    return out


def command_for(rec: Recording) -> str:
    """The terminal command that makes this run again."""
    m = rec.meta
    if m.get("command"):
        return str(m["command"])
    if m.get("source"):
        return f"lab open {m['source']}"
    if m.get("kind") not in ("cell", "network", "brain"):
        return ""
    parts = ["lab sim", str(m["model"])]
    if m.get("preset"):
        parts.append(str(m["preset"]))
    return " ".join(parts + [f"--time {rec.duration:g}", f"--seed {m.get('seed', 1)}"])


def surroundings() -> Dict[str, str]:
    """Versions that could change a result. Nothing that identifies a person."""
    return {"neurolab": __version__, "python": platform.python_version(), "numpy": np.__version__,
            "system": f"{platform.system()} {platform.machine()}"}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower())[:48].strip("-") or "run"


def _as_text(info: Dict[str, Any]) -> str:
    return json.dumps(plain(info), indent=2, ensure_ascii=False) + "\n"


def save_run(rec: Recording, results: Path, *, title: str = "", checks: Optional[List[Any]] = None,
             extra: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None) -> Run:
    """Write the run and its report into a new folder under ``results``."""
    from ..views.report import write_report

    now = now or datetime.now()
    title = title or rec.name
    base = f"{now:%Y-%m-%d_%H%M%S}_{slug(title)}"
    folder, n = Path(results) / base, 2
    while True:
        try:
            folder.mkdir(parents=True, exist_ok=False)
            break
        except FileExistsError:
            folder, n = Path(results) / f"{base}-{n}", n + 1
    numbers = measure(rec)
    info = plain({
        "title": title, "when": now.isoformat(timespec="milliseconds"), "kind": rec.meta.get("kind", ""),
        "model": rec.meta.get("model", ""), "preset": rec.meta.get("preset", ""), "duration_ms": round(rec.duration, 6),
        "command": command_for(rec), "seed": rec.meta.get("seed"), "params": rec.meta.get("params", {}),
        "source": rec.meta.get("source"), "reference": rec.meta.get("reference") or None, "summary": describe(rec, numbers), "numbers": numbers,
        "checks": [c.row for c in checks or []], "notes": rec.meta.get("notes") or [],
        "made_with": surroundings(), **(extra or {}),
    })
    rec.save(folder / "recording.npz")
    (folder / "run.json").write_text(_as_text(info), encoding="utf-8")
    write_report(folder / "report.html", rec, info)
    return Run(folder, info)


def list_runs(results: Path) -> List[Run]:
    """Saved runs, newest first. Folders that are not runs are ignored."""
    found = []
    if Path(results).is_dir():
        for file in Path(results).glob("*/run.json"):
            try:
                info = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(info, dict):
                found.append(Run(file.parent, info))
    return sorted(found, key=lambda r: (str(r.info.get("when", "")), r.folder.name), reverse=True)


def find_run(results: Path, text: str, data: bool = False) -> Run:
    """Find a run by its number in the list, its folder, or part of its name.

    With ``data``, the newest run that holds spikes or signals goes first, so
    that several analyses of one run can follow each other.
    """
    def best(found: List[Run]) -> Run:
        return next((r for r in found if data and r.holds_data), found[0])

    direct = Path(text).expanduser()
    if (direct / "run.json").is_file():
        return Run(direct, json.loads((direct / "run.json").read_text(encoding="utf-8")))
    runs = list_runs(results)
    if not runs:
        raise LookupError("No saved runs yet. Make one with: lab sim izhikevich chattering")
    if text in ("last", "latest"):
        return best(runs)
    if text.isdigit() and len(text) < 5:
        if 1 <= int(text) <= len(runs):
            return runs[int(text) - 1]
        raise LookupError(f"There is no run {text}. The list goes from 1 to {len(runs)}.")
    hits = [r for r in runs if text == r.folder.name] or [r for r in runs if text.lower() in r.folder.name.lower() or text.lower() in r.title.lower()]
    if not hits:
        raise LookupError(f"No saved run matches '{text}'. See them with: lab results")
    return best(hits)


def compare(a: Recording, b: Recording) -> List[Dict[str, Any]]:
    """The same measurements for both, side by side."""
    from .analysis.fit import coincidence

    rows: List[Dict[str, Any]] = []

    def add(name: str, x: Any, y: Any, unit: str = "") -> None:
        change = None
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x:
            change = float(y) / float(x) - 1.0
        rows.append({"name": name, "a": x, "b": y, "unit": unit, "change": change})

    ma, mb = measure(a), measure(b)
    if "regions" in ma and "regions" in mb:
        add("Rhythm", ma["rhythm_hz"], mb["rhythm_hz"], "Hz")
        add("Wave size", ma["amplitude_mv"], mb["amplitude_mv"], "mV")
        add("Regions moving together", ma["coherence"], mb["coherence"])
        return rows
    if ma.get("key") or mb.get("key"):
        left, right = ({k[0]: (k[1], k[2]) for k in m.get("key") or []} for m in (ma, mb))
        for name in [n for n in left if n in right]:
            add(name, left[name][0], right[name][0], left[name][1])
        return rows
    if "population" in ma or "population" in mb:
        pa = ma.get("population") or population_of(a)
        pb = mb.get("population") or population_of(b)
        for key, name, unit in (("rate_hz", "Firing rate", "Hz"), ("isi_cv", "Irregularity (CV)", ""),
                                ("synchrony", "Synchrony", ""), ("rhythm_hz", "Group rhythm", "Hz")):
            add(name, pa[key], pb[key], unit)
        both = [g for g in pa.get("groups") or {} if g in (pb.get("groups") or {})]
        for name in both if len(both) > 1 else []:
            add(f"{name}, firing rate", pa["groups"][name], pb["groups"][name], "Hz")
        return rows
    ra, rb = ma.get("neurons") or [], mb.get("neurons") or []
    if len(ra) == len(rb) > 3:
        # Many neurons: one line each, with the pattern only where it changed.
        for x, y in list(zip(ra, rb))[:24]:
            add(f"{x['label']}, firing rate", x["rate_hz"], y["rate_hz"], "Hz")
            if x["pattern"] != y["pattern"]:
                add(f"{x['label']}, pattern", x["pattern"], y["pattern"])
        return rows
    for i in range(min(len(ra), len(rb), 8)):
        x, y = ra[i], rb[i]
        tag = f" ({x['label']})" if len(ra) > 1 else ""
        add("Pattern" + tag, x["pattern"], y["pattern"])
        add("Spikes" + tag, x["spikes"], y["spikes"])
        add("Firing rate" + tag, x["rate_hz"], y["rate_hz"], "Hz")
        add("Irregularity (CV)" + tag, x["isi_cv"], y["isi_cv"])
        add("First spike" + tag, x["first_spike_ms"], y["first_spike_ms"], "ms")
    if ra and rb and len(ra) == len(rb) == 1:
        score = coincidence(b.train(0), a.train(0), max(a.duration, b.duration))
        rows.append({"name": "Spike timing match (1 is identical)", "a": 1.0, "b": score, "unit": "", "change": None})
    return rows


def population_of(rec: Recording) -> Dict[str, Any]:
    from .analysis.measure import population
    return population(rec)
