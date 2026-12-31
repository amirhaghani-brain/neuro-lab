"""Open a recording from almost anywhere and turn it into a :class:`Recording`.

The aim is that you can hand over the file you have, without writing a loader.
Whatever has to be guessed, such as whether times are in seconds, is written
down in ``meta["notes"]`` and shown to you, and every guess can be overruled.
"""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .edf import read_edf
from .nwb import is_first_version, read_first_version
from .opendata import name_events
from ..owntools import Reader, own_readers, read_with, reader_of
from ..recording import Recording, Trace
from ...core.package import pip
from ...core.packs import here, trusted

TEXT = {".csv", ".tsv", ".txt", ".dat", ".asc"}
LAB_FORMATS = {
    ".abf": "Axon", ".nwb": "Neurodata Without Borders", ".nix": "NIX", ".smr": "Spike2", ".smrx": "Spike2",
    ".plx": "Plexon", ".pl2": "Plexon", ".ns5": "Blackrock", ".ns6": "Blackrock", ".nev": "Blackrock",
    ".ncs": "Neuralynx", ".nse": "Neuralynx", ".rhd": "Intan", ".rhs": "Intan", ".edf": "EDF", ".bdf": "BDF", ".vhdr": "BrainVision",
    ".axgd": "AxoGraph", ".axgx": "AxoGraph", ".dat_heka": "HEKA", ".mcd": "MCS", ".continuous": "Open Ephys",
}
TIME_UNITS = {"s": 1000.0, "sec": 1000.0, "secs": 1000.0, "second": 1000.0, "seconds": 1000.0,
              "ms": 1.0, "msec": 1.0, "millisecond": 1.0, "milliseconds": 1.0,
              "us": 0.001, "usec": 0.001, "microseconds": 0.001}
VOLT_UNITS = {"v": 1000.0, "volt": 1000.0, "volts": 1000.0, "mv": 1.0, "uv": 0.001, "nv": 1e-6}
AMP_UNITS = {"a": 1e12, "na": 1000.0, "pa": 1.0, "ua": 1e6}


ARRAYS = {".npy", ".npz", ".mat"}


def list_recordings(workspace: Path) -> List[Path]:
    """Files that look like recordings: in data/ or recordings/, and next to the project files."""
    sure = {*LAB_FORMATS, *ARRAYS, ".csv", ".tsv", *(e for r in own_readers(workspace) for e in r.endings)}
    found = [f for f in workspace.iterdir() if f.is_file() and f.suffix.lower() in sure] if workspace.is_dir() else []
    for folder in ("data", "recordings"):
        for root, dirs, names in os.walk(workspace / folder):
            dirs[:] = sorted(d for d in dirs if not d.startswith((".", "__")))
            found += [Path(root) / n for n in names if Path(n).suffix.lower() in sure | TEXT and "readme" not in n.lower()]
    return sorted(f for f in found if not f.name.startswith("."))


class CannotRead(ValueError):
    """The file could not be understood. The message says what to do."""


