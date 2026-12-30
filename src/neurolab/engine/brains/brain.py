"""A whole brain: 76 regions of a real average brain, each a small circuit.

The anatomy is real. Labels, centres and sizes of regions come from the ICBM 152
average brain with CerebrA labels (see ``data/SOURCES.md``).

The wiring is a sketch, not a measurement. It combines three textbook facts:
nearby regions are linked more, matching regions of the two halves are linked
through the corpus callosum, and named long tracts join particular regions.
Give :func:`simulate_brain` your own matrix to use measured wiring instead.

The dynamics are the classic Jansen-Rit circuit: one excitatory, one inhibitory
and one main population per region. It was made for the cortex, so using it for
deep regions is a simplification.
"""

from __future__ import annotations

import base64
import csv
import difflib
import gzip
import json
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..neurons.cells import Param, Preset
from ..recording import Recording, Trace

DATA = Path(__file__).resolve().parents[2] / "data"
REFERENCE = (
    "Jansen & Rit 1995, Biol. Cybernetics 73:357-366; places and sizes of regions: ICBM 152 2009c and CerebrA "
    "(Manera et al. 2020, Scientific Data 7:237)"
)

PARAMS: Tuple[Param, ...] = (
    Param("coupling", 20.0, 0.0, 100.0, "", "how strongly regions drive each other"),
    Param("drive", 10.0, 0.0, 500.0, "1/s", "steady input to every region"),
    Param("back", 100.0, 0.0, 300.0, "1/s", "extra input towards the back of the head"),
    Param("noise", 50.0, 0.0, 400.0, "1/s", "random input, as its spread over one millisecond"),
    Param("excite", 3.25, 1.0, 8.0, "mV", "strength of excitation (A)"),
    Param("inhibit", 22.0, 5.0, 40.0, "mV", "strength of inhibition (B)"),
    Param("tempo", 1.0, 0.1, 2.0, "", "speed of the circuits: 1 is calm and awake"),
    Param("speed", 7.0, 1.0, 30.0, "m/s", "how fast signals travel along the wiring"),
)

# excite, inhibit and the circuit itself are from Jansen & Rit. Everything else, here and in the presets, was chosen by hand
# so that the brain idles, wakes, sleeps and seizes the way recordings look. The manual says so (docs/brain.md).
PRESETS: Tuple[Preset, ...] = (
    Preset("rest", "Eyes closed", "Calm and awake. Alpha waves, about ten a second, appear at the back of the head.", {}),
    Preset("alert", "Eyes open", "Strong input replaces the alpha waves with small, fast ones, as Hans Berger saw in 1929.",
           {"tempo": 1.8, "drive": 400.0, "back": 60.0, "noise": 60.0, "coupling": 8.0}),
    Preset("sleep", "Deep sleep", "Slow, large waves, one or two a second.",
           {"tempo": 0.15, "drive": 120.0, "back": 0.0, "noise": 200.0, "coupling": 60.0}),
    Preset("seizure", "Seizure", "Too much excitation: all regions lock into the same huge, slow wave.",
           {"excite": 5.0, "drive": 80.0, "back": 0.0, "coupling": 50.0, "noise": 100.0}),
)

