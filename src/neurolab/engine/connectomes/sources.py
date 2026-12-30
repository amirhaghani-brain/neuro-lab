"""Published wiring diagrams, fetched from the people who made them.

None of them comes with NeuroLab. The files are downloaded when somebody asks,
checked byte by byte, and turned into one small file that opens at once.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import tempfile
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np

from ..files.feather import batches
from ..files.opendata import File, download, folder, size_text
from ..language.formula import closest
from .diagram import Connectome, Labels

PYPI = "https://files.pythonhosted.org/packages/"
CECT = File("cect.whl", PYPI + "13/07/932ef2f41dd4bb9abdd58678ccc15eff2a8df2a5bfb309787ddab06f184f/cect-0.3.5-py3-none-any.whl", 13_634_816,
            "ea47f7a6b0d69a8d0bd3b0ade4037b7cc32d31ad0449f823d7ec153d6fd25057")
C302 = File("c302.whl", PYPI + "77/ca/95c8aab4cc213fa21d68421f3de6eab8ca9d7a1bf71498848ce4b3907de7/c302-0.12.1-py3-none-any.whl", 3_803_638,
            "65578a838a8cb52597c64a804b8ab7d5a3bf1b0cef23e196dd4385ac2a79c1b6")
ZENODO = "https://zenodo.org/api/records/"
FLYWIRE = File("connections.feather", ZENODO + "10676866/files/proofread_connections_783.feather/content", 852_022_274,
               "24f960ae3e7d4f8cd30db3b62e99fb5179cc3d1e76d8c155bfb441e9737d3faf")
FLYNAMES = File("annotations.zip", ZENODO + "23037340/files/flyconnectome/flywire_annotations-v3.2.0.zip/content", 12_153_637,
                "a84dfa27caad35fe7d470e43e0198920ce8fd3cb3d600de4d9e0914929055b83")

OPENWORM = "OpenWorm (packages cect 0.3.5 and c302 0.12.1, MIT licence)"
WANG = "transmitters from Wang et al. 2024, eLife 13:RP95402"
COOK = "Cook et al. 2019, Nature 571:63-71, doi:10.1038/s41586-019-1352-7"


@dataclass(frozen=True)
class Try:
    """An experiment to begin with, on a published diagram."""

    title: str
    note: str
    drive: Tuple[Tuple[str, float], ...]            # who, and how strongly: Hz for neurons that fire, pA for the worm
    watch: str = ""
    silent: str = ""


@dataclass(frozen=True)
class Published:
    """A wiring diagram that can be fetched."""

    name: str
    title: str
    about: str
    size: str                      # neurons and connections, in words
    cite: str
    licence: str
    home: str
    files: Tuple[File, ...]
    make: Callable[[Dict[str, Path]], Connectome]
    try_: str = ""                 # a first question to put to it
    tries: Tuple[Try, ...] = ()    # experiments to begin with

    @property
    def path(self) -> Path:
        return shelf() / f"{self.name}.npz"

    @property
    def here(self) -> bool:
        return self.path.is_file()

    @property
    def bytes(self) -> int:
        return sum(f.size for f in self.files)


def shelf() -> Path:
    """Fetched diagrams are kept once, for all projects."""
    return folder() / "connectomes"


def find(name: str) -> Published:
    key = name.strip().lower()
    if key not in PUBLISHED:
        raise KeyError(f"There is no published wiring diagram called '{name}' here.{closest(key, list(PUBLISHED))} There is: {', '.join(PUBLISHED)}")
    return PUBLISHED[key]


def fetch(name: str, *, again: bool = False, progress: Optional[Callable[[float, str], None]] = None, files: Optional[Dict[str, Path]] = None) -> Connectome:
    """Download a diagram and keep it in NeuroLab's own format, unless it is here already."""
    what = find(name)
    if what.here and not again:
        return Connectome.load(what.path)
    say = progress or (lambda done, word: None)
    shelf().mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(shelf()).free
    if files is None and free < what.bytes * 1.3 + 2e8:
        raise ValueError(f"This needs {size_text(int(what.bytes * 1.3 + 2e8))} of free disk space for a moment, and there is {size_text(free)}")
    with tempfile.TemporaryDirectory(prefix="fetch-", dir=shelf()) as rough:
        got: Dict[str, Path] = dict(files or {})
        done = 0
        for file in what.files:
            if file.name not in got:
                got[file.name] = download(file, Path(rough) / file.name, title=what.title,
                                          progress=lambda size, done=done: say(0.9 * (done + size) / what.bytes, "downloading"))  # type: ignore[misc]
            done += file.size
        say(0.92, "putting it together")
        made = what.make(got)
    made.save(what.path)
    say(1.0, "done")
    return made