def open_recording(
    path: Path,
    *,
    kind: str = "auto",
    time_unit: str = "",
    rate: Optional[float] = None,
    threshold: Optional[float] = None,
    variable: str = "",
    sweep: str = "",
    reader: str = "",
) -> Recording:
    """Read spike times or a voltage recording.

    ``kind``       ``spikes``, ``voltage`` or ``auto``
    ``time_unit``  ``s``, ``ms`` or ``us``, when the file does not say
    ``rate``       samples per second, for signals saved without a time column
    ``threshold``  spike threshold in mV, instead of the automatic one
    ``variable``   which column or array to use, when there are several
    ``sweep``      which sweep to read from a file with several: a number, or ``all``. Default: the first
    ``reader``     a Python file of yours with a function ``read``, instead of the one that fits the ending. It runs
    """
    path = Path(path).expanduser()
    if not path.is_file():
        raise CannotRead(f"There is no file at {path}")
    if path.stat().st_size == 0:
        raise CannotRead(f"{path.name} is empty")
    if time_unit and time_unit.lower() not in TIME_UNITS:
        raise CannotRead(f"unknown time unit '{time_unit}'. Use s, ms or us")
    if kind not in ("auto", "spikes", "voltage"):
        raise CannotRead(f"unknown kind '{kind}'. Use spikes, voltage or auto")
    suffix = path.suffix.lower()
    own, waits = (reader_of(Path(reader)), None) if reader else _own_reader(path)
    if own is not None:                                  # a reader of your own goes first, also for endings that are known here
        try:
            got = read_with(own, path)
        except ValueError as error:
            raise CannotRead(str(error)) from None
        rec = got if isinstance(got, Recording) else _from_arrays(got, path, kind, time_unit, rate, variable)
        rec.meta.setdefault("notes", [])
        rec.meta["notes"] = [*rec.meta["notes"], f"Read with {own.file.name}, a reader of your own"]
    elif suffix == ".npz":
        with np.load(path, allow_pickle=False) as box:
            names = list(box.files)
            if "header" in names:
                return Recording.load(path)
            arrays = {n: np.asarray(box[n]) for n in names}
        rec = _from_arrays(arrays, path, kind, time_unit, rate, variable)
    elif suffix == ".npy":
        rec = _from_arrays({"data": np.load(path, allow_pickle=False)}, path, kind, time_unit, rate, "")
    elif suffix == ".mat":
        rec = _from_arrays(_read_mat(path), path, kind, time_unit, rate, variable)
    elif suffix in TEXT:
        rec = _from_table(path, kind, time_unit, rate, variable)
    elif suffix in (".edf", ".bdf"):
        try:
            rec = read_edf(path)
        except ValueError as error:
            raise CannotRead(str(error)) from None
        name_events(rec, path)
    elif suffix == ".nwb" and is_first_version(path) in (True, None):
        if is_first_version(path) is None:
            raise CannotRead(f"Reading NWB files needs the h5py library: {pip('h5py')}")
        try:
            rec = read_first_version(path, sweep)
        except (ValueError, KeyError, OSError) as error:
            raise CannotRead(str(error)) from None
    else:
        rec = _from_neo(path, sweep)
    rec.name = path.stem
    rec.meta.setdefault("kind", "file")
    rec.meta["source"] = path.name
    rec.meta.setdefault("notes", [])
    if waits is not None:
        rec.meta["notes"].append(f"Read without {waits.file.name}, which was not used because nobody said yet that its Python may run")
    if rec.units == 0 and rec.trace("voltage") is not None:
        find_spikes(rec, threshold)
    return rec


# -- tables and arrays -------------------------------------------------------


def _read_table(path: Path) -> Tuple[List[str], np.ndarray, List[str]]:
    """Column names, numbers, and the names behind the numbers when neurons are named in words."""
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = [ln for ln in raw.splitlines() if ln.strip() and not ln.lstrip().startswith(("#", "%", "//"))]
    if not lines:
        raise CannotRead(f"{path.name} has no data in it")
    probe = lines[min(len(lines) - 1, 1)]
    mark = next((m for m in ("\t", ";", ",") if m in probe), None)
    rows = [row for row in csv.reader(lines, delimiter=mark)] if mark else [ln.split() for ln in lines]
    rows = [[cell.strip() for cell in row] for row in rows]
    words: List[str] = []
    at = next((j for j, name in enumerate(rows[0]) if _is_id(name)), None)
    if at is not None and any(len(row) > at and not _is_number(row[at]) for row in rows[1:]):
        words = list(dict.fromkeys(row[at] for row in rows[1:] if len(row) > at))
        place = {word: str(k) for k, word in enumerate(words)}
        rows[1:] = [[*row[:at], place[row[at]], *row[at + 1:]] if len(row) > at else row for row in rows[1:]]

    def numeric(row: Sequence[str]) -> bool:
        try:
            [float(c) for c in row if c]
            return any(row)
        except ValueError:
            return False

    first = next((i for i, row in enumerate(rows[:200]) if numeric(row)), None)
    if first is None:
        raise CannotRead(f"No numbers found in {path.name}. NeuroLab needs a table of numbers.")
    names = rows[first - 1] if first else []
    width = max(len(row) for row in rows[first:first + 50])
    data = np.full((len(rows) - first, width), np.nan)
    for i, row in enumerate(rows[first:]):
        for j, cell in enumerate(row[:width]):
            if cell:
                try:
                    data[i, j] = float(cell)
                except ValueError:
                    raise CannotRead(f"'{cell}' in {path.name}, row {first + i + 1}, is not a number") from None
    names = [names[j] if j < len(names) else "" for j in range(width)]
    return names, data, words


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _unit(label: str, table: Dict[str, float]) -> Optional[str]:
    """Find a unit in a column title such as ``Vm (mV)``, ``time_ms`` or ``t [s]``."""
    text = label.lower().replace("µ", "u").replace("μ", "u")
    for word in re.findall(r"[\(\[]\s*([a-z]+)\s*[\)\]]", text):
        if word in table:
            return word
    words = [w for w in re.split(r"[^a-z]+", text) if w]
    # A column that is only called "v" or "i" names a quantity, not a unit.
    return next((w for w in words[::-1] if w in table and (len(w) > 1 or len(words) > 1)), None)


