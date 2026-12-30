"""Open measurements of real brains, fetched from the people who published them.

Nothing here comes with NeuroLab. Each data set has its own licence and its own
authors, so NeuroLab downloads it from its home when you ask, checks that every
byte is as expected, and keeps it in one folder for all your projects.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from ..language.formula import closest

ENIGMA = "https://raw.githubusercontent.com/MICA-MNI/ENIGMA/4f4ff060aed4ce66e181988116385d5a21b47cd8/enigmatoolbox/datasets/matrices/hcp_connectivity/"
PHYSIONET = "https://physionet.org/files/eegmmidb/1.0.0/S001/"
ALLEN = ("https://api.brain-map.org/api/v2/data/query.json?criteria=model::ApiCellTypesSpecimenDetail,rma::criteria,"
         "%5Bdonor__species$eq%27Homo%20Sapiens%27%5D,rma::options%5Bnum_rows$eq2000%5D")
LARGEST = 60_000_000  # bytes of one file


@dataclass(frozen=True)
class File:
    name: str
    url: str
    size: int            # bytes, roughly for a live database
    sha256: str = ""     # empty for a live database, whose answer changes when cells are added


@dataclass(frozen=True)
class DataSet:
    name: str
    title: str
    about: str
    use: str
    licence: str
    cite: str
    home: str
    files: Tuple[File, ...]
    one: bool = False    # the files are parts of one recording
    parts: Tuple[Tuple[str, str], ...] = ()  # names for the sweeps inside one file, the first is the default

    @property
    def folder(self) -> Path:
        return folder() / self.name

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def here(self) -> bool:
        return all((self.folder / f.name).is_file() for f in self.files)

    def path(self, file: str = "") -> Path:
        return self.folder / (file or self.files[0].name)


ALLEN_TERMS = "Allen Institute terms of use: free for research and other non-commercial use, with citation"
ALLEN_CITE = "Allen Institute for Brain Science (2015), Allen Cell Types Database, celltypes.brain-map.org; Berg et al. 2021, Nature 598:151-158"
EEG_LICENCE = "Open Data Commons Attribution 1.0: use it freely and name the source"
EEG_CITE = ("Schalk et al. 2009, EEG Motor Movement/Imagery Dataset, doi:10.13026/C28G6P; Schalk et al. 2004, IEEE Trans. Biomed. Eng. 51:1034-1043; "
            "Pollard et al. 2026, Nature Health 1:792-795 (PhysioNet)")

DATASETS: Dict[str, DataSet] = {d.name: d for d in (
    DataSet("hcp", "Wiring and fMRI of healthy young adults",
            "How strongly 82 brain regions are joined, from diffusion MRI, and which of them rise and fall together at rest, from "
            "functional MRI. Averages over unrelated adults of the Human Connectome Project. Negative correlations were set to zero by the toolbox.",
            "lab brain build", "HCP open access terms: free for research with acknowledgement, and the same terms if you pass it on",
            "Larivière et al. 2021, Nature Methods 18:698-700 (ENIGMA Toolbox); Van Essen et al. 2013, NeuroImage 80:62-79 (HCP)",
            "https://enigma-toolbox.readthedocs.io", (
                File("wiring.csv", ENIGMA + "strucMatrix_with_sctx.csv", 25_098, "ee3825eed9d83786fbfa4804c13c78ef4b94267ad48b517e2a732f2c05300634"),
                File("function.csv", ENIGMA + "funcMatrix_with_sctx.csv", 54_118, "623b719ee4de65e2eed119e31ed400b4d21187978c5655a2d02ce21a72c75058"),
                File("regions.csv", ENIGMA + "strucLabels_with_sctx.csv", 1_249, "331333840228ccb9489d7b63f6d12c08bef9ee12ec0fbe95e27b7d86759ce97a"))),
    DataSet("eeg-rest", "Brain waves of one person at rest",
            "One minute with the eyes open and one with the eyes closed, 64 electrodes on the scalp, 160 samples a second.",
            "lab analyze rhythm, lab brain build", EEG_LICENCE, EEG_CITE, "https://physionet.org/content/eegmmidb/1.0.0/", (
                File("eyes-closed.edf", PHYSIONET + "S001R02.edf", 1_275_936, "31a95e0a880e6c3d89960d9d62c144f24cc4e9f5d7e93c7f864ef61cd49e847e"),
                File("eyes-open.edf", PHYSIONET + "S001R01.edf", 1_275_936, "4743b736131a7e147c150e8b37711029b6cda5e356c4b3e8261a03cdcaaf8b0c"))),
    DataSet("eeg-hands", "Brain waves while opening and closing a fist",
            "The same person, told to open and close the left or the right hand, 45 times in all.",
            "lab analyze trigger, lab decode", EEG_LICENCE, EEG_CITE, "https://physionet.org/content/eegmmidb/1.0.0/", (
                File("hands-1.edf", PHYSIONET + "S001R03.edf", 2_596_896, "3427c8d01bff1380bc9ab9f27a35ece2af5dfadf3e291bbc05eb66e4dadbfe2e"),
                File("hands-2.edf", PHYSIONET + "S001R07.edf", 2_596_896, "6320a941815eb7a0bc632e32c07c88b6e2281a0e2f177e8f49e2d0a16231145c"),
                File("hands-3.edf", PHYSIONET + "S001R11.edf", 2_596_896, "d5296b9232b0ad88b7022155cbcde618df44d4b0db046ce3bec54f8f8644207a")), one=True),
    DataSet("eeg-imagine", "Brain waves while only thinking of a movement",
            "The same person, sitting still and imagining to move both hands or both feet, 45 times in all. The material of a brain-computer interface.",
            "lab decode", EEG_LICENCE, EEG_CITE, "https://physionet.org/content/eegmmidb/1.0.0/", (
                File("imagine-1.edf", PHYSIONET + "S001R06.edf", 2_596_896, "5369364f2c4e81ca141679d6dd2ba6ece61c7eb53d7fae31241b308876e1b6b3"),
                File("imagine-2.edf", PHYSIONET + "S001R10.edf", 2_596_896, "20de1c7746c2349d16bda5e9f1b0ac7b7ad1581102a2e30dd2ac422696f62fb1"),
                File("imagine-3.edf", PHYSIONET + "S001R14.edf", 2_596_896, "2110c48e3106898e3dbca47e39b330637afd3d3b8bc2da3ba1e44f4ac1118137")), one=True),
    DataSet("human-cells", "Living human neurons, measured one by one",
            "Resistance, time constant, resting voltage, threshold and gain of about 400 neurons from the cortex of people who had "
            "brain surgery. The tissue would otherwise have been thrown away.",
            "lab brain zoom, measured = \"human-cells\" in a network file",
            ALLEN_TERMS, ALLEN_CITE,
            "https://celltypes.brain-map.org", (File("cells.json", ALLEN, 690_000),)),
    DataSet("human-neuron", "One living human neuron, recorded in full",
            "A nerve cell from the frontal lobe of a 25-year-old, kept alive after brain surgery. Steps of current show what it is like. "
            "The same noisy current, given four times, shows how far it repeats itself.",
            "lab analyze cell human-neuron, lab fit human-neuron/noise", ALLEN_TERMS, ALLEN_CITE,
            "https://celltypes.brain-map.org/experiment/electrophysiology/525011903", (
                File("cell.nwb", "https://api.brain-map.org/api/v2/well_known_file_download/618211597", 34_214_222,
                     "a9d3425d51e2a921e3bc50e894a146179ef4f5eb69c6eff0e0e322ab0ac3e29e"),),
            parts=(("steps", "Long Square"), ("noise", "Noise 1"), ("other-noise", "Noise 2"), ("ramp", "Ramp"))),
)}


#: What the marks in these files stand for.
EVENTS = {"eeg-hands": {"T0": "rest", "T1": "left hand", "T2": "right hand"}, "eeg-imagine": {"T0": "rest", "T1": "both hands", "T2": "both feet"}, "eeg-rest": {"T0": "rest"}}


def name_events(rec: Any, path: Path) -> None:
    """Give the marks of a recording that came with NeuroLab's data readable names."""
    words = EVENTS.get(path.parent.name, {}) if path.parent.parent == folder() else {}
    for row in rec.meta.get("events") or []:
        row[2] = words.get(str(row[2]), row[2])


