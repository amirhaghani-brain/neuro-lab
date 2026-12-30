"""The brain workshop: build a brain from measurements, and find out how real it is.

It joins NeuroLab's other tools. Measured wiring goes into the whole-brain
model, a simulated scanner looks at it, and the result is held against the fMRI
and the brain waves of real people. A region can then be rebuilt from spiking
neurons that copy real human ones.
"""

from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from . import brain, scanner
from ..files import opendata
from ..analysis import panels
from ..language.custom import a_number, check_keys, read_toml
from ..analysis.measure import spectrum
from ..recording import Recording, Trace
from ..together import run_all

TOP = ("name", "about", "wiring", "state", "compare")
WIRING = ("from", "scale", "bridge")
COMPARE = ("function", "rhythm", "minutes")
SCALES = ("root", "log", "count")
STEP = 10.0  # ms between two values handed to the scanner
BACK = ("O1", "Oz", "O2")
Progress = Optional[Callable[[float], None]]


# -- the recipe -------------------------------------------------------------------------------------


@dataclass
class Recipe:
    name: str
    about: str = ""
    source: str = "hcp"
    scale: str = "root"
    bridge: float = 0.6
    preset: str = "rest"
    params: Dict[str, float] = field(default_factory=lambda: {"coupling": 75.0})
    function: str = "hcp"
    rhythm: str = "eeg-rest"
    minutes: float = 8.0
    file: Optional[Path] = None

    def __post_init__(self) -> None:
        if self.preset == "rest":  # measured wiring is denser than the sketch, so its resting state has other inputs
            self.params = {"drive": 40.0, "back": 170.0, "noise": 70.0, **self.params}

    @property
    def needs(self) -> List[str]:
        """Open data sets that it uses."""
        return [n for n in dict.fromkeys((self.source, self.function, self.rhythm)) if n in opendata.DATASETS]


def measured_brain() -> Recipe:
    """The recipe you get without writing one."""
    return Recipe("Measured brain", "Wiring from diffusion MRI of healthy adults, at rest with the eyes closed.")


def read_recipe(path: Path) -> Recipe:
    path = Path(path)
    data = read_toml(path.read_text(encoding="utf-8-sig"), path.name)
    check_keys(data, TOP, path.name)
    wiring, state, compare = (dict(data.get(k) or {}) for k in ("wiring", "state", "compare"))
    check_keys(wiring, WIRING, f"{path.name}, wiring")
    check_keys(compare, COMPARE, f"{path.name}, compare")
    check_keys(state, ("preset", *[p.name for p in brain.PARAMS]), f"{path.name}, state")
    scale = str(wiring.get("scale", "root"))
    if scale not in SCALES:
        raise ValueError(f"{path.name}, wiring: scale should be one of {', '.join(SCALES)}")
    bridge = a_number(wiring.get("bridge", 0.0), f"{path.name}, wiring: bridge")
    if not 0 <= bridge <= 1:
        raise ValueError(f"{path.name}, wiring: bridge goes from 0 to 1")
    minutes = a_number(compare.get("minutes", 8), f"{path.name}, compare: minutes")
    if not 1 <= minutes <= 10:
        raise ValueError(f"{path.name}, compare: minutes goes from 1 to 10")

    def place(value: Any) -> str:
        """Files are looked for next to the recipe first, then in the workspace."""
        text = str(value or "")
        if not text or text in opendata.DATASETS or text == "sketch":
            return text
        for base in (path.parent, path.parent.parent, Path.cwd()):
            if (base / text).is_file():
                return str((base / text).resolve())
        raise ValueError(f"{path.name}: there is no file or data set called '{text}'. Data sets: {', '.join(opendata.DATASETS)}")

    preset = str(state.pop("preset", "rest"))
    brain.preset(preset)
    return Recipe(str(data.get("name") or path.stem), str(data.get("about") or ""), place(wiring.get("from", "hcp")), scale, bridge, preset,
                  {k: a_number(v, f"{path.name}, state: {k}") for k, v in state.items()}, place(compare.get("function")),
                  place(compare.get("rhythm")), minutes, path)