def _without_unit(label: str, unit: Optional[str]) -> str:
    """``Fz (uV)`` becomes ``Fz``: its values are kept in mV, so the unit of the file would be wrong beside them."""
    if not unit:
        return label
    word = re.escape(unit).replace("u", "[uµμ]", 1) if unit[0] == "u" else re.escape(unit)
    return re.sub(rf"\s*[\(\[]\s*{word}\s*[\)\]]|[\s_./-]+{word}$|^{word}$", "", label, flags=re.IGNORECASE).strip()


def _is_time(label: str) -> bool:
    return bool(re.match(r"^\s*(t|time|times|timestamp|timestamps|spike[_ ]?times?)\b|^t(ime)?[_ \(\[]", label.lower()))


def _is_id(label: str) -> bool:
    return bool(re.search(r"\b(id|ids|unit|units|neuron|neurons|cell|cells|cluster|clusters|channel|index|i)\b",
                          label.lower().replace("_", " ")))


def _is_current(label: str) -> bool:
    return bool(re.search(r"\b(i|current|stim|stimulus|command|inj|injected|im)\b", label.lower().replace("_", " "))
                or _unit(label, {k: v for k, v in AMP_UNITS.items() if k != "a"}))


def _time_scale(values: np.ndarray, label: str, asked: str, regular: bool, notes: List[str]) -> float:
    """Factor that turns the file's times into milliseconds."""
    if asked:
        return TIME_UNITS[asked.lower()]
    named = _unit(label, TIME_UNITS)
    if named:
        return TIME_UNITS[named]
    if regular:  # samples are never seconds apart, nor millions per second
        step = float(np.median(np.diff(values)))
        guess = "s" if step < 0.002 else "ms"
        why = f"samples are {step:g} apart"
    else:
        gaps = np.diff(np.sort(values))
        gaps = gaps[gaps > 0]
        whole = np.allclose(values, np.round(values))
        typical = float(np.median(gaps)) if gaps.size else float(values.max(initial=1.0))
        guess = "s" if typical < 1.0 and not whole else "ms"
        why = f"typical gaps are {typical:.3g}"
    notes.append(f"The file does not say which time unit it uses. Assumed {guess}, because {why}. "
                 f"Use --time-unit to change this.")
    return TIME_UNITS[guess]


