"""Build the brain that NeuroLab ships: surfaces, region labels, region centres and the scan for the cuts.

You do not need to run this. The result is committed in ``src/neurolab/data``. It is here so that anyone can
check where every shape and label came from. The licences are in ``src/neurolab/data/SOURCES.md``.

Put these into one folder, unpacked:

* Colin 27, one person scanned 27 times: the 1998 version (1 mm, with the mask), the 2008 version (0.5 mm)
  and its fuzzy tissue classes, all as NIfTI. https://nist.mni.mcgill.ca/colin-27-average-brain/
* ICBM 152 nonlinear symmetric 2009c, an average of 152 people. https://nist.mni.mcgill.ca/icbm-152-nonlinear-atlases-2009/
* CerebrA, the region labels drawn on that average, with CerebrA_LabelDetails.csv. https://gin.g-node.org/anamanera/CerebrA

What happens:

1. The average brain is bent onto Colin's brain (ANTs, SyN), and the labels move with it.
2. The centre and volume of every region come from the average brain. The simulator uses them for distances, so
   they stand for people in general. The place where a region is drawn (``spot``) is Colin's.
3. Surfaces: marching cubes on the tissue, smoothing that does not shrink (Taubin 1995), fewer triangles, and for
   every point its normal, the two regions it belongs to, how much of the sky it sees and how deep in a groove it lies.
4. The scan itself, at 1.5 mm, for cutting the brain open.

Usage::

    pip install nibabel scikit-image scipy fast-simplification antspyx
    python tools/build_brain.py FOLDER_WITH_THE_FILES
"""

from __future__ import annotations

import csv
import gzip
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple, Union

import fast_simplification
import nibabel
import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from skimage import measure

OUT = Path(__file__).resolve().parents[1] / "src" / "neurolab" / "data"
LOW, HIGH = np.array([-80.0, -115.0, -80.0]), np.array([80.0, 85.0, 90.0])       # the box that coordinates are stored in, mm
NOWHERE = 255                                                                    # a point that belongs to no region
SOURCE = ("Surfaces: Colin 27 (McConnell Brain Imaging Centre). Labels: CerebrA (Manera et al. 2020), moved from the ICBM 152 average brain. "
          "center and volume are those of the average brain, spot is the place on Colin 27.")

LOBES = {
    "Frontal": ["Caudal Middle Frontal", "Lateral Orbitofrontal", "Medial Orbitofrontal", "Paracentral",
                "Pars Opercularis", "Pars Orbitalis", "Pars Triangularis", "Precentral",
                "Rostral Middle Frontal", "Superior Frontal"],
    "Parietal": ["Inferior Parietal", "Postcentral", "Precuneus", "Superior Parietal", "Supramarginal"],
    "Temporal": ["Entorhinal", "Fusiform", "Inferior temporal", "Middle Temporal", "Parahippocampal",
                 "Superior Temporal", "Transverse Temporal"],
    "Occipital": ["Cuneus", "Lateral Occipital", "Lingual", "Pericalcarine"],
    "Cingulate": ["Caudal Anterior Cingulate", "Isthmus Cingulate", "Posterior Cingulate",
                  "Rostral Anterior Cingulate"],
    "Insula": ["Insula"],
    "Deep": ["Thalamus", "Caudate", "Putamen", "Pallidum", "Hippocampus", "Amygdala", "Accumbens Area"],
}
LOBE_OF = {name: lobe for lobe, names in LOBES.items() for name in names}
CONTEXT = {
    "Cerebellum": ["Cerebellum Gray Matter", "Cerebellum White Matter", "Vermal lobules I-V",
                   "Vermal lobules VI-VII", "Vermal lobules VIII-X"],
    "Brainstem": ["Brainstem"],
}
BELOW = [n for names in CONTEXT.values() for n in names] + ["Fourth Ventricle"]



# -- files ---------------------------------------------------------------------------------------------------

def find(folder: Path, part: str) -> Path:
    hits = sorted(p for p in folder.rglob(f"*{part}*") if p.is_file())
    if not hits:
        raise SystemExit(f"{part} was not found under {folder}")
    return hits[0]


def volume(path: Path) -> np.ndarray:
    return np.asarray(nibabel.load(path).dataobj, dtype=np.float32)