# -- the worm ------------------------------------------------------------------------------------------------


WORM_CLASS = {"SensoryNeuron": "sensory", "Interneuron": "interneuron", "Motor Neuron": "motor", "PolymodalNeuron": "polymodal"}


def _worm(name: str, reader: str, title: str, cite: str, counted: str, notes: Iterable[str] = (), male: bool = False) -> Callable[[Dict[str, Path]], Connectome]:
    """The worm, from the matrices that OpenWorm collected."""

    def make(files: Dict[str, Path]) -> Connectome:
        with zipfile.ZipFile(files[CECT.name]) as box:
            wiring = json.loads(box.read(f"cect/cache/{reader}.json"))
            sorts = {r["Cell name"]: r for r in csv.DictReader(io.StringIO(box.read("cect/data/all_cell_info.csv").decode("utf-8")))}
            used = json.loads(box.read(f"cect/cache/Wang2024{'Male' if male else 'Herm'}Reader.json"))
        sends: Dict[str, List[str]] = defaultdict(list)
        for transmitter, rows in used["connections"].items():
            for cell, row in zip(used["nodes"], rows):
                if any(row):
                    sends[cell].append(transmitter)
        classes, places, pieces = _worm_shapes(files[C302.name])

        def sort_of(cell: str) -> str:
            kind = sorts.get(cell, {}).get("Type", "").lower()
            if "muscle" in kind or re.fullmatch(r"M[DV][LR]\d\d|BWM", cell):
                return "muscle"
            if cell in classes:
                return classes[cell] or ("interneuron" if "interneuron" in kind else "other")
            return next((v for k, v in (("sensory", "sensory"), ("interneuron", "interneuron"), ("motor", "motor")) if k in kind), "")

        order = {k: i for i, k in enumerate(("sensory", "polymodal", "interneuron", "motor", "other", "muscle"))}
        cells = sorted((c for c in wiring["nodes"] if sort_of(c)), key=lambda c: (order[sort_of(c)], c))
        left = [c for c in wiring["nodes"] if not sort_of(c)]
        at = {c: k for k, c in enumerate(cells)}
        pick = [wiring["nodes"].index(c) for c in cells]

        def links(kind: str) -> Tuple[Any, Any, Any]:
            table = np.asarray(wiring["connections"].get(kind) or np.zeros((len(wiring["nodes"]),) * 2), dtype=float)[np.ix_(pick, pick)]
            if kind == "Generic_GJ":
                table = np.triu(np.maximum(table, table.T), 1)
            a, b = np.nonzero(table)
            return a, b, table[a, b]

        line = body_line(np.concatenate(list(pieces.values())).reshape(-1, 3))
        place = np.array([places[c] if c in places else _muscle_place(c, line) for c in cells], dtype=np.float32)
        sent = [" + ".join(sends.get(c, [])) .lower() for c in cells]
        sign = [0 if not s else -1 if s == "gaba" else 1 if "acetylcholine" in s or "glutamate" in s else 0 for s in sent]
        whose = [k for k, c in enumerate(cells) if c in pieces]
        threads = (np.concatenate([pieces[cells[k]] for k in whose]).astype(np.float32), np.concatenate([np.full(len(pieces[cells[k]]), k) for k in whose]).astype(np.int32))
        more = [f"{len(left)} cells that are neither neurons nor muscles were left out: {', '.join(left[:6])}{' ...' if len(left) > 6 else ''}"] if left else []
        return Connectome.made(
            name, cells, links("Generic_CS"), links("Generic_GJ"), sign=sign, place=place, threads=threads, about=title, source=f"{cite}; {WANG}", licence="MIT, as collected by OpenWorm", home="https://openworm.org",
            labels={"type": [re.sub(r"(?<=[A-Z]{2})(?:[DV]?[LR]|\d+)$", "", c) if sort_of(c) != "muscle" else "muscle" for c in cells], "class": [sort_of(c) for c in cells],
                    "kind": [sorts.get(c, {}).get("Type", "") for c in cells],
                    "side": ["left" if c.endswith("L") or re.match(r"M[DV]L\d", c) else "right" if c.endswith("R") or re.match(r"M[DV]R\d", c) else "" for c in cells], "transmitter": sent},
            counted=counted, sets=_worm_sets(at), notes=(*notes, "a neuron holds others back when it sends GABA without acetylcholine. This is a simplification: glutamate also inhibits some neurons of the worm",
                                                        "the branches and places of the neurons come from the VirtualWorm model. The muscles are placed by hand, evenly along the body wall and where drawings of the worm have the others", *more))

    return make