def _from_table(path: Path, kind: str, time_unit: str, rate: Optional[float], variable: str) -> Recording:
    names, data, words = _read_table(path)
    notes: List[str] = []
    if data.shape[1] == 1:
        column = data[~np.isnan(data[:, 0]), 0]
        return _from_vector(column, names[0], kind, time_unit, rate, notes, path)

    time_at = next((j for j, n in enumerate(names) if _is_time(n)), None)
    id_at = next((j for j, n in enumerate(names) if _is_id(n) and j != time_at), None)
    whole = [bool(np.allclose(c[~np.isnan(c)], np.round(c[~np.isnan(c)]))) for c in data.T]
    if time_at is None:
        rising = [j for j in range(data.shape[1]) if _regular(data[:, j])]
        if rising:
            time_at = rising[0]
        elif data.shape[1] == 2 and kind != "voltage" and whole[0] != whole[1]:
            time_at, id_at = (1, 0) if whole[0] else (0, 1)
            notes.append(f"Took column {time_at + 1} as spike times and column {id_at + 1} as neuron numbers.")
    regular = time_at is not None and _regular(data[:, time_at])
    rounded = None
    if time_at is not None and not regular and id_at is None and kind != "spikes" and data.shape[1] > 1:
        rounded = _rounded_clock(data[:, time_at])
        regular = rounded is not None
        if not regular:
            _no_pause(data[:, time_at], [n for j, n in enumerate(names) if j != time_at], path)

    if time_at is not None and not regular and kind != "voltage":
        keep = ~np.isnan(data[:, time_at])
        stamps = data[keep, time_at]
        scale = _time_scale(stamps, names[time_at], time_unit, False, notes)
        labels: List[str] = []
        ids = np.zeros(stamps.size, dtype=int)
        if id_at is not None:
            real, ids = np.unique(data[keep, id_at], return_inverse=True)
            labels = [words[int(v)] if words else f"neuron {v:g}" for v in real]
        return _spikes(stamps * scale, ids.ravel(), labels, notes)

    if time_at is None and kind == "spikes":  # one neuron per column
        flat = [data[~np.isnan(data[:, j]), j] for j in range(data.shape[1])]
        scale = _time_scale(np.concatenate(flat), names[0], time_unit, False, notes)
        ids = np.concatenate([np.full(f.size, j) for j, f in enumerate(flat)])
        return _spikes(np.concatenate(flat) * scale, ids, [n or f"neuron {j}" for j, n in enumerate(names)], notes)

    if time_at is None:
        if not rate:
            raise CannotRead(
                f"{path.name} has {data.shape[1]} columns but none looks like time. "
                f"Say how fast it was sampled, for example --rate 10000, or use --kind spikes.")
        step = 1000.0 / rate
    else:
        data = data[~np.isnan(data[:, time_at])]
        scale = _time_scale(data[:, time_at], names[time_at], time_unit, True, notes)
        step = (rounded or float(np.median(np.diff(data[:, time_at])))) * scale
        if rounded:
            notes.append(f"The times in the file are rounded. From the first and the last one it has {1000.0 / step:,.6g} samples a second.")
    others = [j for j in range(data.shape[1]) if j != time_at]
    if variable:
        others = [j for j in others if names[j].lower() == variable.lower()]
        if not others:
            raise CannotRead(f"no column called '{variable}'. Columns: {', '.join(n or '?' for n in names)}")
    data = _whole(names, data, others, notes, path)
    others = [j for j in others if not np.isnan(data[:, j]).all()]
    current = [j for j in others if _is_current(names[j])]
    volts = [j for j in others if j not in current] or others
    return _signals([(names[j], data[:, j]) for j in volts],
                    [(names[j], data[:, j]) for j in current if j not in volts], step, notes)


def _whole(names: Sequence[str], data: np.ndarray, columns: Sequence[int], notes: List[str], path: Path) -> np.ndarray:
    """A table in which every moment has a value. A row that is thrown away in the middle would move everything after it,
    so a hole is filled with a straight line, and the notes say where. A column without any value stays empty."""
    holes = np.isnan(data)
    empty = [j for j in columns if holes[:, j].all()]
    full = [j for j in columns if j not in empty]
    if not full:
        raise CannotRead(f"{path.name} has no values beside its times.")
    if empty:
        notes.append(f"Left out, because there are no values in it: {', '.join(names[j] or f'column {j + 1}' for j in empty)}.")
    if not holes[:, full].any():
        return data
    begin = max(int(np.argmin(holes[:, j])) for j in full)
    end = min(len(data) - int(np.argmin(holes[::-1, j])) for j in full)
    if end <= begin:
        raise CannotRead(f"The columns of {path.name} have no moment in common.")
    if end - begin < len(data):
        notes.append(f"{len(data) - (end - begin):,} rows at the ends were left out, because not every column has a value there.")
    data, holes, at = data[begin:end].copy(), holes[begin:end], np.arange(end - begin)
    filled = [j for j in full if holes[:, j].any()]
    for j in filled:
        data[holes[:, j], j] = np.interp(at[holes[:, j]], at[~holes[:, j]], data[~holes[:, j], j])
    if filled:
        said = ", ".join(f"{int(holes[:, j].sum()):,} in {names[j] or f'column {j + 1}'}" for j in filled[:4])
        notes.append(f"Values are missing in the file ({said}{' and more' if len(filled) > 4 else ''}). A straight line stands there, so look at those moments before you trust a number.")
    return data