def moved_labels(folder: Path) -> Path:
    """The labels of the average brain on Colin's brain. Kept in the folder, because fitting takes some minutes."""
    out = folder / "labels_hi.nii.gz"
    if out.is_file():
        return out
    import ants

    colin, mask = ants.image_read(str(find(folder, "colin27_t1_tal_lin.nii"))), ants.image_read(str(find(folder, "colin27_t1_tal_lin_mask.nii")))
    average = ants.image_read(str(find(folder, "icbm152_t1_tal_nlin_sym_09c.nii")))
    average = average * ants.image_read(str(find(folder, "icbm152_t1_tal_nlin_sym_09c_mask.nii")))
    colin = ants.n4_bias_field_correction(colin, mask=mask.clone("unsigned int")) * mask
    fit = ants.registration(colin, average, type_of_transform="SyN", syn_metric="CC", syn_sampling=3, reg_iterations=(80, 60, 30))
    labels = ants.apply_transforms(ants.image_read(str(find(folder, "colin27_t1_tal_hires.nii"))), ants.image_read(str(find(folder, "CerebrA_tal_nlin_sym_09c.nii"))),
                                   fit["fwdtransforms"], interpolator="nearestNeighbor")
    ants.image_write(labels, str(out))
    return out


# -- shapes --------------------------------------------------------------------------------------------------

def signed_volume(v: np.ndarray, f: np.ndarray) -> float:
    return float(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6.0)


def neighbours(count: int, faces: np.ndarray):
    a = np.concatenate([faces[:, 0], faces[:, 1], faces[:, 2], faces[:, 1], faces[:, 2], faces[:, 0]])
    b = np.concatenate([faces[:, 1], faces[:, 2], faces[:, 0], faces[:, 0], faces[:, 1], faces[:, 2]])
    near = coo_matrix((np.ones(a.size), (a, b)), shape=(count, count)).tocsr()
    near.data[:] = 1.0
    return near


def taubin(verts: np.ndarray, faces: np.ndarray, rounds: int) -> np.ndarray:
    """Remove voxel stair-steps without shrinking the shape."""
    near = neighbours(len(verts), faces)
    degree = np.maximum(np.asarray(near.sum(axis=1)).ravel(), 1)[:, None]
    for _ in range(rounds):
        for weight in (0.5, -0.53):
            verts = verts + weight * (near @ verts / degree - verts)
    return verts


def reorder(verts: np.ndarray, faces: np.ndarray, *extras: np.ndarray):
    """Number vertices by first use, walking along the surface, so indices compress well."""
    centre = verts[faces].mean(axis=1)
    low, span = centre.min(axis=0), np.ptp(centre, axis=0).max()
    cell = np.clip(((centre - low) / span * 63).astype(int), 0, 63)
    code = np.zeros(len(cell), dtype=np.int64)
    for bit in range(6):
        for axis in range(3):
            code |= ((cell[:, axis] >> bit) & 1).astype(np.int64) << (3 * bit + axis)
    faces = faces[np.argsort(code, kind="stable")]
    _, first = np.unique(faces.ravel(), return_index=True)
    order = faces.ravel()[np.sort(first)]
    rank = np.empty(len(verts), dtype=np.int64)
    rank[order] = np.arange(order.size)
    return verts[order], rank[faces], *[e[order] for e in extras]


def smooth(x: np.ndarray, width: float) -> np.ndarray:
    return ndimage.gaussian_filter(x, width, mode="constant")


def ball(n: int) -> np.ndarray:
    """Directions spread evenly over a sphere."""
    k = np.arange(n) + 0.5
    down, round_ = np.arccos(1 - 2 * k / n), np.pi * (1 + 5 ** 0.5) * k
    return np.column_stack([np.cos(round_) * np.sin(down), np.sin(round_) * np.sin(down), np.cos(down)])


def unit(x: np.ndarray) -> np.ndarray:
    return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)


def octahedron(n: np.ndarray) -> np.ndarray:
    """A direction in two bytes: the sphere is folded onto an octahedron, and that onto a square."""
    n = n / np.abs(n).sum(axis=1, keepdims=True)
    p, under = n[:, :2].copy(), n[:, 2] < 0
    p[under] = ((1 - np.abs(p[:, ::-1])) * np.where(p >= 0, 1.0, -1.0))[under]
    return np.round((p * 0.5 + 0.5) * 255).astype(np.uint8)