def joined(name: str) -> Any:
    """All parts of a recording, one after the other."""
    from .importer import open_recording
    from ..recording import Recording, Trace

    data = need(name)
    parts = [open_recording(data.path(f.name)) for f in data.files]
    first, shift, events, rows = parts[0], 0.0, [], []
    for part in parts:
        trace = part.traces[0]
        rows.append(trace.data)
        events += [[float(a) + shift, b, c] for a, b, c in part.meta.get("events") or []]
        shift += trace.data.shape[1] * trace.dt
    trace = Trace(first.traces[0].name, np.concatenate(rows, axis=1), first.traces[0].dt, first.traces[0].unit, first.traces[0].labels)
    meta = {**first.meta, "events": events, "source": data.name, "notes": [f"{len(parts)} recordings, one after the other."]}
    return Recording(data.name, shift, np.empty(0), np.empty(0, dtype=int), 0, [trace], meta=meta)


def folder() -> Path:
    """Where downloads are kept. Set NEUROLAB_DATA to use another place."""
    if os.environ.get("NEUROLAB_DATA"):
        return Path(os.environ["NEUROLAB_DATA"]).expanduser()
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "neurolab" / "data"


def find(name: str) -> DataSet:
    key = name.strip().lower()
    if key not in DATASETS:
        raise KeyError(f"There is no data set called '{name}'.{closest(key, list(DATASETS))} There is: {', '.join(DATASETS)}")
    return DATASETS[key]