def _rounded_clock(x: np.ndarray) -> Optional[float]:
    """The step of a clock that was written with too few digits: 10.002, 10.004 as 10 and 10. Its times stay beside a
    straight line and it knows only a few different gaps. Nothing for spike times."""
    x = x[~np.isnan(x)]
    if x.size < 200:
        return None
    d = np.diff(x)
    most = float(d.max())
    if (d < 0).any() or most <= 0 or np.unique(np.round(d / most, 6)).size > 12:
        return None
    step, first = float(x[-1] - x[0]) / (x.size - 1), float(d[d > 0].min())
    if abs(first - step) * (x.size - 1) <= 1.1 * most:                # the early times still have all their digits
        step = first
    # After a jump the rounded time stands still until the true one has caught up. After a break it goes on at once.
    after, still = np.flatnonzero(d > most * (1 - 1e-6)) + 1, max(0, int(most / step) - 2)
    if (x[np.minimum(after + still, x.size - 1)] > x[after]).any():
        return None
    return step if float(np.abs(x - x[0] - step * np.arange(x.size)).max()) <= 1.1 * most else None


def _no_pause(x: np.ndarray, others: Sequence[str], path: Path) -> None:
    """A clock that stops for a while beside a signal. Read as spike times it would give a wrong answer without a word."""
    x = x[~np.isnan(x)]
    if x.size < 200 or not any(_unit(n, VOLT_UNITS) or _unit(n, AMP_UNITS) for n in others):
        return
    d = np.diff(x)
    middle = float(np.median(d))
    if middle > 0 and (np.abs(d - middle) < 0.2 * middle).mean() > 0.9:
        at = int(np.argmax(np.abs(d - middle)))
        raise CannotRead(f"The clock in {path.name} jumps from {x[at]:g} to {x[at + 1]:g}. A recording needs a time without breaks. "
                         f"Cut the file there and open each part by itself, or add --kind spikes if these are times of spikes.")


def _regular(x: np.ndarray) -> bool:
    """True for an evenly rising column: a clock rather than spike times."""
    x = x[~np.isnan(x)]
    if x.size < 20:
        return False
    d = np.diff(x)
    middle = float(np.median(d))
    return middle > 0 and bool((d > 0).all()) and float(np.abs(d - middle).max()) < 0.2 * middle


def _from_vector(x: np.ndarray, label: str, kind: str, time_unit: str, rate: Optional[float],
                 notes: List[str], path: Path) -> Recording:
    rising = x.size > 0 and bool((np.diff(x) >= 0).all()) and x[0] >= 0
    if kind == "spikes" or (kind == "auto" and rising and not rate):
        scale = _time_scale(x, label, time_unit, False, notes)
        return _spikes(np.sort(x) * scale, np.zeros(x.size, dtype=int), [], notes)
    if not rate:
        raise CannotRead(f"{path.name} holds a signal without times. Say how fast it was sampled, "
                         f"for example --rate 10000.")
    return _signals([(label, x)], [], 1000.0 / rate, notes)


def _own_reader(path: Path) -> Tuple[Optional[Reader], Optional[Reader]]:
    """The reader of your own for this file. The second one waits: nobody said yet that its Python may run."""
    for reader in own_readers(here()):
        if path.name.lower().endswith(reader.endings):
            if trusted(reader.file):
                return reader, None
            if path.suffix.lower() not in {*LAB_FORMATS, *ARRAYS, *TEXT}:
                raise CannotRead(f"{path.name} needs {reader.file.name}, a Python file in this project. Read it first. "
                                 f"If you trust it, say so once: lab open {_near(path)} --reader {_near(reader.file)}")
            return None, reader
    return None, None


