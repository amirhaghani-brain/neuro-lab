"""Turn a recording into one self-contained web page.

The page needs no internet and sends nothing anywhere: a content security
policy inside it blocks every outside request.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..engine.analysis.measure import spectrum
from ..engine.recording import Recording, Trace, plain

HERE = Path(__file__).resolve().parent
MAX_POINTS = 24_000
MAX_ROWS = 400


def embed(value: Any) -> str:
    """JSON that is safe inside a ``<script>`` element, whatever the text says."""
    text = json.dumps(plain(value), ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _pack(x: np.ndarray) -> Dict[str, Any]:
    """16-bit samples plus the scale to restore them: far smaller than numbers in text."""
    low, high = float(np.nanmin(x)), float(np.nanmax(x))
    span = (high - low) or 1.0
    ints = np.round((np.nan_to_num(x, nan=low) - low) / span * 65535).astype("<u2")
    return {"low": low, "span": span, "b64": base64.b64encode(ints.tobytes()).decode("ascii")}


def _thin(row: np.ndarray, dt: float) -> tuple[np.ndarray, float]:
    """Shrink a long trace but keep every peak: alternate the extremes of each block."""
    if row.size <= MAX_POINTS:
        return row, dt
    block = int(np.ceil(row.size / (MAX_POINTS / 2)))
    usable = row[: row.size // block * block].reshape(-1, block)
    low, high = usable.argmin(axis=1), usable.argmax(axis=1)
    first = np.minimum(low, high)
    last = np.maximum(low, high)
    at = np.arange(len(usable))
    out = np.empty(2 * len(usable))
    out[0::2], out[1::2] = usable[at, first], usable[at, last]
    return out, dt * block / 2


def _lines(trace: Trace, limit: int = 12) -> Dict[str, Any]:
    rows = []
    pick = range(trace.data.shape[0])
    if len(pick) > limit:
        pick = np.unique(np.linspace(0, trace.data.shape[0] - 1, limit).astype(int))
    step = trace.dt
    for i in pick:
        thin, step = _thin(trace.data[i], trace.dt)
        rows.append({"label": trace.labels[i] if trace.labels else "", "y": _pack(thin)})
    return {"name": trace.name, "unit": trace.unit, "dt": step, "start": trace.start, "rows": rows,
            "hidden": trace.data.shape[0] - len(rows)}


def report_data(rec: Recording, info: Dict[str, Any]) -> Dict[str, Any]:
    kind = rec.meta.get("kind", "")
    traces: List[Dict[str, Any]] = []
    out: Dict[str, Any] = {"info": info, "duration": rec.duration, "units": rec.units, "traces": traces}
    for t in rec.traces if kind != "analysis" else ():  # an analysis shows what matters in its panels
        if t.name == "current" and np.ptp(t.data, axis=1).max() == 0:
            continue  # a constant current is one number; a flat line says nothing more
        if t.name == "injected" or (kind == "brain" and t.name == "activity"):
            continue
        shown = Trace(t.name, t.data[:1], t.dt, t.unit, [""], t.start) if (
            t.name == "current" and t.data.shape[0] > 1 and np.ptp(t.data, axis=0).max() == 0) else t
        traces.append(_lines(shown))
    if rec.spike_times.size:
        ids, rows = rec.spike_ids, rec.units
        times = rec.spike_times
        labels = [rec.label(i) for i in range(rec.units)] if rec.units <= 40 else []
        if rows > MAX_ROWS:
            # Show a fair sample: the same share of every group.
            chosen = np.unique(np.linspace(0, rows - 1, MAX_ROWS).astype(int))
            keep = np.isin(ids, chosen)
            times, ids, rows = times[keep], np.searchsorted(chosen, ids[keep]), chosen.size
            groups = [[n, int(np.searchsorted(chosen, lo)), int(np.searchsorted(chosen, hi))] for n, lo, hi in rec.groups]
        else:
            groups = [list(g) for g in rec.groups]
        if times.size > 80_000:
            stop = float(times[80_000])
            keep = times < stop
            times, ids = times[keep], ids[keep]
            out["raster_until"] = stop
        out["raster"] = {
            "t": base64.b64encode(np.round(times * 100).astype("<u4").tobytes()).decode("ascii"),
            "i": base64.b64encode(ids.astype("<u2").tobytes()).decode("ascii"),
            "rows": rows, "of": rec.units, "labels": labels, "groups": groups,
        }
        gaps = [np.diff(t) for t in rec.trains()] if rec.units <= 5000 else []
        merged = np.concatenate(gaps) if gaps else np.empty(0)
        if merged.size >= 10 and "sweep" not in info.get("numbers", {}):
            top = float(np.percentile(merged, 99.5)) * 1.05
            counts, edges = np.histogram(merged, bins=40, range=(0, max(top, 1.0)))
            out["intervals"] = {"counts": counts.tolist(), "edges": [0.0, float(edges[-1])], "n": int(merged.size)}
    out["panels"] = list(rec.meta.get("panels") or [])
    if kind == "circuit":
        out["panels"] = [*(rec.meta.get("extra_panels") or []), *circuit_panels(rec)]
    elif kind == "connectome":
        out["panels"] = list(rec.meta.get("extra_panels") or [])
    if kind == "network" or (rec.units > 24 and kind != "circuit"):
        width = max(1.0, rec.duration / 600)
        counts, edges = np.histogram(rec.spike_times, bins=max(1, int(rec.duration / width)), range=(0, rec.duration))
        out["rate"] = {"dt": float(edges[1] - edges[0]),
                       "y": _pack(counts / max(rec.units, 1) / (edges[1] - edges[0]) * 1000.0)}
    if kind == "brain":
        out["brain"] = _brain_panel(rec)
    return out


def _parts(row: Dict[str, Any], count: int) -> List[Tuple[str, int]]:
    """What one line of connections does, and how many of them do it. A measured diagram can hold both kinds."""
    if row["kind"] == "gap":
        return [("gap junction", count)]
    # Synapses count as inhibiting when they pull below the usual threshold, or push a negative current.
    if row["kind"] == "conductance":
        return [("inhibits" if row["reversal"] < -60 else "excites", count)]
    times = (row.get("pairs") or [[], [], []])[2:]
    down = sum(t * row["weight"] < 0 for t in times[0]) if times and times[0] else count if row["weight"] < 0 else 0
    return [part for part in (("excites", count - down), ("inhibits", down)) if part[1]]


def circuit_panels(rec: Recording) -> List[Dict[str, Any]]:
    """What the report adds for a network from a file: rates by group, learning, and who talks to whom."""
    from ..engine.analysis import panels

    spec = rec.meta["circuit"]
    names = [name for name, _, _ in rec.groups]
    out = [panels.xy("Firing rate of each group", panels.group_rates(rec), "Time (ms)", "Spikes per second",
                     note="Average over the neurons of a group.")]
    for row in rec.meta.get("learned") or []:
        edges = np.linspace(0, row["max"], len(row["before"]) + 1)
        middles = [f"{(a + b) / 2:.3g}" for a, b in zip(edges, edges[1:])]
        out.append(panels.bars(f"What the synapses learned: {row['name']}", middles, [row["before"], row["after"]], "synapses", x="weight",
                               names=["before", "after"], note="How many synapses have each weight, at the start and at the end."))
    edges, rows = [], []
    for q in rec.meta.get("synapses") or []:
        row = spec["synapses"][q["name"].split(" ")[0]]
        listeners = spec["groups"][q["to"]]["count"]
        for does, count in _parts(row, int(q["count"])):
            edges.append({"from": names.index(q["from"]), "to": names.index(q["to"]), "inhibits": does == "inhibits", "touches": does == "gap junction",
                          "size": count / max(1, listeners)})
            rows.append([q["from"], q["to"], does, count, round(count / max(1, listeners), 1),
                         -abs(row["weight"]) if does == "inhibits" and row["kind"] != "conductance" else row["weight"],
                         row["decay"] if row["kind"] not in ("kick", "gap") else None, row["delay"] if row["kind"] != "gap" else None])
    if edges:
        out.append({"type": "graph", "title": "Who talks to whom", "nodes": [
            {"name": n, "sub": f"{hi - lo:,}", "input": n in spec["inputs"]} for n, lo, hi in rec.groups], "edges": edges,
            "note": "Arrows excite, round ends inhibit" + (", plain lines are gap junctions" if any(e["touches"] for e in edges) else "") + ". Thicker lines bring each neuron more synapses.",
            "columns": ["From", "To", "", "Synapses", "For each neuron", "Weight", "Decay (ms)", "Delay (ms)"], "rows": rows})
    return out


def _brain_panel(rec: Recording) -> Dict[str, Any]:
    from ..engine.brains.brain import regions

    trace = rec.trace("activity")
    places = regions()
    order = sorted(range(len(places)), key=lambda i: (places[i].side != "L", places[i].center[1]))
    data = trace.data[order]
    start = int(min(1000.0, rec.duration / 4) / trace.dt)
    freqs, _ = spectrum(data[0][start:], trace.dt)
    power = np.array([spectrum(row[start:], trace.dt)[1] for row in data])
    keep = (freqs >= 0.5) & (freqs <= 45)
    lobes = ["Frontal", "Parietal", "Temporal", "Occipital"]
    spectra = [{"label": lobe, "y": np.mean([power[k][keep] for k, i in enumerate(order) if places[i].lobe == lobe],
                                            axis=0).tolist()} for lobe in lobes]
    step = max(1, int(np.ceil(data.shape[1] / 1500)))
    return {"labels": [places[i].title for i in order], "dt": trace.dt * step, "left": sum(p.side == "L" for p in places),
            "rows": len(order), "cols": int(data[:, ::step].shape[1]), "map": _pack(data[:, ::step].ravel()),
            "freqs": freqs[keep].tolist(), "spectra": spectra}


def render_report(rec: Recording, info: Dict[str, Any], *, inside: bool = False, theme: str = "") -> str:
    """The whole page. INSIDE is for the Studio, which has a frame of its own around it."""
    from .look import dressed

    page = dressed((HERE / "report.html").read_text(encoding="utf-8"))
    mark = (' class="inside"' if inside else "") + (f' data-theme="{theme}"' if theme in ("light", "dark") else "")
    page = page.replace('<html lang="en">', f'<html lang="en"{mark}>', 1)
    for mark, file in (("__PLOT__", "plot.js"), ("__PANELS__", "panels.js")):
        page = page.replace(mark, (HERE / file).read_text(encoding="utf-8"))
    return page.replace("__TITLE__", _escape(str(info.get("title", rec.name)))).replace(
        "__DATA__", embed(report_data(rec, info)))


def write_report(path: Path, rec: Recording, info: Dict[str, Any]) -> Path:
    Path(path).write_text(render_report(rec, info), encoding="utf-8")
    return Path(path)


def _escape(text: Optional[str]) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