def owners(verts: np.ndarray, faces: np.ndarray, tag: np.ndarray, rounds: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The two regions that a point belongs to and the share of the first, so that borders can be drawn smooth."""
    near, ids = neighbours(len(verts), faces), np.unique(tag)
    degree = np.maximum(np.asarray(near.sum(axis=1)).ravel(), 1)
    part = (tag[:, None] == ids[None]).astype(np.float32)
    for _ in range(4):                           # clean borders first
        part = (near @ part) / degree[:, None] * 0.6 + part * 0.4
    part = (part == part.max(axis=1, keepdims=True)).astype(np.float32)
    for _ in range(rounds):
        part = (near @ part) / degree[:, None] * 0.6 + part * 0.4
    order, row = np.argsort(-part, axis=1), np.arange(len(part))
    first, share = ids[order[:, 0]], part[row, order[:, 0]]
    if part.shape[1] == 1:
        return first, first, np.ones(len(part))
    other = part[row, order[:, 1]]
    return first, ids[order[:, 1]], share / (share + other)


class Builder:
    """Turns volumes into meshes, and meshes into bytes."""

    def __init__(self, affine: np.ndarray):
        self.affine, self.back = affine, np.linalg.inv(affine[:3, :3]).T
        self.meshes: List[Dict[str, Any]] = []
        self.blobs: List[bytes] = []
        self.sky = ball(96)

    def to_mm(self, voxels: np.ndarray) -> np.ndarray:
        return voxels @ self.affine[:3, :3].T + self.affine[:3, 3]

    def to_voxels(self, mm: np.ndarray) -> np.ndarray:
        return (mm - self.affine[:3, 3]) @ self.back

    def openness(self, verts: np.ndarray, normals: np.ndarray, solid: np.ndarray, reach: float = 22.0) -> np.ndarray:
        """How much of the sky a point sees: rays through the volume until they hit something."""
        see, total = np.zeros(len(verts)), np.zeros(len(verts))
        start, size = self.to_voxels(verts + normals * 0.9), np.array(solid.shape) - 1
        for way in self.sky:
            facing = normals @ way
            up = facing > 0.05
            weight = np.where(up, facing, 0)
            total += weight
            free, base = np.ones(up.sum()), start[up]
            for step in np.geomspace(0.6, reach, 14):
                p = np.clip(np.round(base + way * step / 0.5).astype(int), 0, size)
                hit = solid[p[:, 0], p[:, 1], p[:, 2]]
                free = np.where(hit, np.minimum(free, (step / reach) ** 0.5 * 0.9), free)
            see[up] += weight[up] * free
        return see / np.maximum(total, 1e-9)

    def add(self, name: str, side: str, kind: str, field: np.ndarray, level: float, triangles: int, region: Union[int, Callable[[np.ndarray], np.ndarray]],
            rounds: int = 8, fine: float = 0.7) -> None:
        solid = field > level
        pieces, count = ndimage.label(solid)
        if count > 1:                            # the largest piece only
            sizes = np.bincount(pieces.ravel())
            sizes[0] = 0
            field = np.where((pieces == sizes.argmax()) | (pieces == 0), field, 0)
        verts, faces, _, _ = measure.marching_cubes(field, level)
        verts = taubin(self.to_mm(verts), faces, rounds)
        if signed_volume(verts, faces) < 0:
            faces = faces[:, ::-1]
        if len(faces) > triangles:
            verts, faces = fast_simplification.simplify(verts.astype(np.float32), faces.astype(np.int32), target_count=triangles, agg=6)
        verts = taubin(verts.astype(float), faces, 2)
        if signed_volume(verts, faces) < 0:
            faces = faces[:, ::-1]
        # The normal: from the volume, which is finer than the triangles, mixed with that of the triangles.
        soft = smooth(field, fine / 0.5)
        slope = [ndimage.map_coordinates(ndimage.sobel(soft, axis=k), self.to_voxels(verts).T, order=1) for k in range(3)]
        normals = -np.stack(slope, axis=1)
        normals /= np.linalg.norm(normals, axis=1, keepdims=True) + 1e-9
        flat = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
        mesh = np.zeros_like(verts)
        for k in range(3):
            np.add.at(mesh, faces[:, k], flat)
        mesh = unit(mesh)
        wrong = (normals * mesh).sum(axis=1) < 0.3
        normals[wrong] = mesh[wrong]
        normals = unit(normals * 0.65 + mesh * 0.35)
        normals[np.abs(normals).sum(axis=1) < 0.5] = (0.0, 0.0, 1.0)             # a point whose triangles cancel out
        # Light and grooves.
        near = neighbours(len(verts), faces)
        degree = np.maximum(np.asarray(near.sum(axis=1)).ravel(), 1)
        light = self.openness(verts, mesh, solid)
        light = (near @ light / degree + light) / 2
        bend = ((near @ verts / degree[:, None] - verts) * mesh).sum(axis=1)     # positive in a groove
        bend = (near @ bend / degree + bend) / 2
        bend = np.clip(bend / (np.percentile(np.abs(bend), 95) + 1e-9) * 0.5 + 0.5, 0, 1)
        if callable(region):
            first, second, share = owners(verts, faces, region(verts), 10)
        else:
            first = second = np.full(len(verts), region)
            share = np.ones(len(verts))
        self.write(name, side, kind, *reorder(verts, faces, normals, first, second, share, light, bend))

    def write(self, name: str, side: str, kind: str, verts: np.ndarray, faces: np.ndarray, normals: np.ndarray, first: np.ndarray, second: np.ndarray,
              share: np.ndarray, light: np.ndarray, bend: np.ndarray) -> None:
        grid = np.round((verts - LOW) / (HIGH - LOW) * 65535).clip(0, 65535).astype(np.int64)
        moves = np.diff(grid, axis=0, prepend=np.zeros((1, 3), dtype=np.int64)) % 65536
        flat = faces.ravel()
        newest = np.maximum.accumulate(np.concatenate([[-1], flat[:-1]])) + 1
        step = (newest - flat).astype(np.uint32)                                 # 0 means "the next new point"
        for part in (moves.T.astype("<u2"), octahedron(normals).T, first.astype(np.uint8), second.astype(np.uint8), np.round(share * 255).astype(np.uint8),
                     np.round(light * 255).clip(0, 255).astype(np.uint8), np.round(bend * 255).astype(np.uint8), step.astype("<u4")):
            raw = part.tobytes()
            if part.dtype.itemsize > 1:          # low bytes together, then high bytes: compresses better
                raw = np.frombuffer(raw, np.uint8).reshape(-1, part.dtype.itemsize).T.tobytes()
            self.blobs.append(raw)
        self.meshes.append({"name": name, "side": side, "kind": kind, "verts": len(verts), "tris": len(faces)})
        print(f"{name:16}{side:2}{len(verts):7d} points {len(faces):7d} triangles", flush=True)


# -- the brain -----------------------------------------------------------------------------------------------

def average_regions(folder: Path, number: Dict[str, Dict[str, int]]) -> List[Dict[str, Any]]:
    """Name, lobe, centre and volume (mm3) of all 76 regions on the average brain."""
    image = nibabel.load(find(folder, "CerebrA_tal_nlin_sym_09c.nii"))
    labels, affine = np.asarray(image.get_fdata()).astype(int), image.affine
    regions = []
    for lobe, names in LOBES.items():
        for name in names:
            for side in "LR":
                spots = np.argwhere(labels == number[name][side]) @ affine[:3, :3].T + affine[:3, 3]
                # The mean of a curved sheet can fall outside it: take the closest real voxel.
                inside = spots[np.argmin(((spots - spots.mean(axis=0)) ** 2).sum(axis=1))]
                title = name.replace(" Area", "").capitalize()
                regions.append({"id": title.lower().replace(" ", "-") + "-" + side.lower(), "name": title, "side": side, "lobe": lobe,
                                "center": [round(float(c), 1) for c in inside], "volume": int(len(spots)), "_label": number[name][side]})
    regions.sort(key=lambda r: (r["side"], r["lobe"] == "Deep"))
    return regions


def main(folder: Path) -> None:
    with open(find(folder, "LabelDetails.csv"), newline="", encoding="utf-8-sig") as handle:
        number = {row["Label Name"].strip(): {"R": int(row["RH Label"]), "L": int(row["LH Labels"])} for row in csv.DictReader(handle)}
    regions = average_regions(folder, number)
    index = {r["_label"]: i for i, r in enumerate(regions)}
    labels = volume(moved_labels(folder)).astype(np.int16)
    fuzzy = find(folder, "GM.nii").parent
    grey, white = volume(fuzzy / "GM.nii") * 255, volume(fuzzy / "WM.nii") * 255
    scan = volume(find(folder, "colin27_t1_tal_hires.nii"))
    build = Builder(nibabel.load(fuzzy / "GM.nii").affine)

    # Every voxel gets the nearest label. That splits the cerebrum from what lies below it.
    nearest = ndimage.distance_transform_edt(labels == 0, return_distances=False, return_indices=True)
    spread = labels[tuple(nearest)]
    del nearest
    below = np.isin(spread, [number[n][s] for n in BELOW for s in "LR"])
    mask = ndimage.zoom(volume(find(folder, "colin27_t1_tal_lin_mask.nii")), 2, order=0)[:362, :434, :362] > 0.5
    mask = ndimage.binary_erosion(mask, iterations=1)
    x = np.arange(labels.shape[0]) * build.affine[0, 0] + build.affine[0, 3]
    tissue = (white + 0.86 * grey) * mask        # a little less for grey matter keeps the grooves open
    for name in ("Lateral Ventricle", "Inferior Lateral Ventricle", "Third Ventricle"):
        tissue[np.isin(labels, list(number[name].values()))] = 1.0
    # Vessels and the skin of the brain are thin: an opening takes them away.
    core = ndimage.binary_dilation(ndimage.binary_opening(tissue > 0.5, iterations=2), iterations=2)
    tissue = tissue * core

    for side, keep in (("L", x < 0), ("R", x > 0)):
        half = smooth(tissue * keep[:, None, None] * ~below, 0.9)
        cortex = {number[n][side]: index[number[n][side]] for lobe, names in LOBES.items() if lobe != "Deep" for n in names}
        away, where = ndimage.distance_transform_edt(~np.isin(labels, list(cortex)), return_indices=True)
        closest = labels[tuple(where)]
        del where

        def region(verts: np.ndarray, away: np.ndarray = away, closest: np.ndarray = closest, cortex: Dict[int, int] = cortex) -> np.ndarray:
            at = tuple(np.clip(np.round(build.to_voxels(verts)).astype(int), 0, np.array(labels.shape) - 1).T)
            return np.where(away[at] > 10, NOWHERE, np.array([cortex[k] for k in closest[at]]))

        build.add("Cortex", side, "cortex", half, 0.56, 150_000, region)
        for name in LOBES["Deep"]:
            body = smooth((labels == number[name][side]).astype(np.float32), 2.0)
            build.add(name.replace(" Area", ""), side, "deep", body, 0.45, 2600, index[number[name][side]], rounds=20, fine=1.2)
    for name, parts in CONTEXT.items():
        mine = smooth(np.isin(spread, [number[n][s] for n in parts for s in "LR"]).astype(np.float32), 1.5)
        if name == "Cerebellum":
            body = smooth(np.clip((white * 1.0 + 0.72 * grey) * mask * (mine > 0.5), 0, 1), 0.7)
        else:
            body = smooth(np.maximum(tissue, (white + grey) * mask), 1.4) * (mine > 0.5)
        build.add(name, "", "context", body, 0.52, 60_000 if name == "Cerebellum" else 6000, NOWHERE, rounds=6)

    for r in regions:                            # where a region lies on this brain, for drawing pathways
        spots = np.argwhere(labels == r.pop("_label"))
        here = spots[np.argmin(((spots - spots.mean(axis=0)) ** 2).sum(axis=1))]
        r["spot"] = [round(float(c), 1) for c in build.to_mm(here[None])[0]]

    # The scan for the cuts: every third voxel, 0 outside, 1 to 255 inside, and the region of each voxel.
    clean, s = ndimage.binary_fill_holes(ndimage.binary_closing(core, iterations=3)), 3
    grey_level = smooth(np.where(ndimage.binary_dilation(clean, iterations=1), scan, 0), 1.2)[::s, ::s, ::s]
    inside = clean[::s, ::s, ::s]
    top, floor = np.percentile(grey_level[inside], 99.8), np.percentile(grey_level[inside], 0.5) * 0.5
    grey_level = np.where(inside, 1 + np.clip((grey_level - floor) / (top - floor), 0, 1) * 254, 0).astype(np.uint8)
    code = np.full(256, NOWHERE, np.uint8)
    for k, i in index.items():
        code[k] = i
    away, where = ndimage.distance_transform_edt(~np.isin(labels, list(index)), return_distances=True, return_indices=True)
    named = code[labels[tuple(where)]]
    named[(away > 6) | below] = NOWHERE
    named = np.where(inside, named[::s, ::s, ::s], NOWHERE)

    head = {"source": SOURCE, "space": "MNI152 millimetres: x right, y front, z up", "low": LOW.tolist(), "high": HIGH.tolist(),
            "scan": {"shape": list(grey_level.shape), "start": build.to_mm(np.zeros((1, 3)))[0].tolist(), "step": [s * 0.5] * 3},
            "meshes": build.meshes, "regions": regions}
    (OUT / "brain.json").write_text(json.dumps(head, separators=(",", ":")) + "\n", encoding="utf-8")
    packed = gzip.compress(b"".join(build.blobs), 9, mtime=0)
    (OUT / "brain.mesh.gz").write_bytes(packed)
    (OUT / "brain.scan.gz").write_bytes(gzip.compress(grey_level.transpose(2, 1, 0).tobytes() + named.transpose(2, 1, 0).tobytes(), 9, mtime=0))
    print(f"{len(regions)} regions, {sum(m['tris'] for m in build.meshes)} triangles, {len(packed) / 1024:.0f} kB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