def _near(path: Path) -> str:
    """A path as you would type it from where you are."""
    path = Path(path).absolute()
    return str(path.relative_to(Path.cwd())) if path.is_relative_to(Path.cwd()) else str(path)


def _from_arrays(arrays: Dict[str, np.ndarray], path: Path, kind: str, time_unit: str, rate: Optional[float],
                 variable: str) -> Recording:
    numeric = {k: np.squeeze(v).astype(float) for k, v in arrays.items()
               if np.asarray(v).dtype.kind in "iufb" and np.asarray(v).size > 1 and np.squeeze(v).ndim <= 2}
    if variable:
        if variable not in numeric:
            raise CannotRead(f"no variable '{variable}' in {path.name}. It has: {', '.join(numeric) or 'nothing numeric'}")
        numeric = {k: v for k, v in numeric.items() if k == variable or _is_time(k)}
    if not numeric:
        raise CannotRead(f"No numeric arrays found in {path.name}")
    notes: List[str] = []
    clock = next((k for k, v in numeric.items() if _is_time(k) and v.ndim == 1 and _regular(v)), None)
    signals = {k: v for k, v in numeric.items() if k != clock}
    if clock is not None:
        size = numeric[clock].size
        fits = {k: v for k, v in signals.items() if size in v.shape}
        if fits:
            step = float(np.median(np.diff(numeric[clock]))) * _time_scale(numeric[clock], clock, time_unit, True, notes)
            volts, amps = [], []
            for k, v in fits.items():
                rows = np.atleast_2d(v) if v.ndim == 1 or v.shape[1] == size else v.T
                for i, row in enumerate(rows):
                    (amps if _is_current(k) else volts).append((k if len(rows) == 1 else f"{k} {i + 1}", row))
            return _signals(volts or amps, amps if volts else [], step, notes)
    if len(signals) > 1:
        raise CannotRead(f"{path.name} holds several arrays: {', '.join(signals)}. Choose one with --var NAME.")
    name, value = next(iter(signals.items()))
    if value.ndim == 1:
        return _from_vector(value, name, kind, time_unit, rate, notes, path)
    if not rate:
        raise CannotRead(f"'{name}' in {path.name} is a table of {value.shape[0]} x {value.shape[1]} samples. "
                         f"Say how fast it was sampled, for example --rate 30000.")
    rows = value if value.shape[0] <= value.shape[1] else value.T
    return _signals([(f"{name} {i + 1}", row) for i, row in enumerate(rows)], [], 1000.0 / rate, notes)


def _read_mat(path: Path) -> Dict[str, np.ndarray]:
    try:
        from scipy.io import loadmat
    except ImportError:
        raise CannotRead(f"Reading MATLAB files needs SciPy: {pip('scipy')}") from None
    try:
        box = loadmat(path)
    except NotImplementedError:
        raise CannotRead(f"{path.name} uses MATLAB's v7.3 format. In MATLAB, save it again with: "
                         f"save('file.mat', '-v7')") from None
    return {k: v for k, v in box.items() if not k.startswith("__")}


def _spikes(times: np.ndarray, ids: np.ndarray, labels: List[str], notes: List[str]) -> Recording:
    offset = 0.0
    if times.size and times.min() < 0:
        offset = float(times.min())
        notes.append(f"The first spike is at {offset:g} ms, so time was shifted to start at zero.")
    elif times.size > 1 and times.min() > 5 * np.ptp(times):
        offset = float(times.min())
        notes.append(f"Recording starts at {offset / 1000:.1f} s, so time was shifted to start at zero.")
    times = times - offset
    gaps = np.diff(np.sort(times))
    tail = float(np.median(gaps)) if gaps.size else 1.0
    end = float(times.max() + tail) if times.size else 0.0
    notes.append("The file does not say how long the recording was, so it is taken to end just after the last spike.")
    return Recording("spikes", end, times, ids, len(labels) or 1, unit_labels=labels, meta={"kind": "file", "notes": notes})