#: Groups of neurons with a known part in a behaviour. Chalfie et al. 1985, J. Neurosci. 5:956; White et al. 1986, Phil. Trans. R. Soc. B 314:1; Gray et al. 2005, PNAS 102:3184.
WORM_SETS = {"touch-head": ("ALML", "ALMR", "AVM"), "touch-tail": ("PLML", "PLMR"), "backward": ("AVAL", "AVAR", "AVDL", "AVDR", "AVEL", "AVER"), "forward": ("AVBL", "AVBR", "PVCL", "PVCR"),
             "back-motor": tuple([f"DA{k}" for k in range(1, 10)] + [f"VA{k}" for k in range(1, 13)]), "front-motor": tuple([f"DB{k}" for k in range(1, 8)] + [f"VB{k}" for k in range(1, 12)]),
             "nose": ("ASHL", "ASHR")}


def _worm_sets(at: Dict[str, int]) -> Dict[str, np.ndarray]:
    out = {}
    for name, cells in WORM_SETS.items():
        here = [at[q] for c in cells for q in (c, re.sub(r"^([A-Z]+)(\d)$", r"\g<1>0\2", c)) if q in at]
        if here:
            out[name] = np.unique(here)
    return out


def _worm_shapes(path: Path) -> Tuple[Dict[str, str], Dict[str, np.ndarray], Dict[str, np.ndarray]]:
    """What sort of neuron each one is, where its cell body lies, and its branches as straight pieces."""
    from xml.etree import ElementTree

    classes, places, pieces = {}, {}, {}
    with zipfile.ZipFile(path) as box:
        for file in box.namelist():
            if not file.endswith(".cell.nml") or file.endswith("MDL08.cell.nml"):
                continue
            text = box.read(file).decode("utf-8")
            if "<!DOCTYPE" in text or "<!ENTITY" in text:
                raise ValueError(f"{file} is not a plain NeuroML file")
            name = Path(file).name[: -len(".cell.nml")]
            root = ElementTree.fromstring(text)
            tag = "{http://www.neuroml.org/schema/neuroml2}"
            said = root.find(f".//{tag}cell/{tag}notes")
            classes[name] = WORM_CLASS.get((said.text or "").strip() if said is not None else "", "")
            ends: Dict[str, np.ndarray] = {}
            rows = []
            for piece in root.iter(f"{tag}segment"):
                far = piece.find(f"{tag}distal")
                near, parent = piece.find(f"{tag}proximal"), piece.find(f"{tag}parent")
                if far is None:
                    continue
                b = np.array([float(far.get(k, "nan")) for k in "xyz"])
                a = np.array([float(near.get(k, "nan")) for k in "xyz"]) if near is not None else ends.get(parent.get("segment", "") if parent is not None else "", b)
                ends[piece.get("id", "")] = b
                if piece.get("id") == "0":
                    places[name] = (a + b) / 2
                elif not np.array_equal(a, b):
                    rows.append(np.r_[a, b])
            pieces[name] = np.array(rows).reshape(-1, 6)
    return classes, places, pieces