# Named long-range tracts, as pairs of region names within one half.
TRACTS: Tuple[Tuple[str, float, Tuple[Tuple[str, str], ...]], ...] = (
    ("Arcuate fasciculus", 0.9, (
        ("Pars opercularis", "Superior temporal"), ("Pars triangularis", "Superior temporal"),
        ("Pars opercularis", "Supramarginal"), ("Pars triangularis", "Middle temporal"))),
    ("Superior longitudinal fasciculus", 0.8, (
        ("Inferior parietal", "Caudal middle frontal"), ("Inferior parietal", "Rostral middle frontal"),
        ("Superior parietal", "Caudal middle frontal"), ("Superior parietal", "Superior frontal"),
        ("Supramarginal", "Precentral"))),
    ("Inferior longitudinal fasciculus", 0.8, (
        ("Lateral occipital", "Inferior temporal"), ("Lateral occipital", "Fusiform"),
        ("Lingual", "Fusiform"), ("Lingual", "Parahippocampal"), ("Fusiform", "Inferior temporal"))),
    ("Inferior fronto-occipital fasciculus", 0.6, (
        ("Lateral occipital", "Lateral orbitofrontal"), ("Lingual", "Pars orbitalis"),
        ("Lateral occipital", "Rostral middle frontal"))),
    ("Uncinate fasciculus", 0.7, (
        ("Entorhinal", "Lateral orbitofrontal"), ("Entorhinal", "Medial orbitofrontal"),
        ("Amygdala", "Lateral orbitofrontal"), ("Amygdala", "Medial orbitofrontal"))),
    ("Cingulum", 0.9, (
        ("Isthmus cingulate", "Posterior cingulate"), ("Posterior cingulate", "Caudal anterior cingulate"),
        ("Caudal anterior cingulate", "Rostral anterior cingulate"), ("Isthmus cingulate", "Parahippocampal"),
        ("Rostral anterior cingulate", "Medial orbitofrontal"), ("Isthmus cingulate", "Precuneus"))),
    ("Fornix and hippocampal loop", 0.9, (
        ("Hippocampus", "Entorhinal"), ("Hippocampus", "Parahippocampal"), ("Hippocampus", "Amygdala"),
        ("Hippocampus", "Thalamus"), ("Hippocampus", "Isthmus cingulate"))),
    ("Optic radiation", 1.0, (("Thalamus", "Pericalcarine"), ("Thalamus", "Cuneus"), ("Thalamus", "Lingual"))),
    ("Acoustic radiation", 0.9, (("Thalamus", "Transverse temporal"),)),
    ("Sensorimotor radiation", 0.9, (
        ("Thalamus", "Postcentral"), ("Thalamus", "Precentral"), ("Thalamus", "Paracentral"))),
    ("Anterior thalamic radiation", 0.6, (
        ("Thalamus", "Superior frontal"), ("Thalamus", "Rostral middle frontal"),
        ("Thalamus", "Caudal anterior cingulate"), ("Thalamus", "Posterior cingulate"))),
    ("Corticostriatal pathways", 0.7, (
        ("Caudate", "Rostral middle frontal"), ("Caudate", "Superior frontal"), ("Putamen", "Precentral"),
        ("Putamen", "Postcentral"), ("Accumbens", "Medial orbitofrontal"), ("Accumbens", "Rostral anterior cingulate"),
        ("Caudate", "Pallidum"), ("Putamen", "Pallidum"), ("Pallidum", "Thalamus"))),
)


@dataclass(frozen=True)
class Region:
    """One labelled piece of the brain."""

    index: int
    id: str
    name: str
    side: str
    lobe: str
    center: Tuple[float, float, float]
    volume: int

    @property
    def title(self) -> str:
        return f"{'Left' if self.side == 'L' else 'Right'} {self.name.lower()}"


@lru_cache(maxsize=1)
def anatomy() -> Dict[str, Any]:
    return json.loads((DATA / "brain.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def regions() -> Tuple[Region, ...]:
    return tuple(
        Region(i, r["id"], r["name"], r["side"], r["lobe"], tuple(r["center"]), r["volume"])
        for i, r in enumerate(anatomy()["regions"])
    )


@lru_cache(maxsize=1)
def roles() -> Dict[str, str]:
    """What each region is mostly known for, in one or two sentences."""
    return json.loads((DATA / "roles.json").read_text(encoding="utf-8"))


def mesh_bytes() -> bytes:
    return gzip.decompress((DATA / "brain.mesh.gz").read_bytes())


def find_region(text: str) -> Region:
    """Find a region by id, name or part of a name. ``left`` is assumed."""
    wanted = text.strip().lower().replace("_", " ").replace("-", " ")
    side = "L"
    words = wanted.split()
    for word, value in (("left", "L"), ("right", "R"), ("l", "L"), ("r", "R")):
        if word in words:
            side = value
            words.remove(word)
            break
    wanted = " ".join(words)
    common = {"v1": "pericalcarine", "m1": "precentral", "s1": "postcentral", "a1": "transverse temporal",
              "broca": "pars opercularis", "wernicke": "superior temporal", "visual cortex": "pericalcarine",
              "motor cortex": "precentral", "nucleus accumbens": "accumbens"}
    wanted = common.get(wanted, wanted)
    here = [r for r in regions() if r.side == side]
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted), lambda n: wanted in n):
        hits = [r for r in here if wanted and test(r.name.lower())]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise KeyError(f"'{text}' fits several regions: {', '.join(r.id for r in hits)}")
    near = difflib.get_close_matches(wanted, [r.name.lower() for r in here], n=1)
    meant = f" Did you mean {'right' if side == 'R' else 'left'} {near[0]}?" if near else ""
    raise KeyError(f"No brain region called '{text}'.{meant} Run `lab models brain` to see all of them.")