def _signals(volts: List[Tuple[str, np.ndarray]], amps: List[Tuple[str, np.ndarray]], step: float,
             notes: List[str]) -> Recording:
    if not step > 0:
        raise CannotRead("the sampling step must be positive")

    def to_unit(rows, table, unit, kind):
        out, labels = [], []
        for label, row in rows:
            named = _unit(label, table)
            factor = table.get(named or "", 1.0)
            if named is None and kind == "voltage" and np.nanmax(np.abs(row)) < 0.5:
                factor = 1000.0
                notes.append(f"'{label or 'the signal'}' has no unit and is tiny, so it was read as volts.")
            elif named is None:
                notes.append(f"'{label or 'the signal'}' has no unit, so it was read as {unit}.")
            out.append(np.nan_to_num(row) * factor)
            labels.append(_without_unit(label, named) or kind)
        return Trace(kind, np.vstack(out), step, unit, labels)

    traces = [to_unit(volts, VOLT_UNITS, "mV", "voltage")]
    if amps:
        traces.append(to_unit(amps, AMP_UNITS, "pA", "current"))
    size = traces[0].data.shape[1]
    return Recording("signal", size * step, traces=traces, meta={"kind": "file", "notes": notes})


def _from_neo(path: Path, sweep: str = "") -> Recording:
    label = LAB_FORMATS.get(path.suffix.lower())
    try:
        import neo
    except ImportError:
        what = f"{label} files" if label else f"'{path.suffix or path.name}' files"
        raise CannotRead(f"Reading {what} needs the Neo library: {pip('neo')}") from None
    try:
        reader = neo.io.get_io(str(path))
        block = reader.read_block() if hasattr(reader, "read_block") else reader.read()[0]
    except ImportError as error:
        raise CannotRead(f"Neo needs one more library for this file: {error}") from None
    except Exception as error:  # noqa: BLE001 - every reader fails in its own way
        raise CannotRead(f"Neo could not read {path.name}: {error}") from None
    segments = list(getattr(block, "segments", None) or [block])
    count, notes = len(segments), []
    if sweep.lower() == "all" and count > 1:
        rec, notes = _side_by_side([Recording.from_neo(s) for s in segments])
    else:
        number = 1
        if sweep and sweep.lower() != "all":
            if not sweep.isdigit() or not 1 <= int(sweep) <= count:
                raise CannotRead(f"There is no sweep {sweep}. {path.name} has {count}, numbered from 1, and 'all' reads them together")
            number = int(sweep)
        rec = Recording.from_neo(segments[number - 1])
        if count > 1:
            notes = [f"The file has {count} sweeps. This is {'the first one' if number == 1 else f'number {number}'}."]
    traces: List[Trace] = []
    for t in rec.traces:
        unit = t.unit.lower().replace("µ", "u")
        if unit in VOLT_UNITS:
            traces.append(Trace("voltage", t.data * VOLT_UNITS[unit], t.dt, "mV", t.labels))
        elif unit in AMP_UNITS:
            traces.append(Trace("current", t.data * AMP_UNITS[unit], t.dt, "pA", t.labels))
        else:
            traces.append(t)
    rec.traces = traces
    rec.meta["kind"], rec.meta["notes"] = "file", notes
    return rec


def _side_by_side(sweeps: List[Recording]) -> Tuple[Recording, List[str]]:
    """Several sweeps as one recording, one row for each. Sweeps with other signals than the first are left out."""
    def shape(rec: Recording) -> List[Tuple[str, str, float]]:
        return [(t.name, t.unit, round(t.dt, 9)) for t in rec.traces]

    alike = [k for k, r in enumerate(sweeps) if r.traces and shape(r) == shape(sweeps[0])]
    if not alike:
        raise CannotRead("These sweeps hold no signals that can be read together. Read one at a time with --sweep 1")
    notes = [f"{len(alike)} sweeps are read side by side."]
    if len(alike) < len(sweeps):
        notes.append(f"{len(sweeps) - len(alike)} sweeps hold other signals and were left out.")
    traces = []
    for j, first in enumerate(sweeps[0].traces):
        length = min(sweeps[k].traces[j].data.shape[1] for k in alike)
        if any(sweeps[k].traces[j].data.shape[1] != length for k in alike) and j == 0:
            notes.append("The sweeps differ in length and were cut to the shortest.")
        traces.append(Trace(first.name, np.concatenate([sweeps[k].traces[j].data[:1, :length] for k in alike]), first.dt, first.unit, [f"sweep {k + 1}" for k in alike]))
    length_ms = min(t.data.shape[1] * t.dt for t in traces)
    return Recording("sweeps", length_ms, np.empty(0), np.empty(0, dtype=int), 0, traces), notes


