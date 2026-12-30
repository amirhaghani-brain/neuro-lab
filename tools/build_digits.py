"""Build ``src/neurolab/data/digits.gz`` from the "Optical Recognition of Handwritten Digits" data set.

    python tools/build_digits.py FOLDER_WITH_THE_UNPACKED_ZIP

The zip comes from https://archive.ics.uci.edu/dataset/80 (E. Alpaydin and C. Kaynak, 1998, CC BY 4.0). It holds the
original pictures of 32 by 32 points as text, and the same digits reduced to 8 by 8. The second are used here only to
check that the first were read correctly.
"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

import numpy as np

LEARN, OTHERS = ("optdigits-orig.tra", "optdigits-orig.cv", "optdigits-orig.wdep"), ("optdigits-orig.windep",)


def pictures(path: Path):
    rows = [line for line in path.read_text().splitlines() if len(line.strip()) in (1, 32) and set(line.strip()) <= set("0123456789")]
    out, labels, now = [], [], []
    for row in rows:
        row = row.strip()
        if len(row) == 32:
            now.append([int(c) for c in row])
        elif len(now) == 32:
            out.append(now)
            labels.append(int(row))
            now = []
    return np.array(out, dtype=np.uint8), np.array(labels, dtype=np.uint8)


def main(folder: Path) -> None:
    parts = [pictures(folder / name) for name in (*LEARN, *OTHERS)]
    x, y = np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])
    known = sum(len(parts[i][0]) for i in range(len(LEARN)))
    small = x.reshape(len(x), 8, 4, 8, 4).sum(axis=(2, 4)).reshape(len(x), 64)
    for name, ours in (("optdigits.tra", np.c_[small, y][:known]), ("optdigits.tes", np.c_[small, y][known:])):
        theirs = np.loadtxt(folder / name, delimiter=",", dtype=int)
        same = {tuple(r) for r in ours.astype(int).tolist()} ^ {tuple(r) for r in theirs.tolist()}
        print(f"{name}: {len(theirs)} digits, {len(ours)} here, {len(same)} that differ")
        if same or len(ours) != len(theirs):
            raise SystemExit("The pictures do not agree with the reduced ones.")
    data = np.array([len(x), known], dtype="<u4").tobytes() + y.tobytes() + np.packbits(x.reshape(len(x), -1), axis=1).tobytes()
    target = Path(__file__).resolve().parent.parent / "src" / "neurolab" / "data" / "digits.gz"
    target.write_bytes(gzip.compress(data, 9, mtime=0))
    print(f"{target.name}: {target.stat().st_size / 1000:.0f} kB, {known} digits to learn from, {len(x) - known} by other people")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