def _open(url: str) -> Any:
    if not url.startswith("https://"):
        raise ValueError("data sets are only fetched over https")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "neurolab"}), timeout=60)  # noqa: S310


def fetch(name: str, *, again: bool = False, progress: Optional[Callable[[float], None]] = None,
          opener: Callable[[str], Any] = _open) -> DataSet:
    """Download a data set, unless it is here already. Files that arrive damaged are thrown away."""
    data = find(name)
    done = 0
    for file in data.files:
        goal = data.folder / file.name
        if again or not goal.is_file():
            download(file, goal, title=data.title, progress=progress and (lambda size, done=done: progress(min(0.999, (done + size) / data.size))),
                     opener=opener, check=(lambda path: _cells_from(json.loads(path.read_text(encoding="utf-8")))) if name == "human-cells" else None)
        done += file.size
    (data.folder / "SOURCE.txt").write_text(f"{data.title}\n\n{data.about}\n\nHome: {data.home}\nLicence: {data.licence}\nCite: {data.cite}\n",
                                            encoding="utf-8")
    hcp.cache_clear()
    return data


def download(file: File, goal: Path, *, title: str = "", progress: Optional[Callable[[int], None]] = None, opener: Callable[[str], Any] = _open,
             check: Optional[Callable[[Path], Any]] = None) -> Path:
    """One file, checked against what it should be before it takes its place."""
    goal.parent.mkdir(parents=True, exist_ok=True)
    part = goal.with_name(goal.name + ".part")
    digest, size = hashlib.sha256(), 0
    most = file.size + 1_000_000 if file.sha256 else LARGEST
    try:
        with opener(file.url) as answer, part.open("wb") as out:
            while chunk := answer.read(1 << 18):
                size += len(chunk)
                if size > most:
                    raise ValueError(f"{file.name} is far larger than it should be, so the download was stopped")
                digest.update(chunk)
                out.write(chunk)
                if progress:
                    progress(size)
        if file.sha256 and digest.hexdigest() != file.sha256:
            raise ValueError(f"{file.name} is not the file that NeuroLab expects from {_host(file.url)}, so it was not kept. Try again later")
        if check:
            check(part)
        part.replace(goal)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise ValueError(f"{title or file.name}: {_host(file.url)} could not be reached ({getattr(error, 'reason', error)}). "
                         f"Check the internet connection and try again") from None
    finally:
        part.unlink(missing_ok=True)
    return goal


def _host(url: str) -> str:
    return url.split("/")[2]


def need(name: str) -> DataSet:
    """The data set, or a clear word on how to get it."""
    data = find(name)
    if not data.here:
        raise LookupError(f"This needs the open data set '{name}' ({size_text(data.size)}). Get it with: lab data get {name}")
    return data


