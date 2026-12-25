"""Read the first version of Neurodata Without Borders, the format of the Allen Cell Types Database.

Neo reads the second version. The first one is only a tidy HDF5 file: one voltage and one
current for each sweep, and the name of the protocol beside it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from ..recording import Recording, Trace


def is_first_version(path: Path) -> Optional[bool]:
    """Whether the file is NWB 1.x, or None if it cannot be told without h5py."""
    try:
        import h5py
    except ImportError:
        return None
    try:
        with h5py.File(path, "r") as box:
            return "nwb_version" in box
    except OSError:
        return False


def _text(value: Any) -> str:
    value = value[()] if hasattr(value, "shape") else value
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def read_first_version(path: Path, sweep: str = "") -> Recording:
    """``sweep`` is a number, a protocol such as ``Long Square``, or empty for the protocol with the most different steps."""
    import h5py

    with h5py.File(path, "r") as box:
        volts, amps = box["acquisition/timeseries"], box["stimulus/presentation"]
        names = sorted((n for n in volts if n in amps and "data" in volts[n]), key=lambda n: (len(n), n))
        if not names:
            raise ValueError(f"{path.name} holds no sweeps with both a voltage and a current")
        kinds: Dict[str, List[str]] = {}
        for n in names:
            kinds.setdefault(_text(volts[n]["aibs_stimulus_name"]) if "aibs_stimulus_name" in volts[n] else "sweeps", []).append(n)
        ask = sweep.strip().lower()

        def size(n: str) -> float:
            return round(float(volts[n]["aibs_stimulus_amplitude_pa"][()]), 1) if "aibs_stimulus_amplitude_pa" in volts[n] else 0.0

        if ask.isdigit():
            chosen = [n for n in names if n.rsplit("_", 1)[-1] == ask]
        elif ask in ("", "all"):
            square = [k for k in kinds if k.lower() == "long square"]
            chosen = kinds[square[0] if square else max(kinds, key=lambda k: len({size(n) for n in kinds[k]}))]
        else:
            chosen = next((v for k, v in kinds.items() if k.lower() == ask), None) or next((v for k, v in kinds.items() if k.lower().startswith(ask)), [])
        if not chosen:
            raise ValueError(f"{path.name} has no sweep called '{sweep}'. It has: " + ", ".join(f"{k} ({len(v)})" for k, v in kinds.items()))
        rates = {float(volts[n]["starting_time"].attrs["rate"]) for n in chosen}
        rate = max(rates)
        chosen = [n for n in chosen if float(volts[n]["starting_time"].attrs["rate"]) == rate]
        count = min(volts[n]["data"].shape[0] for n in chosen)
        step = 1000.0 / rate
        # The numbers are volts and amperes, whatever the conversion factor beside them says.
        v = np.array([volts[n]["data"][:count] for n in chosen], dtype=float) * 1e3
        i = np.array([amps[n]["data"][:count] for n in chosen], dtype=float) * 1e12
        subject = {k: _text(box["general/subject"][k]) for k in ("species", "age", "sex") if "general/subject" in box and k in box["general/subject"]}
    kind = next(k for k, group in kinds.items() if chosen[0] in group)
    labels = [f"sweep {n.rsplit('_', 1)[-1]}" for n in chosen]
    rec = Recording(path.stem, count * step, np.empty(0), np.empty(0, dtype=int), 0,
                    [Trace("voltage", np.nan_to_num(v, nan=0.0), step, "mV", labels), Trace("current", np.nan_to_num(i, nan=0.0), step, "pA", labels)])
    others = ", ".join(f"{k} ({len(g)})" for k, g in kinds.items() if k != kind)
    rec.meta["notes"] = [f"{len(chosen)} sweeps of the protocol '{kind}'." + (f" The file also has: {others}. Choose one with --sweep." if others else "")]
    if subject:
        rec.meta["notes"].append("From a " + ", ".join(subject.values()) + ".")
    return rec