def body_line(points: np.ndarray) -> np.ndarray:
    """The worm as a tube, read off the nerves that run along its skin: rows of where along the body, the middle (left, up) and the radius."""
    along = np.linspace(points[:, 1].min(), points[:, 1].max(), 41)
    rows = []
    for a, b in zip(along[:-1], along[1:]):
        near = points[(points[:, 1] >= a - 8) & (points[:, 1] <= b + 8)]
        if len(near) < 4:
            continue
        (x0, _, z0), (x1, _, z1) = np.percentile(near, 1, axis=0), np.percentile(near, 99, axis=0)
        rows.append([(a + b) / 2, (x0 + x1) / 2, (z0 + z1) / 2, max(x1 - x0, z1 - z0) / 2])
    line = np.array(rows)
    pad = np.pad(line[:, 1:], ((2, 2), (0, 0)), mode="edge")                      # a little smoother than the nerves are
    line[:, 1:] = sum(w * pad[k: len(line) + k] for k, w in enumerate((0.1, 0.2, 0.4, 0.2, 0.1)))
    return line


#: Where the muscles inside the worm lie, from head to tail: micrometres from the nose, and how far up (1) or down (-1) they are. Read off drawings in WormAtlas.
_INSIDE = {"pm1": 6, "pm2": 14, "pm3": 34, "pm4": 62, "pm5": 95, "pm6": 122, "pm7": 132, "pm8": 143}


def _muscle_place(cell: str, line: np.ndarray) -> np.ndarray:
    def at(along: float, left: float, up: float, share: float) -> np.ndarray:
        x, z, r = (np.interp(along, line[:, 0], line[:, k]) for k in (1, 2, 3))
        return np.array([x + left * r * share, along, z + up * r * share])

    nose, tail = line[0, 0], line[-1, 0]
    m = re.fullmatch(r"M([DV])([LR])(\d\d)", cell)
    if m:                                                    # four rows of 23 or 24 cells from head to tail, on the inside of the skin
        return at(nose + (tail - nose) * (0.02 + 0.94 * (int(m[3]) - 0.5) / 24), 0.7 if m[2] == "L" else -0.7, 0.7 if m[1] == "D" else -0.7, 1.0)
    m = re.fullmatch(r"(pm\d)([DV])?([LR])?", cell)
    if m:
        return at(nose + _INSIDE.get(m[1], 80), {"L": 0.8, "R": -0.8, None: 0.0}[m[3]], {"D": 1.0, "V": -0.6, None: 0.0}[m[2]], 0.3)
    m = re.fullmatch(r"(vm|um)([12])([AP])([LR])", cell)
    if m:                                                    # around the vulva, in the middle of the belly
        return at(nose + 0.51 * (tail - nose) + (1 if m[3] == "P" else -1) * (9 if m[1] == "vm" else 26) * (1 + 0.5 * int(m[2])), 0.4 if m[4] == "L" else -0.4, -0.9 if m[1] == "vm" else -0.35, 0.9)
    if cell in ("mu_intL", "mu_intR", "mu_anal", "mu_sph"):
        return at(tail - (75 if "int" in cell else 50), {"L": 0.6, "R": -0.6}.get(cell[-1], 0.0) if "int" in cell else 0.0, -0.5, 0.6)
    return np.full(3, np.nan)


# -- the fly ---------------------------------------------------------------------------------------------------