def with_values(text: str, section: str, values: Mapping[str, float]) -> str:
    """The recipe's text with some numbers replaced. Comments and everything else stay as they are."""
    lines = text.splitlines()
    head = next((i for i, line in enumerate(lines) if line.strip().split("#")[0].strip() == f"[{section}]"), None)
    if head is None:
        lines += ["", f"[{section}]"]
        head = len(lines) - 1
    end = next((i for i in range(head + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for key, value in values.items():
        shown = f'"{value}"' if isinstance(value, str) else f"{value:g}"
        for i in range(head + 1, end):
            found = re.match(rf"^(\s*{re.escape(key)}\s*=\s*)([^#]*?)(\s*#.*)?$", lines[i])
            if found:
                lines[i] = found.group(1) + shown + (found.group(3) or "")
                break
        else:
            last = max([i for i in range(head, end) if lines[i].strip() and not lines[i].lstrip().startswith("#")], default=head)
            lines.insert(last + 1, f"{key} = {shown}")
            end += 1
    return "\n".join(lines) + "\n"


# -- wiring -------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def twins() -> Tuple[Tuple[int, int], ...]:
    """Each cortical region on the left with its mirror image on the right."""
    where = {(r.name, r.side): r.index for r in brain.regions()}
    return tuple((r.index, where[(r.name, "R")]) for r in brain.regions() if r.side == "L" and r.lobe != "Deep")


def wiring_of(recipe: Recipe) -> np.ndarray:
    """The 76 x 76 strengths that the recipe asks for."""
    if recipe.source == "sketch":
        out = brain.sketch_connectome()
    elif recipe.source == "hcp":
        fibres = opendata.hcp()[0]  # the logarithm of the count
        out = {"log": fibres.copy(), "root": np.expm1(fibres / 2.0), "count": np.expm1(fibres)}[recipe.scale]
    elif recipe.source in opendata.DATASETS:
        raise ValueError(f"'{recipe.source}' holds no wiring. Use hcp, sketch or a file")
    else:
        out = brain.read_connectome(Path(recipe.source))
    if recipe.bridge:
        top = float(out.max())
        for a, b in twins():
            out[a, b] = out[b, a] = max(out[a, b], recipe.bridge * top)
    np.fill_diagonal(out, 0.0)
    return out


def function_of(recipe: Recipe) -> Optional[np.ndarray]:
    if not recipe.function:
        return None
    if recipe.function == "hcp":
        return opendata.hcp()[1]
    if recipe.function in opendata.DATASETS:
        raise ValueError(f"'{recipe.function}' holds no table of which regions work together. Use hcp or a file")
    path = Path(recipe.function)
    return brain.read_connectome(path) if path.suffix in (".csv", ".npy") else None


# -- brain waves of a person ----------------------------------------------------------------------------


def eeg_of(recipe: Recipe) -> Optional[Recording]:
    from ..files.importer import open_recording

    if not recipe.rhythm:
        return None
    if recipe.rhythm in opendata.DATASETS:
        data = opendata.need(recipe.rhythm)
        if "eyes-closed.edf" not in [f.name for f in data.files]:
            raise ValueError(f"'{recipe.rhythm}' holds no recording at rest. Use eeg-rest or your own file")
        return open_recording(data.path("eyes-closed.edf"))
    return open_recording(Path(recipe.rhythm))


def back_waves(rec: Recording) -> Tuple[np.ndarray, float, str]:
    """The waves over the back of the head, against the average of all electrodes: (one signal, step in ms, which electrodes)."""
    trace = next((t for t in rec.traces if t.name == "eeg"), None) or (rec.traces[0] if rec.traces else None)
    if trace is None:
        raise ValueError(f"{rec.name} holds no brain waves")
    data = trace.data - trace.data.mean(axis=0) if trace.data.shape[0] > 8 else trace.data
    pick = [i for i, label in enumerate(trace.labels) if scanner.place_of(label) in BACK]
    names = ", ".join(trace.labels[i] for i in pick) if pick else "the first channel"
    return data[pick or [0]].mean(axis=0), trace.dt, names


def share_spectrum(signal: np.ndarray, dt: float, low: float = 2.0, high: float = 40.0) -> Tuple[np.ndarray, np.ndarray]:
    """Percent of the power between two frequencies, for each Hz. This puts volts of a scalp and of a model on one scale."""
    freqs, power = spectrum(signal, dt)
    keep = (freqs >= low) & (freqs <= high)
    step = freqs[1] - freqs[0]
    return freqs[keep], 100.0 * power[keep] / max(float(power[keep].sum() * step), 1e-30)


def alpha_peak(signal: np.ndarray, dt: float) -> float:
    """The strongest frequency between 6 and 14 Hz, to a fraction of a hertz."""
    freqs, power = share_spectrum(signal, dt)
    band = np.flatnonzero((freqs >= 6) & (freqs <= 14))
    k = int(band[np.argmax(power[band])])
    if 0 < k < freqs.size - 1:  # the top of the parabola through the three highest points
        a, b, c = np.log(power[k - 1:k + 2] + 1e-30)
        bend = a - 2 * b + c
        return float(freqs[k] + (0.5 * (a - c) / bend if bend < 0 else 0.0) * (freqs[1] - freqs[0]))
    return float(freqs[k])


def _back_regions() -> List[int]:
    return [brain.find_region(f"{side} {name}").index for side in ("left", "right") for name in ("lateral occipital", "cuneus", "pericalcarine", "lingual")]


# -- the scan -------------------------------------------------------------------------------------------


def _scan(job: Tuple[Any, ...]) -> Dict[str, np.ndarray]:
    """Simulate minutes of rest and look at it with a scanner. Runs in a process of its own. A job may end with regions to switch off."""
    matrix, preset, params, minutes, seed, *lost = job
    rec = brain.simulate_brain(minutes * 60_000.0, preset=preset, params=params, seed=seed, connectome=matrix, sample=STEP, rates=True, lesions=lost[0] if lost else ())
    blood = scanner.bold(rec.trace("firing").data, STEP)
    activity = rec.trace("activity").data
    return {"together": scanner.together(blood), "blood": blood, "waves": activity[_back_regions()][:, : int(120_000 / STEP)],
            "size": activity.std(axis=1)}


def scans(jobs: Sequence[Tuple[Any, ...]], progress: Progress = None) -> List[Dict[str, np.ndarray]]:
    """Run several scans side by side, on as many processors as there are."""
    return run_all(_scan, jobs, progress)


# -- build ------------------------------------------------------------------------------------------------


@dataclass
class Built:
    """A finished brain: what it is made of, and how close it came."""

    recipe: Recipe
    wiring: np.ndarray
    params: Dict[str, float]
    result: Recording


def set_tempo(recipe: Recipe, wiring: np.ndarray, goal: float, seed: int) -> Tuple[Dict[str, float], float]:
    """Speed the circuits up or down until their rhythm at the back of the head is the person's."""
    params = brain.resolve(recipe.preset, recipe.params)
    found = 0.0
    for _ in range(3):
        rec = brain.simulate_brain(40_000, preset="", params=params, seed=seed, connectome=wiring)
        found = alpha_peak(rec.trace("activity").data[_back_regions()].mean(axis=0), rec.trace("activity").dt)
        if abs(found - goal) < 0.15:
            break
        params["tempo"] = float(np.clip(params["tempo"] * goal / found, 0.5, 1.8))
    return params, found


def build(recipe: Recipe, *, seed: int = 1, minutes: Optional[float] = None, progress: Progress = None) -> Built:
    """Follow the recipe, then measure the result against real people."""
    tell = progress or (lambda _: None)
    minutes = minutes or recipe.minutes
    wiring = wiring_of(recipe)
    real = function_of(recipe)
    person = eeg_of(recipe)
    params = brain.resolve(recipe.preset, recipe.params)
    waves = goal = None
    if person is not None:
        waves = back_waves(person)
        goal = alpha_peak(waves[0], waves[1])
        params, _ = set_tempo(recipe, wiring, goal, seed)
    tell(0.1)
    jobs = [(wiring, "", params, minutes, seed), (wiring, "", params, minutes, seed + 1)]
    sketch = real is not None and recipe.source != "sketch"
    if sketch:
        jobs.append((brain.sketch_connectome(), "", params, minutes, seed))
    looks = scans(jobs, lambda done: tell(0.1 + 0.88 * done))
    mine = (looks[0]["together"] + looks[1]["together"]) / 2.0
    pairs = scanner.cortex_pairs()
    key: List[List[Any]] = []
    said: List[str] = []
    shown: List[Dict[str, Any]] = []
    data: Dict[str, Any] = {"params": params, "recipe": {k: v for k, v in vars(recipe).items() if k != "file"}}
    if real is not None:
        score = scanner.match(mine, real, pairs)
        single = [scanner.match(look["together"], real, pairs) for look in looks[:2]]
        wire_only = scanner.match(np.log1p(wiring), real, pairs)
        key += [["Match with fMRI", score, "1 is perfect. The fMRI table has its negative correlations set to zero"], ["The wiring alone, without a simulation", wire_only, ""]]
        said.append(f"Its regions rise and fall together much like those of real people: the match with fMRI is {score:.2f}, where 1 is perfect."
                    if score > 0.45 else f"Its regions rise and fall together a little like those of real people: the match with fMRI is {score:.2f}, where 1 is perfect.")
        if sketch:
            before = scanner.match(looks[2]["together"], real, pairs)
            key.append(["The same brain with the sketched wiring", before, ""])
            data["sketch"] = before
            said.append(f"The same settings with NeuroLab's sketched wiring give {before:.2f}, and the measured wiring by itself, without any simulation, gives {wire_only:.2f}.")
        data.update(score=score, single=single, wiring_only=wire_only)
        both = pairs | pairs.T
        fit = [None if r.lobe == "Deep" else scanner.match(mine[r.index][None], real[r.index][None], both[r.index][None]) for r in brain.regions()]
        data["regions"] = [None if v is None else round(v, 3) for v in fit]
        shown += _function_panels(mine, real, pairs, score, fit)
    if waves is not None and person is not None:
        ours = np.concatenate([looks[0]["waves"].mean(axis=0), looks[1]["waves"].mean(axis=0)])
        found = alpha_peak(ours, STEP)
        f1, p1 = share_spectrum(waves[0], waves[1])
        f2, p2 = share_spectrum(ours, STEP)
        inside = [float(p[(f >= 8) & (f <= 13)].sum() * (f[1] - f[0])) for f, p in ((f1, p1), (f2, p2))]
        key += [["Rhythm at the back of the head", found, "Hz"], ["The same in the person", goal, "Hz"]]
        data.update(rhythm=found, rhythm_person=goal, alpha_share=inside)
        said.append(f"At the back of the head it has a rhythm of {found:.1f} Hz, set to the {goal:.1f} Hz of the person in the EEG recording.")
        shown.append(panels.xy("Brain waves at the back of the head", [
            panels.line("model", f2, p2), panels.line(f"person ({waves[2]})", f1, p1)], "Frequency (Hz)", "% of the power, per Hz",
            note=f"Between 8 and 13 Hz lies {inside[1]:.0f}% of the model's power and {inside[0]:.0f}% of the person's. The model was only given the "
                 f"place of the peak, so its height and the slow waves are free to differ."))
    shown.append(_links_panel(wiring))
    result = panels.analysis(
        recipe.name, said or [f"{recipe.name} was simulated for {minutes:g} minutes. The recipe names nothing to compare it with."], shown, key=key,
        notes=notes_of(recipe, single if real is not None else None), tool="brain build", seed=seed, data=data,
        reference="; ".join(dict.fromkeys([brain.REFERENCE, *[opendata.DATASETS[n].cite for n in recipe.needs]])),
        traces=[Trace("blood", looks[0]["blood"], 1000.0, "", [r.title for r in brain.regions()])], duration=minutes * 60_000.0)
    result.meta.update(matrix=brain.pack(wiring))
    tell(1.0)
    return Built(recipe, wiring, params, result)


def story(built: Built) -> Dict[str, Any]:
    """What the 3D page says about this brain: its score, and what is measured in it."""
    found, recipe = built.result.meta["data"], built.recipe
    facts = []
    if "score" in found:
        facts.append({"label": "Regions that work together", "value": f"{found['score']:.2f}", "about": "match with fMRI of real people, 1 is perfect",
                      "part": max(0.0, found["score"]), "before": max(0.0, found["sketch"]) if "sketch" in found else None})
    if "rhythm" in found:
        facts.append({"label": "Rhythm at the back", "value": f"{found['rhythm']:.1f} Hz", "about": f"{found['rhythm_person']:.1f} Hz in a real person"})
    return {"title": recipe.name, "params": built.params, "state": recipe.preset, "facts": facts, "regions": found.get("regions"),
            "measured": recipe.source == "hcp", "notes": built.result.meta["notes"][: 2 if recipe.bridge else 1],
            "cite": [opendata.DATASETS[n].cite for n in recipe.needs]}


def _function_panels(mine: np.ndarray, real: np.ndarray, pairs: np.ndarray, score: float, fit: Sequence[Optional[float]]) -> List[Dict[str, Any]]:
    rs = brain.regions()
    lobes = ["Frontal", "Cingulate", "Parietal", "Temporal", "Occipital", "Insula", "Deep"]
    order = sorted(range(len(rs)), key=lambda i: (rs[i].side != "L", lobes.index(rs[i].lobe), -rs[i].center[1]))
    names = [rs[i].title for i in order]
    grid = np.ix_(order, order)
    x, y = real[pairs], mine[pairs]
    out = [
        panels.heat("Real people: which regions rise and fall together", real[grid], z="correlation", x_names=names, y_names=names,
                    limits=(0, float(np.percentile(real[pairs], 98))), note="Average of healthy adults in an fMRI scanner."),
        panels.heat("This brain, seen with the same kind of scanner", mine[grid], z="correlation", x_names=names, y_names=names,
                    limits=(0, float(np.percentile(mine[pairs], 98))), note="Firing rates turned into the slow blood signal that a scanner sees."),
        panels.xy("Every pair of cortical regions", [panels.line("one pair", x, y, style="dots", labels=[
            f"{rs[a].title}, {rs[b].title.lower()}" for a, b in zip(*np.nonzero(pairs))])], "In real people", "In this brain",
            note=f"{x.size:,} pairs. If the model were perfect they would lie on a rising line. The match is their correlation, {score:.2f}."),
    ]
    each = [(r.title, v) for r, v in zip(rs, fit) if v is not None]
    each.sort(key=lambda p: -p[1])
    out.append(panels.bars("Where it works, and where it does not", [n for n, _ in each[:8]] + ["…"] + [n for n, _ in each[-8:]],
                           [v for _, v in each[:8]] + [np.nan] + [v for _, v in each[-8:]], "match of that region's partners",
                           note="The eight best and the eight worst regions."))
    return out


def _links_panel(wiring: np.ndarray, most: int = 15) -> Dict[str, Any]:
    rs = brain.regions()
    scaled = brain.balance(wiring)
    both = np.triu(np.maximum(scaled, scaled.T), 1)
    top = np.argsort(both, axis=None)[::-1][:most]
    rows = [[rs[i].title, rs[j].title, float(both[i, j]), round(float(brain.distances()[i, j]))] for i, j in zip(*np.unravel_index(top, both.shape))]
    return panels.table("The strongest links in it", ["Region", "Region ", "Strength", "Distance (mm)"], rows,
                        note=f"{int((both > 0).sum()):,} of {len(rs) * (len(rs) - 1) // 2:,} pairs are linked. The average region receives a total of 1.")


def notes_of(recipe: Recipe, single: Optional[Sequence[float]] = None) -> List[str]:
    """What is measured in this brain, and what is assumed."""
    out = []
    if recipe.source == "hcp":
        out.append("Measured: which regions are linked and how strongly, as an average of healthy young adults (HCP, diffusion MRI). "
                   "It shows no direction, and counts of traced fibres are not counts of real ones.")
    elif recipe.source == "sketch":
        out.append("Assumed: the wiring is NeuroLab's sketch from textbook facts.")
    else:
        out.append(f"The wiring comes from your file, {Path(recipe.source).name}.")
    if recipe.bridge:
        out.append(f"Assumed: every region is linked with its mirror image by at least {recipe.bridge:g} times the strongest link, because MRI misses many crossing fibres.")
    out.append("Assumed: every region is the same small circuit (Jansen & Rit 1995), and signals travel in straight lines at one speed.")
    if single is not None:
        out.append(f"Two scans of this brain with different random input match at {min(single):.2f} and {max(single):.2f}; the score uses their average.")
    out.append("This is a model of an average brain, not of a person. Do not use it for medical decisions.")
    return out


# -- tune and learn ------------------------------------------------------------------------------------------


def halves(seed: int = 0) -> Tuple[np.ndarray, np.ndarray]:
    """Split the pairs of cortical regions by chance: one half to learn from, one half to be tested on."""
    pairs = scanner.cortex_pairs()
    coin = np.random.default_rng([20_261, seed]).random(pairs.shape) < 0.5
    return pairs & coin, pairs & ~coin


def tune(recipe: Recipe, *, seed: int = 1, minutes: float = 4.0, progress: Progress = None) -> Tuple[Dict[str, Dict[str, float]], Recording]:
    """Search for the coupling and the bridge that match fMRI best. Returns the new values and what was found."""
    real = function_of(recipe)
    if real is None:
        raise ValueError("Tuning needs something to aim at. Add function = \"hcp\" to the [compare] part of the recipe")
    study, exam = halves(seed)
    bridges = [0.0, 0.3, 0.6, 0.9] if recipe.source != "sketch" else [recipe.bridge]
    couplings = [30.0, 45.0, 60.0, 75.0, 90.0]
    jobs, spots = [], []
    for b in bridges:
        matrix = wiring_of(Recipe(**{**vars(recipe), "bridge": b}))
        for c in couplings:
            jobs.append((matrix, recipe.preset, {**recipe.params, "coupling": c}, minutes, seed))
            spots.append((b, c))
    looks = scans(jobs, progress)
    scores = np.array([scanner.match(look["together"], real, study) for look in looks])
    best = int(np.argmax(scores))
    bridge, coupling = spots[best]
    honest = scanner.match(looks[best]["together"], real, exam)
    grid = scores.reshape(len(bridges), len(couplings))
    result = panels.analysis(
        f"{recipe.name}, tuned", [f"Coupling {coupling:g} and bridge {bridge:g} match fMRI best: {scores[best]:.2f} on the pairs used to choose them.",
                                  f"On the other half of the pairs, which played no part in the choice, the match is {honest:.2f}."],
        [panels.heat("Match with fMRI for every setting", grid, "Coupling between regions", "Bridge between mirror images", "match", xs=couplings,
                     ys=bridges, x_names=[f"{c:g}" for c in couplings], y_names=[f"{b:g}" for b in bridges])],
        key=[["Coupling", coupling, ""], ["Bridge", bridge, ""], ["Match on pairs used to choose", float(scores[best]), ""],
             ["Match on pairs never used", honest, ""]],
        notes=[f"Each setting was simulated for {minutes:g} minutes. Differences below about 0.03 are chance."], tool="brain tune", seed=seed,
        data={"coupling": coupling, "bridge": bridge, "study": float(scores[best]), "exam": honest})
    return {"state": {"coupling": coupling}, "wiring": {"bridge": bridge}}, result


def learn(recipe: Recipe, *, rounds: int = 6, seed: int = 1, minutes: float = 3.0, speed: float = 0.12, progress: Progress = None,
          ) -> Tuple[np.ndarray, Recording]:
    """Let every measured link grow or shrink until the regions move together as they do in people.

    Paths computed from MRI say little about how strongly they act. This asks which strengths would explain the fMRI,
    in small steps. Only half of the pairs may teach; the other half is the exam. No link is added where MRI saw none.
    """
    real = function_of(recipe)
    if real is None:
        raise ValueError("Learning needs something to learn from. Add function = \"hcp\" to the [compare] part of the recipe")
    study, exam = halves(seed)
    both = study | study.T
    pairs = scanner.cortex_pairs() | scanner.cortex_pairs().T
    start = brain.balance(wiring_of(recipe))
    links = start.copy()
    best, kept, trail = -1.0, links, []
    for k in range(rounds + 1):
        jobs = [(links, recipe.preset, dict(recipe.params), minutes, 1000 * k + seed + s) for s in range(4)]
        mine = np.mean([look["together"] for look in scans(jobs, lambda done, k=k: progress and progress((k + done) / (rounds + 1)))], axis=0)
        trail.append((scanner.match(mine, real, study), scanner.match(mine, real, exam)))
        if trail[-1][0] > best:
            best, kept, at = trail[-1][0], links, k
        if k == rounds:
            break
        gap = (real - real[pairs].mean()) / real[pairs].std() - (mine - mine[pairs].mean()) / max(mine[pairs].std(), 1e-9)
        step = np.where(both & (start > 0), speed * np.clip(gap, -2, 2), 0.0)
        links = np.clip(links * (1.0 + step), 0.1 * start, 6.0 * start)
        links = brain.balance((links + links.T) / 2.0)
    was, now = trail[0][1], trail[at][1]
    rs = brain.regions()
    change = np.where(start > 0, kept / np.where(start > 0, start, 1.0), 1.0)
    rank = [k for k in np.argsort(np.abs(np.log(np.triu(change, 1) + np.tril(np.ones_like(change)))), axis=None)[::-1][:15]]
    rows = [[rs[i].title, rs[j].title, float(start[i, j]), float(kept[i, j]), f"{change[i, j]:.2f} times"] for i, j in zip(*np.unravel_index(rank, change.shape))]
    steps = list(range(len(trail)))
    result = panels.analysis(
        f"{recipe.name}, after learning",
        [f"Learning raised the match with fMRI from {was:.2f} to {now:.2f} on pairs of regions that it never learned from."
         if now > was + 0.02 else f"Learning did not help: on pairs it never learned from, the match went from {was:.2f} to {now:.2f}.",
         f"The best round was number {at} of {rounds}."],
        [panels.xy("Match with fMRI after each round", [
            panels.line("pairs it learned from", steps, [a for a, _ in trail], style="both"),
            panels.line("pairs it never saw", steps, [b for _, b in trail], style="both")], "Round", "Match (1 is perfect)"),
         panels.table("The links that changed most", ["Region", "Region ", "Before", "After", "Change"], rows)],
        key=[["Before, on unseen pairs", was, ""], ["After, on unseen pairs", now, ""], ["After, on pairs it learned from", best, ""]],
        notes=["The learned strengths explain the fMRI in this model. They are not measurements of synapses.",
               "The real table is one average over many people, so the exam pairs are new pairs, not new people."],
        tool="brain learn", seed=seed, data={"before": was, "after": now, "trail": trail})
    return kept, result


def lesion(recipe: Recipe, names: Sequence[str], *, repeats: int = 6, minutes: float = 4.0, seed: int = 1, progress: Progress = None) -> Recording:
    """Cut regions out of a brain and see what changes elsewhere, beyond what changes from one scan to the next."""
    places = brain.regions()
    gone = sorted({brain.find_region(n).index for n in names})
    if not gone or len(gone) > 20:
        raise ValueError("Name between 1 and 20 regions to take out")
    if repeats < 4:
        raise ValueError("It takes 4 scans or more of each brain to tell a change from chance")
    whole = wiring_of(recipe)
    jobs = [(whole, recipe.preset, dict(recipe.params), minutes, seed + k, lost) for lost in ((), tuple(names)) for k in range(repeats)]
    looks = scans(jobs, progress)
    stay = np.setdiff1d(np.arange(len(places)), gone)
    n = stay.size
    off = ~np.eye(n, dtype=bool)
    links = np.array([look["together"][np.ix_(stay, stay)] for look in looks])
    z = np.arctanh(np.clip(links, -0.999, 0.999)) * off  # so that a change means the same for weak and for strong links

    # Mix the two sets of scans up in every way there is. Without any effect, the true order would be one like any other.
    tries = _mixes(repeats, seed)
    each = np.empty((len(tries), n))
    for k, first in enumerate(tries):
        d = z[first].mean(axis=0) - z[~first].mean(axis=0)
        each[k] = (d * d).sum(axis=1)
    total = each.sum(axis=1)
    chance = float((total >= total[0] - 1e-9).mean())
    times = float(total[0] / total.mean())
    score = (each - each.mean(axis=0)) / np.maximum(each.std(axis=0), 1e-12)
    limit = float(np.quantile(score.max(axis=1), 0.95))
    real = np.flatnonzero(score[0] > limit)
    change = links[repeats:].mean(axis=0) - links[:repeats].mean(axis=0)
    drift = change.sum(axis=1) / (n - 1)
    direct = whole[np.ix_(stay, gone)].sum(axis=1) / float(whole.max())
    titles = [places[i].title for i in stay]
    what = " and ".join(places[i].title[0].lower() + places[i].title[1:] for i in gone)
    order = np.argsort(-score[0])
    sure = chance < 0.05
    odds = f"{chance:.3f}" if chance >= 0.001 else "under 0.001"
    said = [f"Without the {what}, the pattern of which regions move together changes {'more than chance explains' if sure else 'no more than it does by chance'} (p = {odds}).",
            (("The change is most certain at " if sure else "Still, one place stands out: " if real.size == 1 else "Still, some places stand out: ") +
             ", ".join(titles[i] for i in order[:3] if i in set(real)) + "." if real.size else
             "It is spread over many regions, and none of them stands out by itself." if sure else
             "This brain can do without it, or it takes more scans to see the loss: --repeats 12."),
            f"{places[stay[real[0]]].title} had next to no direct link to it, so the loss came through others." if real.size == 1 and direct[real[0]] < 0.02 else ""]
    top = order[:12]
    at = np.unravel_index(np.argsort(-np.abs(np.triu(z[repeats:].mean(axis=0) - z[:repeats].mean(axis=0), 1)), axis=None)[:15], (n, n))
    shown = [panels.bars("Where the change is most certain", [titles[i] for i in top], [score[0][i] for i in top], "standard deviations above chance", line_at=limit,
                         line_label=f"the limit for {n} regions at once", note="How much the links of each region changed, compared with what changes when nothing was taken out."),
             panels.xy("Direct links do not tell everything", [
                 panels.line("regions", direct, score[0], style="dots", labels=titles)], "Strength of its direct links to what was lost", "Standard deviations above chance",
                 marks=[{"y": limit, "label": "limit"}], note="Each dot is a region. Dots high up at the left changed without a direct link."),
             panels.heat("What changed between every two regions", change, "", "", "change of the correlation", x_names=titles, y_names=titles, diverging=True,
                         note=f"Average over {repeats} scans of each brain. Single squares are mostly chance; look for stripes."),
             panels.table("The pairs that changed most", ["One", "Other", "Before", "After"], [
                 [titles[a], titles[b], float(links[:repeats, a, b].mean()), float(links[repeats:, a, b].mean())] for a, b in zip(*at)],
                 note="The largest of 2,775 differences are large by luck too. Take them as a place to look.")]
    return panels.analysis(f"{recipe.name} without {what}", said, shown,
                           key=[["Change against chance", times, "times"], ["Luck does that in", 100 * chance, "% of cases"], ["Regions that change for sure", int(real.size), f"of {n}"]],
                           notes=[f"Each brain was scanned {repeats} times for {minutes:g} minutes. The test mixes the scans of both brains in {len(tries):,} ways.",
                                  "The limit for single regions allows one false alarm in 20 studies like this one, over all regions together.",
                                  "The rest of this brain does not learn or repair itself. A living one does, over days and months."],
                           reference="Alstott et al. 2009, PLoS Comput. Biol. 5:e1000408 (lesions in a model of the brain); Aerts et al. 2016, Brain 139:3063-3083", tool="brain lesion", seed=seed,
                           data={"lost": [places[i].title for i in gone], "p": chance, "times": times, "regions": titles, "score": score[0], "limit": limit, "drift": drift, "direct": direct,
                                 "changed": [titles[i] for i in real]})


def _mixes(repeats: int, seed: int, most: int = 2000) -> np.ndarray:
    """Ways to put twice ``repeats`` scans into two equal sets. The first one is the true way."""
    n = 2 * repeats
    true = np.arange(n) >= repeats
    if math.comb(n, repeats) <= most:
        rows = [np.isin(np.arange(n), c) for c in itertools.combinations(range(n), repeats)]
        rows.sort(key=lambda r: not np.array_equal(r, true))
        return np.array(rows)
    rng = np.random.default_rng(seed)
    return np.array([true, *[rng.permutation(true) for _ in range(most - 1)]])


def write_wiring(path: Path, matrix: np.ndarray) -> None:
    """A table with the names of the regions, which ``lab sim brain --wiring`` and a recipe can read."""
    ids = [r.id for r in brain.regions()]
    lines = [",".join(["", *ids]), *[",".join([name, *[f"{v:.6g}" for v in row]]) for name, row in zip(ids, matrix)]]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# -- zoom into one region --------------------------------------------------------------------------------------


def zoom(recipe: Recipe, region: str, *, exciting: int = 400, inhibiting: int = 100, duration: float = 4000.0, seed: int = 1, rate: float = 4.0,
         progress: Progress = None) -> Recording:
    """Rebuild one region from spiking neurons that copy human ones, and let the rest of the brain talk to it."""
    from ..neurons import human
    from ..networks.circuit import complete, simulate_circuit

    tell = progress or (lambda _: None)
    place = brain.find_region(region)
    cells = {True: human.draw(exciting, True, place.lobe), False: human.draw(inhibiting, False, place.lobe)}
    # 1. The whole brain first. What reaches this region from the others is what will drive the neurons.
    wiring = wiring_of(recipe)
    params = brain.resolve(recipe.preset, recipe.params)
    whole = brain.simulate_brain(duration, preset="", params=params, seed=seed, connectome=wiring, wiring_name=recipe.source, sample=2.0, rates=True)
    scaled = brain.balance(wiring)
    firing = whole.trace("firing").data
    lag = np.rint(brain.distances()[place.index] / params["speed"] / 2.0).astype(int)
    arriving = np.zeros(firing.shape[1])
    for j in np.flatnonzero(scaled[place.index]):
        arriving += scaled[place.index, j] * np.concatenate([np.full(lag[j], firing[j, 0]), firing[j]])[: firing.shape[1]]
    drive = params["drive"] + params["back"] * brain.back_to_front()[place.index] + params["coupling"] * arriving
    profile = [round(float(v), 4) for v in drive / drive.mean()]
    tell(0.2)

    spec = {
        "name": f"{place.title}, from single neurons",
        "about": f"{exciting + inhibiting} neurons that copy human ones, driven by what reaches the {place.title.lower()} in {recipe.name}.",
        "reference": human.REFERENCE, "time": duration, "dt": 0.1,
        "groups": {
            "E": {"neuron": "adex", "count": exciting, "each": human.as_adex(cells[True]), "scatter": 8},
            "I": {"neuron": "adex", "count": inhibiting, "each": human.as_adex(cells[False]), "scatter": 8}},
        "background": {"rest_of_brain": {"to": "all", "receptor": "ampa", "rate": 2000, "weight": 1.5, "profile": profile, "every": 2.0}},
        "synapses": {
            "EE": {"from": "E", "to": "E", "receptor": "ampa", "chance": 0.1, "weight": 0.6, "delay": 1.5},
            "EI": {"from": "E", "to": "I", "receptor": "ampa", "chance": 0.3, "weight": 1.0, "delay": 1.0},
            "IE": {"from": "I", "to": "E", "receptor": "gaba", "chance": 0.3, "weight": 3.0, "delay": 1.0},
            "II": {"from": "I", "to": "I", "receptor": "gaba", "chance": 0.3, "weight": 2.0, "delay": 1.0}},
        "record": {"voltage": 3}}
    network = complete(spec, "zoom")
    # 2. One unknown is left: how strongly the outside world pushes. Set it so that exciting cells fire as in a waking cortex.
    low, high, weight = 0.2, 12.0, 1.5
    for k in range(7):
        trial = simulate_circuit(network, params={"rest_of_brain.weight": weight}, duration=700.0, seed=seed)
        got = float(((trial.spike_ids < exciting) & (trial.spike_times > 200)).sum()) / exciting / 0.5
        if abs(got - rate) < 0.15 * rate:
            break
        low, high = (weight, high) if got < rate else (low, weight)
        weight = (low + high) / 2.0 if high < 12.0 else min(12.0, weight * 1.6)
        tell(0.2 + 0.05 * k)
    rec = simulate_circuit(network, params={"rest_of_brain.weight": weight}, duration=duration, seed=seed, progress=lambda d: tell(0.55 + 0.42 * d))
    # 3. Does the crowd of cells do what the smooth model of the region does?
    count = int(duration / 5.0)
    crowd = np.histogram(rec.spike_times[rec.spike_ids < exciting], bins=count, range=(0, duration))[0] / exciting / 0.005
    clock = (np.arange(count) + 0.5) * 5.0
    times = whole.trace("firing").times
    pushed = np.interp(clock, times, drive)
    smooth = lambda x: np.convolve(x, np.ones(5) / 5.0, mode="same")  # noqa: E731 - 25 ms, about the time a membrane needs
    skip = clock > 300
    follow, delay = max((float(np.corrcoef(smooth(crowd)[skip][s:], smooth(pushed)[skip][: skip.sum() - s])[0, 1]), s * 5.0) for s in range(0, 9))
    region_wave = np.interp(clock, whole.trace("activity").times, whole.trace("activity").data[place.index])
    window = (clock > 300) & (clock <= 2300)
    rec.name = spec["name"]
    rec.meta.update({
        "zoom": {"region": place.id, "follows": follow, "delay": delay, "weight": weight},
        "extra_sentences": [f"The exciting cells follow what arrives from the rest of the brain{f' {delay:g} ms later' if delay else ''}, with a correlation of {follow:.2f}. "
                            f"The rest is chance input and what they tell each other."],
        "extra_panels": [
            panels.xy("What arrives, and what the neurons make of it", [
                panels.line("input from the rest of the brain", clock[window], _standard(smooth(pushed))[window]),
                panels.line("exciting neurons", clock[window], _standard(smooth(crowd))[window])], "Time (ms)", "size, in standard deviations",
                note=f"Both are smoothed over 25 ms. Their correlation is {follow:.2f}."),
            panels.xy("The same region in the smooth model", [panels.line("activity", clock[window], region_wave[window])], "Time (ms)", "mV",
                      note="One circuit of equations stands for the whole region here (Jansen & Rit 1995)."),
            *human.panels(cells[True], cells[False])],
        "notes": [
            f"Measured: threshold, resistance, speed, resting voltage and gain of every neuron, copied from {len({c.id for c in cells[True] + cells[False]})} living human cells"
            + (f" of the {place.lobe.lower()} lobe." if all(c.lobe == place.lobe for c in cells[True] + cells[False]) else
               f". Too few were measured in the {place.lobe.lower()} lobe, so cells from other parts of the cortex stand in for them." if place.lobe != "Deep" else
               ". They come from the cortex, although this region lies deep in the brain."),
            "Assumed: who is connected to whom inside the region, and how strongly. No one has measured that in a human brain at this size.",
            f"Set by hand: the push from outside, so that exciting cells fire about {rate:g} times a second."]})
    tell(1.0)
    return rec


def _standard(x: np.ndarray) -> np.ndarray:
    return (x - x.mean()) / (x.std() or 1.0)