@lru_cache(maxsize=1)
def distances() -> np.ndarray:
    """Straight-line distance between region centres, in mm."""
    c = np.array([r.center for r in regions()])
    return np.sqrt(((c[:, None] - c[None]) ** 2).sum(axis=2))


@lru_cache(maxsize=1)
def _sketch() -> np.ndarray:
    rs = regions()
    far = distances()
    side = np.array([r.side for r in rs])
    same = side[:, None] == side[None]
    w = np.where(same, np.exp(-far / 18.0), 0.0)
    where = {(r.name, r.side): r.index for r in rs}
    for r in rs:
        if r.side == "L":
            # The corpus callosum joins matching regions. Deep regions cross over far less.
            link = 0.08 if r.lobe == "Deep" else 0.7
            twin = where[(r.name, "R")]
            w[r.index, twin] = w[twin, r.index] = link
    for _, strength, pairs in TRACTS:
        for a, b in pairs:
            for s in "LR":
                i, j = where[(a, s)], where[(b, s)]
                w[i, j] = w[j, i] = max(w[i, j], strength)
    np.fill_diagonal(w, 0.0)
    w[w < 0.02] = 0.0
    w.setflags(write=False)
    return w


def sketch_connectome() -> np.ndarray:
    """The built-in wiring diagram: symmetric, 76 by 76, between 0 and 1."""
    return _sketch().copy()


def read_connectome(path: Path) -> np.ndarray:
    """Load your own wiring from ``.npy`` or ``.csv`` (row = listener, column = sender).

    A CSV may carry region ids in its first row and first column. They are then
    matched by name, so the order does not matter.
    """
    path = Path(path)
    count = len(regions())
    if path.suffix == ".npy":
        matrix = np.load(path, allow_pickle=False).astype(float)
    else:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
        if not rows:
            raise ValueError(f"{path.name} is empty")
        try:
            matrix = np.array([[float(x) for x in row] for row in rows])
        except ValueError:
            ids = {r.id: r.index for r in regions()}
            header = [cell.strip() for cell in rows[0][1:]]
            unknown = [h for h in header if h not in ids] + [r[0] for r in rows[1:] if r[0].strip() not in ids]
            if unknown:
                raise ValueError(f"unknown region '{unknown[0]}' in {path.name}. Run `lab models brain` for the names.")
            matrix = np.zeros((count, count))
            for row in rows[1:]:
                for name, cell in zip(header, row[1:]):
                    matrix[ids[row[0].strip()], ids[name]] = float(cell or 0)
    if matrix.shape != (count, count):
        raise ValueError(f"{path.name} is {' x '.join(map(str, matrix.shape))}; it must be {count} x {count}")
    if not np.isfinite(matrix).all() or (matrix < 0).any():
        raise ValueError(f"{path.name} has negative or missing values")
    np.fill_diagonal(matrix, 0.0)
    return matrix


def pack(matrix: np.ndarray) -> str:
    """The exact numbers as text, so that a run with other wiring can be repeated."""
    return base64.b64encode(zlib.compress(np.asarray(matrix, dtype="<f8").tobytes(), 9)).decode("ascii")


def unpack(text: str) -> np.ndarray:
    count = len(regions())
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype="<f8").reshape(count, count).copy()


def balance(matrix: np.ndarray) -> np.ndarray:
    """Scale the wiring so the average region receives a total weight of 1."""
    total = matrix.sum(axis=1).mean()
    return matrix / total if total > 0 else matrix


def back_to_front() -> np.ndarray:
    """1 at the back of the head, 0 at the front, for the extra ``back`` input."""
    y = np.array([r.center[1] for r in regions()])
    deep = np.array([r.lobe == "Deep" for r in regions()])
    return np.where(deep, 0.3, np.clip((20.0 - y) / 100.0, 0.0, 1.0))