#: The taste neurons that Shiu et al. 2024 drove, and the two motor neurons MN9 that they read (their code, MIT licence).
#: Every id begins with 7205759. One of the sugar and one of the bitter neurons have no match in version 783.
SHIU = {
    "sugar-shiu": ("40624963786 40630233916 40637568838 40638202345 40617000768 40630797113 40632889389 40621754367 40621502051 40640649691 40639332736 40616885538 40639198653 40620900446 "
              "40617937543 40632425919 40633143833 40612670570 40628853239 40629176663 40611875570"),
    "bitter-shiu": ("40621778381 40602353632 40617094208 40619197093 40626287336 40618600651 40627692048 40630195909 40646212996 40610483162 40645743412 40627578156 40622298631 40621008895 "
              "40629146711 40610259370 40610481370 40619028208 40614281266 40613061118 40604027168"),
    "water-shiu": ("40612950568 40631898285 40606002609 40612579053 40622902535 40616177458 40660292225 40622486922 40613786774 40629852866 40625861168 40613996959 40617857694 40644965399 "
              "40625203504 40630553415 40635172191 40634796536"),
    "MN9": "40660219265 40618238523",
}


def _fly(files: Dict[str, Path]) -> Connectome:
    """The brain of the female fly: FlyWire, version 783."""
    pre, post, count, calm = [], [], [], []
    for part in batches(files[FLYWIRE.name], ("pre_pt_root_id", "post_pt_root_id", "syn_count", "gaba_avg", "glut_avg")):
        n = part["syn_count"]
        pre.append(part["pre_pt_root_id"])
        post.append(part["post_pt_root_id"])
        count.append(n.astype(np.int32))
        calm.append((n * (np.nan_to_num(part["gaba_avg"]) + np.nan_to_num(part["glut_avg"]))).astype(np.float32))
    a, b, many, held = (np.concatenate(x) for x in (pre, post, count, calm))
    del pre, post, count, calm
    ids = np.union1d(a, b)                                  # whole numbers from beginning to end: 18 digits do not fit a float
    a, b = np.searchsorted(ids, a), np.searchsorted(ids, b)
    share = np.bincount(a, held, ids.size) / np.maximum(np.bincount(a, many, ids.size), 1)
    with zipfile.ZipFile(files[FLYNAMES.name]) as box:
        file = next(n for n in box.namelist() if n.endswith("Supplemental_file1_neuron_annotations.tsv"))
        with io.TextIOWrapper(box.open(file), encoding="utf-8", newline="") as text:
            rows = {int(r["root_id"]): r for r in csv.DictReader(text, delimiter="\t")}
    order_of = {k: i for i, k in enumerate(("sensory", "sensory_ascending", "ascending", "optic", "visual_projection", "visual_centrifugal", "central", "endocrine", "descending", "motor", ""))}
    mine = [rows.get(int(i), {}) for i in ids]
    order = np.array(sorted(range(ids.size), key=lambda k: (order_of.get(mine[k].get("super_class", ""), 99), mine[k].get("cell_class", ""), mine[k].get("cell_type", ""), mine[k].get("side", ""))))
    new = np.empty(ids.size, dtype=np.int64)
    new[order] = np.arange(ids.size)
    ids, mine, share = ids[order], [mine[k] for k in order], share[order]

    def column(*keys: str) -> Labels:
        return Labels.of(next((r[k] for k in keys if r.get(k)), "") for r in mine)

    kind, side = column("cell_type", "hemibrain_type"), column("side")
    names, seen = [], defaultdict(int)                      # type: ignore[var-annotated]
    for k in range(ids.size):
        word = kind[k] or mine[k].get("super_class", "") or "neuron"
        base = f"{word}-{side[k][:1].upper()}" if side[k] in ("left", "right") else word
        seen[base] += 1
        names.append((base, seen[base]))
    text_ids = ids.astype(str)
    at = {i: k for k, i in enumerate(text_ids)}
    place = np.full((ids.size, 3), np.nan)
    for k, r in enumerate(mine):
        corner = [r.get(f"soma_{q}") or r.get(f"pos_{q}") for q in "xyz"]
        if all(corner):
            place[k] = [float(corner[0]) * 0.004, float(corner[1]) * 0.004, float(corner[2]) * 0.04]    # voxels of 4 x 4 x 40 nm
    return Connectome.made(
        "fly", text_ids, (new[a], new[b], many), sign=np.where(share > 0.5, -1, 1), place=place,
        labels={"name": [w if seen[w] == 1 else f"{w}{k}" for w, k in names], "type": kind, "class": column("super_class"), "family": column("cell_class"), "subclass": column("cell_sub_class"),
                "side": side, "transmitter": column("top_nt"), "nerve": column("nerve")},
        sets={k: np.array(sorted(at["7205759" + i] for i in v.split() if "7205759" + i in at)) for k, v in SHIU.items()},
        about=PUBLISHED["fly"].title, source=PUBLISHED["fly"].cite, licence=PUBLISHED["fly"].licence, home=PUBLISHED["fly"].home,
        notes=("a neuron holds others back when the mean of its GABA and glutamate predictions is above one half (Shiu et al. 2024). All others excite, the ones with dopamine, serotonin and octopamine included",
               "transmitters were predicted from electron microscope pictures by a network that is right for 94% of neurons (Eckstein et al. 2024)",
               "sugar-shiu, bitter-shiu, water-shiu and MN9 are the neurons that Shiu et al. 2024 drove and read. One sugar and one bitter neuron of theirs have no match in this version",
               "a newer map (Tastekin et al. 2026) sorts these taste neurons again. Of the 20 in sugar-shiu it counts 11 for sugar, 5 for strong salt and 4 as probably attractive, and 7 of the 18 in water-shiu for sugar. The labels are the new ones, the groups those of 2024"))


