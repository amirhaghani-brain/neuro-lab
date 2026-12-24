"""Build the brain NeuroLab ships: surfaces, region labels and region centres.

You do not need to run this. The result is committed in ``src/neurolab/data``.
It is here so anyone can check where every shape and label came from.

Sources, both free to reuse and redistribute:

* ICBM 152 nonlinear symmetric 2009c average brain. Copyright (C) 1993-2009
  Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological
  Institute, McGill University. Permission to use, copy, modify and distribute
  for any purpose without fee, provided the notice is kept.
  https://nist.mni.mcgill.ca/icbm-152-nonlinear-atlases-2009/
* CerebrA region labels, CC0 1.0. Manera et al. 2020, Scientific Data 7:237.
  https://gin.g-node.org/doi/CerebrA

Usage::

    pip install nibabel scikit-image scipy fast-simplification
    python tools/build_brain.py FOLDER_WITH_THE_NII_FILES
"""

from __future__ import annotations

import csv
import gzip
import json
import sys
from pathlib import Path

import fast_simplification
import nibabel
import numpy as np
from scipy import ndimage
from skimage import measure

OUT = Path(__file__).resolve().parents[1] / "src" / "neurolab" / "data"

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


def surface(field: np.ndarray, level: float, affine: np.ndarray, triangles: int) -> tuple[np.ndarray, np.ndarray]:
    """Marching cubes, largest piece only, light smoothing, then fewer triangles."""
    solid, count = ndimage.label(field > level)
    if count > 1:
        sizes = np.bincount(solid.ravel())
        sizes[0] = 0
        field = np.where((solid == sizes.argmax()) | (solid == 0), field, 0.0)
    padded = np.pad(field, 1)
    verts, faces, _, _ = measure.marching_cubes(padded, level)
    verts = (verts - 1) @ affine[:3, :3].T + affine[:3, 3]
    verts = taubin(verts, faces, 12)
    if len(faces) > triangles:
        verts, faces = fast_simplification.simplify(
            verts.astype(np.float32), faces.astype(np.int32), target_count=triangles, agg=8)
    verts = taubin(verts, faces, 2)
    if signed_volume(verts, faces) < 0:
        faces = faces[:, ::-1]
    return verts, faces


def signed_volume(v: np.ndarray, f: np.ndarray) -> float:
    return float(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6.0)


def neighbours(count: int, faces: np.ndarray):
    from scipy.sparse import coo_matrix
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


def sample(volume: np.ndarray, points: np.ndarray, affine: np.ndarray, order: int = 1) -> np.ndarray:
    index = (points - affine[:3, 3]) @ np.linalg.inv(affine[:3, :3]).T
    return ndimage.map_coordinates(volume, index.T, order=order, mode="nearest")


def tidy_labels(labels: np.ndarray, near, rounds: int = 6) -> np.ndarray:
    """Majority vote among neighbours, so borders are clean."""
    from scipy.sparse import coo_matrix
    for _ in range(rounds):
        vote = coo_matrix((np.ones(labels.size), (np.arange(labels.size), labels))).tocsr()
        tally = (near @ vote + 1.5 * vote).toarray()
        labels = tally.argmax(axis=1)
    return labels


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