@dataclass(frozen=True)
class Poke:
    """Extra input to one region for a while, like a magnetic pulse from outside."""

    region: str
    start: float
    stop: float
    strength: float = 250.0


def preset(name: str) -> Preset:
    for p in PRESETS:
        if p.name == name:
            return p
    raise KeyError(f"The brain has no state '{name}'. It has: {', '.join(p.name for p in PRESETS)}")


def param(name: str) -> Param:
    for p in PARAMS:
        if p.name == name:
            return p
    raise KeyError(f"The brain has no parameter '{name}'. It has: {', '.join(p.name for p in PARAMS)}")


def resolve(name: str = "", overrides: Optional[Mapping[str, Any]] = None) -> Dict[str, float]:
    values = {p.name: p.default for p in PARAMS}
    if name:
        values.update(preset(name).params)
    for key, value in (overrides or {}).items():
        param(key)
        values[key] = float(value)
    return values


# Jansen & Rit 1995, Table 1
E0, V0, SLOPE = 2.5, 6.0, 0.56
C1, C2, C3, C4 = 135.0, 0.8 * 135.0, 0.25 * 135.0, 0.25 * 135.0
RATE_E, RATE_I = 100.0, 50.0
HOT = 5.6  # excitation (A, in mV) at which a region starts seizure-like waves by itself


def firing(v: np.ndarray) -> np.ndarray:
    """Average firing rate of a population for a given membrane potential."""
    return 2.0 * E0 / (1.0 + np.exp(SLOPE * (V0 - v)))