TOUCH = (Try("A touch at the head", "The touch neurons of the head get a small current. Which of the neurons for walking backward hear it?", (("touch-head", 10),), "backward"),
         Try("A touch at the tail", "The same at the tail, and now the neurons for walking forward.", (("touch-tail", 10),), "forward"))

PUBLISHED: Dict[str, Published] = {p.name: p for p in (
    Published("worm", "The worm C. elegans, adult hermaphrodite", "Every neuron of the animal, its muscles, and both kinds of connections: chemical synapses and gap junctions. For thirty years no other adult nervous system was mapped nearly "
              "as completely. With the branches of every neuron in 3D.", "302 neurons and 135 muscle cells", COOK, "MIT, as collected by OpenWorm", "https://openworm.org",
              (CECT, C302), _worm("worm", "Cook2019HermReader", "The worm C. elegans, adult hermaphrodite", COOK, "sections",
                                  ("the numbers count the thin sections of the electron microscope in which a connection is seen, so they stand for its size and not for its number of synapses",
                                   "several animals were put together. Where pictures were missing, the authors filled in the rear nerve cord from the other sex and copied some connections from neighbouring neurons (Cook et al. 2019, Methods)",
                                   "the paper counts 132 muscle cells in its diagram, the table that is read here 135")),
              "touch-head to backward", TOUCH),
    Published("fly", "The whole brain of a female fruit fly", "138,639 of the 139,255 neurons in the brain of Drosophila melanogaster with their connections, traced in electron microscope pictures by the FlyWire project (version 783). "
              "The other 616 have no connection in this table. The whole brain fires in NeuroLab, on an ordinary computer.", "138,639 neurons, 15.1 million connections, 54.5 million synapses",
              "Dorkenwald et al. 2024, Nature 634:124-138, doi:10.1038/s41586-024-07558-y; Schlegel et al. 2024, Nature 634:139-152, doi:10.1038/s41586-024-07686-5; "
              "Matsliah et al. 2024, Nature 634:166-180, doi:10.1038/s41586-024-07981-1; Berg et al. 2026, Cell 189:5504-5526, doi:10.1016/j.cell.2026.08.015; "
              "taste neurons: Tastekin et al. 2026, Cell 189:5527-5551, doi:10.1016/j.cell.2026.08.016; "
              "synapses: Buhmann et al. 2021, Heinrich et al. 2018; transmitters: Eckstein et al. 2024, Cell 187:2574",
              "CC BY 4.0 on Zenodo. FlyWire's own pages say CC BY-NC 4.0, so ask FlyWire before any commercial use", "https://flywire.ai", (FLYWIRE, FLYNAMES), _fly, "sugar-shiu to MN9",
              (Try("Sugar on the tongue", "Twenty taste neurons fire that Shiu and others drove as sugar neurons. MN9 is the motor neuron that stretches out the proboscis, so that the fly can feed.", (("sugar-shiu", 100),), "MN9"),
               Try("Sugar with something bitter", "The same sugar, and the taste neurons for bitter fire too. Does it still want to feed?", (("sugar-shiu", 100), ("bitter-shiu", 100)), "MN9"),
               Try("Sugar water", "The neurons for sugar and those for water fire together. Do the two help each other?", (("sugar-shiu", 100), ("water-shiu", 100)), "MN9"))),
    Published("worm-male", "The worm C. elegans, adult male", "The male has 83 more neurons than the hermaphrodite, most of them in the tail and for mating. This diagram holds 381 of its 385.", "381 neurons and 142 muscle cells", COOK, "MIT, as collected by OpenWorm", "https://openworm.org",
              (CECT, C302), _worm("worm-male", "Cook2019MaleReader", "The worm C. elegans, adult male", COOK, "sections",
                                  ("the numbers count the thin sections of the electron microscope in which a connection is seen, so they stand for its size and not for its number of synapses",
                                   "several animals were put together. Where pictures were missing, the authors filled in the front nerve cord and the throat from the other sex and copied some connections from neighbouring neurons (Cook et al. 2019, Methods)"), True),
              "touch-head to backward", TOUCH),
    Published("worm-1986", "The worm C. elegans, as first published", "The classic diagram of White, Southgate, Thomson and Brenner, completed by Varshney and others in 2011. Without the neurons of the throat, and with the muscles of the body as one. Numbers are synapses.",
              "280 neurons", "White et al. 1986, Phil. Trans. R. Soc. B 314:1-340, doi:10.1098/rstb.1986.0056; Varshney et al. 2011, PLoS Comput. Biol. 7:e1001066, doi:10.1371/journal.pcbi.1001066",
              "MIT, as collected by OpenWorm", "https://openworm.org", (CECT, C302),
              _worm("worm-1986", "VarshneyDataReader", "The worm C. elegans, as first published", "White et al. 1986, Phil. Trans. R. Soc. B 314:1-340; Varshney et al. 2011, PLoS Comput. Biol. 7:e1001066", "synapses"),
              "touch-head to backward", (*TOUCH, Try("A strong current makes it swing", "As in Kunert, Shlizerman and Kutz 2014. No real neuron reaches these voltages. The result is the rhythm: a steady input, and the network swings.",
                                                     (("PLML, PLMR", 2000),), "VB*, DB*"))),
    Published("worm-newborn", "The worm C. elegans, just hatched", "Only its brain, the nerve ring, in the first hours of life. Compare it with the adult to see what growing up adds.", "161 neurons and 17 muscle cells",
              "Witvliet et al. 2021, Nature 596:257-261, doi:10.1038/s41586-021-03778-8", "MIT, as collected by OpenWorm", "https://openworm.org", (CECT, C302),
              _worm("worm-newborn", "WitvlietDataReader1", "The worm C. elegans, just hatched", "Witvliet et al. 2021, Nature 596:257-261, doi:10.1038/s41586-021-03778-8", "synapses",
                                               ("gap junctions were mapped only where they were clearly visible, and the authors left them out of their own analysis",))),
)}


__all__ = ["PUBLISHED", "Published", "Try", "fetch", "find", "shelf"]