def main(folder: Path) -> None:
    def find(part: str) -> Path:
        hits = sorted(folder.rglob(f"*{part}*"))
        if not hits:
            raise SystemExit(f"{part} not found under {folder}")
        return hits[0]

    grey_img = nibabel.load(find("gm_tal_nlin_sym_09c.nii"))
    affine = grey_img.affine
    grey = np.asarray(grey_img.get_fdata(), dtype=np.float32)
    white = np.asarray(nibabel.load(find("wm_tal_nlin_sym_09c.nii")).get_fdata(), dtype=np.float32)
    labels = np.asarray(nibabel.load(find("CerebrA_tal_nlin_sym_09c.nii")).get_fdata()).astype(int)
    with open(find("LabelDetails.csv"), newline="", encoding="utf-8-sig") as handle:
        table = list(csv.DictReader(handle))
    number = {}
    for row in table:
        name = row["Label Name"].strip()
        number[name] = {"R": int(row["RH Label"]), "L": int(row["LH Labels"])}

    regions = []
    for lobe, names in LOBES.items():
        for name in names:
            for side in "LR":
                spots = np.argwhere(labels == number[name][side]) @ affine[:3, :3].T + affine[:3, 3]
                middle = spots.mean(axis=0)
                # The mean of a curved sheet can fall outside it: use the closest real voxel.
                inside = spots[np.argmin(((spots - middle) ** 2).sum(axis=1))]
                title = name.replace(" Area", "").capitalize()
                regions.append({
                    "id": title.lower().replace(" ", "-") + "-" + side.lower(), "name": title, "side": side,
                    "lobe": lobe, "center": [round(float(c), 1) for c in inside],
                    "volume": int(len(spots)), "_label": number[name][side],
                })
    regions.sort(key=lambda r: (r["side"], r["lobe"] == "Deep"))
    index_of = {r["_label"]: i for i, r in enumerate(regions)}

    # Give every voxel the nearest label, then split cerebrum from cerebellum.
    nearest = ndimage.distance_transform_edt(labels == 0, return_distances=False, return_indices=True)
    spread = labels[tuple(nearest)]
    below = np.isin(spread, [number[n][s] for n in BELOW for s in "LR"])
    x = np.arange(labels.shape[0]) * affine[0, 0] + affine[0, 3]
    # Weighting grey matter down opens the folds that averaging had blurred shut.
    tissue = white + 0.62 * grey
    tissue = np.clip(tissue + 1.1 * (tissue - ndimage.gaussian_filter(tissue, 2.0)), 0, 1.4)
    tissue = ndimage.gaussian_filter(tissue, 0.85)  # closes pin-holes left by the sharpening
    for name in ("Lateral Ventricle", "Inferior Lateral Ventricle", "Third Ventricle"):
        tissue[np.isin(labels, list(number[name].values()))] = 1.0

    meshes, blobs = [], []
    low, high = np.array([-80.0, -115.0, -75.0]), np.array([80.0, 85.0, 90.0])

    def add(name: str, side: str, kind: str, field: np.ndarray, level: float, triangles: int, region) -> None:
        verts, faces = surface(field, level, affine, triangles)
        near = neighbours(len(verts), faces)
        occupied = ndimage.gaussian_filter((field > level).astype(np.float32), 3.2)
        depth = np.clip((sample(occupied, verts, affine) - 0.30) / 0.45, 0, 1)
        tag = region(verts, near) if callable(region) else np.full(len(verts), region)
        verts, faces, tag, depth = reorder(verts, faces, tag, depth)
        grid = np.round((verts - low) / (high - low) * 65535).clip(0, 65535).astype(np.int64)
        moves = np.diff(grid, axis=0, prepend=np.zeros((1, 3), dtype=np.int64)) % 65536
        flat = faces.ravel()
        newest = np.maximum.accumulate(np.concatenate([[-1], flat[:-1]])) + 1
        step = (newest - flat).astype(np.uint32)  # 0 means "the next new vertex"
        for part in (moves.T.astype("<u2"), tag.astype(np.uint8), np.round(depth * 255).astype(np.uint8),
                     step.astype("<u4")):
            raw = part.tobytes()
            if part.dtype.itemsize > 1:  # store low bytes together, then high bytes: compresses better
                raw = np.frombuffer(raw, np.uint8).reshape(-1, part.dtype.itemsize).T.tobytes()
            blobs.append(raw)
        meshes.append({"name": name, "side": side, "kind": kind, "verts": len(verts), "tris": len(faces)})
        print(f"{name:22}{side}  {len(verts):6d} vertices {len(faces):6d} triangles")

    for side, keep in (("L", x < 0), ("R", x > 0)):
        half = tissue * keep[:, None, None] * ~below
        cortex = {number[n][side]: index_of[number[n][side]]
                  for lobe, names in LOBES.items() if lobe != "Deep" for n in names}
        ribbon = np.isin(labels, list(cortex))
        away, where = ndimage.distance_transform_edt(~ribbon, return_indices=True)
        closest = labels[tuple(where)]

        def name_vertices(verts, near, away=away, closest=closest, cortex=cortex):
            spot = np.round((verts - affine[:3, 3]) @ np.linalg.inv(affine[:3, :3]).T).astype(int)
            spot = np.clip(spot, 0, np.array(labels.shape) - 1)
            tags = np.array([cortex[v] for v in closest[tuple(spot.T)]])
            tags = np.where(away[tuple(spot.T)] > 5.0, 255, tags)
            return tidy_labels(tags, near)

        add("Cortex", side, "cortex", half, 0.52, 56000, name_vertices)
        for name in LOBES["Deep"]:
            solid = ndimage.gaussian_filter((labels == number[name][side]).astype(np.float32), 0.9)
            add(name.replace(" Area", ""), side, "deep", solid, 0.45, 900, index_of[number[name][side]])
    for name, parts in CONTEXT.items():
        mine = np.isin(spread, [number[n][s] for n in parts for s in "LR"])
        body = (white + 0.62 * grey) * mine
        if name == "Cerebellum":
            body = np.clip(body + 1.2 * (body - ndimage.gaussian_filter(body, 1.6)), 0, 1.4) * mine
        add(name, "", "context", body, 0.5, 15000 if name == "Cerebellum" else 2500, 255)

    for r in regions:
        r.pop("_label")
    header = {
        "source": "ICBM 152 nonlinear symmetric 2009c average brain with CerebrA labels (Manera et al. 2020)",
        "space": "MNI152 millimetres: x right, y front, z up",
        "low": low.tolist(), "high": high.tolist(), "meshes": meshes, "regions": regions,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "brain.json").write_text(json.dumps(header, separators=(",", ":")) + "\n", encoding="utf-8")
    packed = gzip.compress(b"".join(blobs), 9, mtime=0)
    (OUT / "brain.mesh.gz").write_bytes(packed)
    print(f"{len(regions)} regions, {sum(m['tris'] for m in meshes)} triangles, {len(packed) / 1024:.0f} KB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