# -- finding spikes in a voltage ----------------------------------------------


def find_spikes(rec: Recording, threshold: Optional[float] = None) -> Recording:
    """Detect spikes in ``voltage`` and store them, saying how it was done."""
    trace = rec.trace("voltage")
    if trace is None:
        return rec
    times: List[np.ndarray] = []
    ids: List[np.ndarray] = []
    how: Dict[str, int] = {}
    for unit, row in enumerate(trace.data):
        stamps, text = _detect(row, trace.dt, threshold)
        times.append(stamps)
        ids.append(np.full(stamps.size, unit))
        how[text] = how.get(text, 0) + 1
    order = np.argsort(np.concatenate(times), kind="stable")
    rec.spike_times = np.concatenate(times)[order]
    rec.spike_ids = np.concatenate(ids)[order].astype(int)
    rec.units = trace.data.shape[0]
    rec.unit_labels = rec.unit_labels or list(trace.labels)
    rec.meta.setdefault("notes", []).extend(how)
    return rec


def _detect(v: np.ndarray, dt: float, threshold: Optional[float]) -> Tuple[np.ndarray, str]:
    middle = float(np.median(v))
    top = float(np.max(v))
    if threshold is not None:
        return _upward(v, dt, threshold, 1.0), f"Spikes are upward crossings of {threshold:g} mV, as you asked."
    if top - middle > 30.0:  # recorded from inside the cell: spikes are tens of millivolts tall
        level = min(0.0, middle + 0.6 * (top - middle)) if top > 0 else middle + 0.6 * (top - middle)
        return _upward(v, dt, level, 1.0), f"Spikes are upward crossings of {level:.0f} mV, chosen from the signal."
    if middle < -30.0:  # still inside a cell, which only stayed quiet
        return np.empty(0), "There are no spikes where the voltage never rises 30 mV above its usual level."
    if dt > 0.5:  # a spike lasts a millisecond, so a brain wave at 250 samples a second can hold peaks, but no spikes
        return np.empty(0), f"No spikes were looked for: {1000.0 / dt:.0f} samples a second are too few to see them from outside a cell."
    # Outside the cell: small, mostly downward spikes in noise (Quian Quiroga et al. 2004).
    smooth = max(3, int(round(10.0 / dt)) | 1)
    if v.size > 3 * smooth:
        pad = np.concatenate([np.full(smooth // 2, v[0]), v, np.full(smooth // 2, v[-1])])
        total = np.cumsum(np.insert(pad, 0, 0.0))
        v = v - (total[smooth:] - total[:-smooth]) / smooth
    noise = float(np.median(np.abs(v - np.median(v))) / 0.6745)
    if noise <= 0:
        return np.empty(0), "The signal is flat, so no spikes were found."
    level = 5.0 * noise
    down, up = _upward(-v, dt, level, 1.0), _upward(v, dt, level, 1.0)
    use = down if down.size >= up.size else up
    side = "below" if use is down else "above"
    return use, f"Spikes are peaks more than 5 times the noise {side} the baseline ({level * 1000:.0f} µV)."


def _upward(v: np.ndarray, dt: float, level: float, dead: float) -> np.ndarray:
    """Upward crossings, at least ``dead`` ms apart."""
    at = np.flatnonzero((v[:-1] < level) & (v[1:] >= level))
    if not at.size:
        return np.empty(0)
    when = (at + (level - v[at]) / (v[at + 1] - v[at])) * dt
    keep, last = [], -np.inf
    for t in when:
        if t - last >= dead:
            keep.append(t)
            last = t
    return np.asarray(keep)