def simulate_brain(
    duration: float = 5000.0,
    *,
    preset: str = "rest",
    params: Optional[Mapping[str, Any]] = None,
    seed: int = 1,
    dt: float = 1.0,
    pokes: Sequence[Poke] = (),
    lesions: Sequence[str] = (),
    overexcited: Sequence[str] = (),
    split: bool = False,
    connectome: Optional[np.ndarray] = None,
    wiring_name: str = "",
    sample: float = 4.0,
    rates: bool = False,
    progress: Optional[Callable[[float], None]] = None,
) -> Recording:
    """Simulate every region together, with travel times between them.

    ``lesions``      regions to switch off, as if removed
    ``overexcited``  regions whose excitation is raised to seizure level
    ``split``        cut every connection between the two halves
    ``connectome``   76 x 76 strengths instead of the sketch, kept with the run
    ``rates``        also record the mean firing rate of every region
    """
    p = resolve(preset, params)
    if not (np.isfinite(duration) and 0 < duration <= 600_000):
        raise ValueError("duration must be between 0 and 600,000 ms")
    if p["tempo"] <= 0 or p["speed"] <= 0 or p["noise"] < 0:
        raise ValueError("tempo and speed must be positive, and noise not negative")
    rs = regions()
    n = len(rs)
    wiring = balance(sketch_connectome() if connectome is None else np.asarray(connectome, dtype=float))
    alive = np.ones(n)
    for name in lesions:
        alive[find_region(name).index] = 0.0
    wiring = wiring * alive[:, None] * alive[None, :]
    if split:
        side = np.array([r.side for r in rs])
        wiring = wiring * (side[:, None] == side[None, :])

    steps, every = int(round(duration / dt)), max(1, int(round(sample / dt)))
    lag = np.rint(distances() / p["speed"] / dt).astype(int)     # mm / (m/s) = ms
    depth = int(lag.max()) + 1
    # Most pairs of regions are not connected, so only the links are visited, listener by listener.
    listener, sender = np.nonzero(wiring)
    weight, late = wiring[listener, sender], lag[listener, sender]
    # Where in the history each link reads, for every place that the clock can stand at.
    reads = ((np.arange(depth)[:, None] - late) % depth) * n + sender
    heard, first = np.unique(listener, return_index=True)
    incoming = np.zeros(n)
    history = np.zeros(depth * n)
    pushes = [(find_region(k.region).index, k.start, k.stop, k.strength) for k in pokes]

    # Slowing the circuit by `tempo` and its gains by the same factor keeps the
    # shape of the waves and changes only their speed.
    k = p["tempo"]
    a, b, big_b = RATE_E * k, RATE_I * k, p["inhibit"] * k
    excite = np.full(n, p["excite"])
    for name in overexcited:
        excite[find_region(name).index] = max(HOT, p["excite"])
    big_a = excite * k
    base = p["drive"] + p["back"] * back_to_front()
    h = dt / 1000.0
    rng = np.random.default_rng(seed)
    y = np.array([np.full(n, 0.1), 18.0 + rng.uniform(-3, 3, n), 12.0 + rng.uniform(-3, 3, n)])
    z = np.zeros((3, n))

    # Between two moments each synapse is a plain damped oscillator with a known
    # solution, so it is solved exactly. Only the firing rates are approximated,
    # by their value half a step ahead. This stays accurate at a 1 ms step,
    # where the usual Euler method gets the wave size wrong.
    slow = np.array([[a], [a], [b]])
    gain = np.array([big_a * a, big_a * a, np.full(n, big_b * b)]) / slow ** 2
    half_fade, fade = np.exp(-slow * h / 2), np.exp(-slow * h)
    jolt = big_a * a * p["noise"] * np.sqrt(h * 0.001)  # noise is its spread over one millisecond

    def pull(state: np.ndarray, drive: np.ndarray) -> np.ndarray:
        out = np.empty((3, n))
        np.subtract(state[1], state[2], out=out[0])
        np.multiply(state[0], C1, out=out[1])
        np.multiply(state[0], C3, out=out[2])
        out = firing(out)
        out[1] = drive + C2 * out[1]
        out[2] *= C4
        out *= gain
        return out

    settle = int(round(min(2000.0 / k, 8000.0) / dt))
    out = np.empty((n, (steps + every - 1) // every), dtype=float)
    mean = np.zeros((n, out.shape[1])) if rates else None
    history[:] = np.tile(firing(y[1] - y[2]) * alive, depth)
    for step in range(-settle, steps):
        slot = step % depth
        now_firing = firing(y[1] - y[2]) * alive
        history[slot * n:(slot + 1) * n] = now_firing
        if heard.size:
            incoming[heard] = np.add.reduceat(weight * history.take(reads[slot]), first)
        drive = base + p["coupling"] * incoming
        if step >= 0:
            now = step * dt
            for who, start, stop, strength in pushes:
                if start <= now < stop:
                    drive[who] += strength
            if step % every == 0:
                out[:, step // every] = (y[1] - y[2]) * alive
            if mean is not None:
                mean[:, step // every] += now_firing
        goal = pull(y, drive)
        middle = (y - goal + (z + slow * (y - goal)) * h / 2) * half_fade + goal
        goal = pull(middle, drive)
        away = y - goal
        push = z + slow * away
        y = (away + push * h) * fade + goal
        z = (z - slow * push * h) * fade
        z[1] += jolt * rng.standard_normal(n)
        if progress is not None and step % 200 == 0:
            progress(max(0.0, (step + settle) / (steps + settle)))
    if not np.isfinite(y).all():
        raise FloatingPointError("The brain model blew up with these values. Try a smaller coupling or drive.")
    return Recording(
        "Whole brain", duration,
        traces=[Trace("activity", out, every * dt, "mV", [r.title for r in rs])] + (
            [Trace("firing", mean / every, every * dt, "1/s", [r.title for r in rs])] if mean is not None else []),
        groups=[(side, *_span(side)) for side in ("left", "right")],
        meta={"kind": "brain", "model": "brain", "preset": preset, "seed": seed, "dt": dt, "params": p,
              "pokes": [vars(x) for x in pokes], "lesions": [find_region(x).id for x in lesions],
              "overexcited": [find_region(x).id for x in overexcited], "split": split,
              "wiring": "sketch" if connectome is None else wiring_name or "your own matrix",
              **({} if connectome is None else {"matrix": pack(np.asarray(connectome, dtype=float))}),
              "region_ids": [r.id for r in rs], "reference": REFERENCE},
    )


def _span(side: str) -> Tuple[int, int]:
    mine: List[int] = [r.index for r in regions() if r.side == side[0].upper()]
    return mine[0], mine[-1] + 1