def size_text(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{size / 1e3:.0f} kB"


# -- reading them -----------------------------------------------------------------------------------

DEEP = {"Thalamus": "thal", "Caudate": "caud", "Putamen": "put", "Pallidum": "pal", "Hippocampus": "hippo", "Amygdala": "amyg",
        "Accumbens": "accumb"}


@lru_cache(maxsize=1)
def hcp() -> Tuple[np.ndarray, np.ndarray]:
    """Wiring (logarithm of the number of fibres) and function (how alike two regions rise and fall), in NeuroLab's order.

    The source has 82 regions. NeuroLab's atlas leaves out three small ones on each side, and matches the other 76 one to one.
    """
    from ..brains.brain import regions

    data = need("hcp")

    def read(file: str) -> np.ndarray:
        with data.path(file).open(newline="", encoding="utf-8") as handle:
            return np.array([[float(v) for v in row] for row in csv.reader(handle) if row])

    names = data.path("regions.csv").read_text(encoding="utf-8").strip().split(",")
    pick = [names.index(r.side + DEEP[r.name] if r.lobe == "Deep" else f"{r.side}_{r.name.lower().replace(' ', '')}") for r in regions()]
    wiring, function = (read(f)[np.ix_(pick, pick)] for f in ("wiring.csv", "function.csv"))
    for m in (wiring, function):
        np.fill_diagonal(m, 0.0)
        m.setflags(write=False)
    return wiring, function


@dataclass(frozen=True)
class HumanCell:
    """What was measured in one neuron."""

    id: int
    area: str          # short name of the piece of cortex
    lobe: str
    layer: str
    exciting: bool     # spiny cells excite, others inhibit
    resistance: float  # MOhm
    tau: float         # ms
    rest: float        # mV
    rheobase: float    # pA, the weakest long current that makes it fire
    gain: float        # spikes per second for each pA above that
    adaptation: float


LOBES = {"MTG": "Temporal", "ITG": "Temporal", "TemL": "Temporal", "PLP": "Temporal", "MFG": "Frontal", "FroL": "Frontal", "SFG": "Frontal",
         "IFG": "Frontal", "AnG": "Parietal", "ParL": "Parietal", "OccL": "Occipital"}


def _cells_from(answer: Any) -> List[HumanCell]:
    rows = answer.get("msg") if isinstance(answer, dict) else None
    if not isinstance(rows, list) or len(rows) < 100:
        raise ValueError("The Allen Cell Types Database gave an answer that NeuroLab does not understand. Try again later")
    cells = []
    for r in rows:
        values = [r.get(k) for k in ("ef__ri", "ef__tau", "ef__vrest", "ef__threshold_i_long_square", "ef__f_i_curve_slope")]
        shape = r.get("tag__dendrite_type")
        if any(not isinstance(v, (int, float)) or not np.isfinite(v) for v in values) or shape not in ("spiny", "aspiny"):
            continue
        ri, tau, rest, rheobase, gain = map(float, values)
        if not (10 < ri < 2000 and 1 < tau < 100 and -95 < rest < -45 and 5 < rheobase < 1500 and 0.005 < gain < 3):
            continue  # a handful of recordings where a fit went wrong
        area = str(r.get("structure__acronym") or "").strip('"')
        cells.append(HumanCell(int(r.get("specimen__id") or 0), area, LOBES.get(area, ""), str(r.get("structure__layer") or ""), shape == "spiny",
                               ri, tau, rest, rheobase, gain, float(r.get("ef__adaptation") or 0.0)))
    if len(cells) < 50:
        raise ValueError("The Allen Cell Types Database gave too few complete measurements. Try again later")
    return cells


def human_cells(exciting: Optional[bool] = None, lobe: str = "") -> List[HumanCell]:
    """Measured neurons, if there are enough of them, only from one lobe."""
    cells = _cells_from(json.loads(need("human-cells").path().read_text(encoding="utf-8")))
    cells = [c for c in cells if exciting is None or c.exciting == exciting]
    near = [c for c in cells if c.lobe == lobe]
    return near if len(near) >= 12 else cells
