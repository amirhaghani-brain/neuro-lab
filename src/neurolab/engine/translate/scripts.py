"""What the scripts for NEURON and NEST have in common: the network as plain data, and the code that wires it.

Both simulators are steered from Python. The script describes the network once, in a form a person
can read and change, and draws connections and random spikes with NumPy.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

from .plain import Plan, _Kind, label, number, words


def refuse(plan: Plan, where: str) -> None:
    """Say what cannot go there, instead of writing something that is nearly right."""
    trouble = ""
    if any(g.noise for g in plan.groups):
        trouble = "noise in its current"
    elif plan.gaps:
        trouble = "gap junctions"
    elif any(w.row.get("learn") for w in plan.ways):
        trouble = "synapses that learn"
    elif any(w.row.get("fatigue") for w in plan.ways):
        trouble = "synapses that tire"
    elif any(w.row["saturates"] for w in plan.ways):
        trouble = "synapses that saturate"
    for kind in plan.kinds:
        is_deaf(kind, plan)
    if trouble:
        raise ValueError(f"This network has {trouble}, which I cannot write for {where} yet. Brian 2, Rust, C, C#, Julia, MATLAB, Go, JavaScript and Python can take all of it.")


def is_deaf(kind: _Kind, plan: Plan) -> bool:
    """Whether the neurons of this model lose what arrives in the pause after a spike."""
    found = {plan.groups[g].deaf for g in kind.groups}
    if len(found) > 1:
        raise ValueError(f"Some groups of {kind.cell.name} lose what arrives in the pause after a spike and others do not. Give them models with two names, then I can write both.")
    return found.pop()


def _row(values: Mapping[str, Any]) -> str:
    def text(v: Any) -> str:
        if isinstance(v, str):
            return repr(v)
        if v is None or isinstance(v, (bool, int, np.integer)):
            return str(v)
        if isinstance(v, Mapping):
            return _row(v)
        if isinstance(v, (list, tuple, np.ndarray)):
            return "[" + ", ".join(text(x) for x in v) + "]"
        return number(float(v))
    return "{" + ", ".join(f"{k!r}: {text(v)}" for k, v in values.items()) + "}"


def describe(plan: Plan, names: Sequence[Mapping[str, str]]) -> List[str]:
    """The network as Python data. ``names`` gives, for each model, what its quantities are called in the script."""
    out = ["# The groups: which model, how many neurons, their numbers, and where they start", "groups = {"]
    for g in plan.groups:
        kind, own = plan.kinds[g.kind], names[g.kind]
        start = kind.cell.init({p.name: np.array([g.params[p.name]]) for p in kind.cell.params}, 1)
        each = {own[k]: v for k, v in g.each.items() if k in own}
        row: Dict[str, Any] = {"model": g.kind, "count": g.count, "set": {own[p.name]: g.params[p.name] for p in kind.cell.params if p.name in own},
                               "start": {own[s]: float(start[s][0]) for s in kind.cell.states}}
        spread = {}
        for k, width in g.spread.items():
            if width and k in own:
                p = kind.cell.param(k)
                base = g.params[k]
                spread[own[k]] = [width, *([min(p.low, base), max(p.high, base)] if k != "I" else [-1e300, 1e300])]
        if spread:
            row["spread"] = spread
        if each:
            row["each"] = each
        if g.scatter:
            row["scatter"] = g.scatter
        if g.names:
            row["names"] = [label(n) for n in g.names]
        out.append(f"    {label(g.name)!r}: {_row(row)},")
    out.append("}")
    if plan.inputs:
        out += ["", "# Cells that only send: spikes at random (rate in Hz), or at the times of a list", "senders = {"]
        for name, row, _ in plan.inputs:
            keep = {k: row[k] for k in ("count", "rate", "start", "stop", "wave", "profile", "every", "times") if row.get(k) is not None}
            out.append(f"    {label(name)!r}: {_row(keep)},")
        out.append("}")
    if plan.ways:
        out += ["", "# The connections. Weights are in the units of the receptor, delays in ms" + (". Pairs are senders, listeners (from 0 on) and how many synapses join them" if any(w.pairs is not None for w in plan.ways) else ""), "connections = ["]
        for w in plan.ways:
            source = next((g.name for g in plan.groups if g.first == w.source), None) if w.source < plan.neurons else next(n for n, _, first in plan.inputs if first == w.source)
            target = next(g.name for g in plan.groups if g.first == w.target)
            keep = {k: w.row[k] for k in ("pattern", "chance", "each", "near", "weight", "spread", "delay", "delay_spread") if w.row.get(k)}
            if w.pairs is not None:
                i, j, many = w.pairs
                keep = {**{k: v for k, v in keep.items() if k not in ("pattern", "near")}, "pairs": [i.tolist(), j.tolist(), [int(x) if x == int(x) else float(x) for x in many.tolist()]]}
            for key, some in (("senders", w.senders_only), ("listeners", w.listeners_only)):
                if some is not None:
                    keep[key] = some
            out.append(f"    {_row({'from': label(source), 'to': label(target), 'receptor': w.receptor, **keep, 'weight': w.row['weight']})},")
        out.append("]")
    if plan.rain:
        out += ["", "# Random spikes that every neuron gets from outside", "rain = ["]
        for row, g, r in plan.rain:
            keep = {k: row[k] for k in ("rate", "weight", "start", "stop", "profile", "every") if row.get(k) is not None}
            some = (row.get("only") or {}).get(plan.groups[g].name)
            if some:
                keep["only"] = [n - 1 for n in some]
            out.append(f"    {_row({'to': label(plan.groups[g].name), 'receptor': r, **keep})},")
        out.append("]")
    pushes = [(row, spans) for _, row, spans in plan.pushes]
    if plan.shaped is not None:
        row = {k: getattr(plan.shaped, k) for k in ("shape", "start", "stop", "frequency", "width")}
        pushes = [({**row, "current": None}, [(0, plan.neurons)])]
    if pushes:
        out += ["", "# Currents from an electrode, and the neurons that get them (first, last + 1)", "pushes = ["]
        for row, spans in pushes:
            keep = {k: row[k] for k in ("current", "shape", "start", "stop") if row.get(k) is not None}
            if row["shape"] in ("pulses", "sine"):
                keep["frequency"] = row["frequency"]
            if row["shape"] == "pulses":
                keep["width"] = row["width"]
            out.append(f"    {_row({**keep, 'to': [list(s) for s in spans]})},")
        out.append("]")
    return out


WIRE = '''
def wire(row, senders, listeners, same):
    """Who meets whom: sender, listener, weight and delay of every synapse."""
    pattern, many = row.get("pattern", "all"), 1.0
    #some
    #pairs
    if pattern == "one-to-one":
        i = j = np.arange(senders)
    elif "each" in row:
        picks = [rng.choice(np.setdiff1d(np.arange(senders), [n]) if same else senders, row["each"], replace=False) for n in range(listeners)]
        i, j = np.concatenate(picks), np.repeat(np.arange(listeners), row["each"])
    else:
        away = np.abs((np.arange(senders)[:, None] + 0.5) / senders - (np.arange(listeners)[None] + 0.5) / listeners)
        shape = np.exp(-0.5 * (np.minimum(away, 1 - away) / row["near"]) ** 2) if "near" in row else np.ones(away.shape)
        met = rng.random(shape.shape) < row["chance"] * shape if "chance" in row else shape > 0.001
        if same:
            np.fill_diagonal(met, False)
        i, j = np.nonzero(met)
        many = shape[i, j] if "near" in row and "chance" not in row else 1.0
    #chosen
    weight = np.full(i.size, row["weight"]) * many
    if "spread" in row:
        weight = weight + row["spread"] * rng.standard_normal(i.size)
        weight = np.maximum(weight, 0) if row["weight"] >= 0 else np.minimum(weight, 0)
    delay = row.get("delay", 0.0) + row.get("delay_spread", 0.0) * rng.standard_normal(i.size)
    return i, j, weight, np.maximum(np.round(delay / DT), 1) * DT
'''

SOME = '''    if "senders" in row or "listeners" in row:  # only some neurons take part
        chosen = [np.array(row.get(key, np.arange(size))) for key, size in (("senders", senders), ("listeners", listeners))]
        senders, listeners = len(chosen[0]), len(chosen[1])
        loops, same = same, False
'''
CHOSEN = '''    if "senders" in row or "listeners" in row:
        i, j = chosen[0][i], chosen[1][j]
        apart = i != j if loops else i >= 0  # a neuron never sends to itself
        i, j = i[apart], j[apart]
'''
PAIRS = '''    if "pairs" in row:  # measured connections, one by one
        i, j, many = (np.array(x) for x in row["pairs"])
    elif pattern == "one-to-one":
'''

MOMENTS = '''
def moments(row, count):
    """When each of these cells fires: from its list, or at random."""
    if "times" in row:
        stop = row.get("stop", DURATION)
        return [np.array([x + row["start"] for x in one if x + row["start"] < min(stop, DURATION)]) for one in row["times"]]
    time = np.arange(0, DURATION, 0.1)
    rate = row["rate"] * ((time >= row["start"]) & (time < row.get("stop", DURATION)))
    if "wave" in row:
        rate = rate * (1 + row["wave"]["depth"] * np.sin(2 * np.pi * row["wave"]["frequency"] * time / 1000))
    if "profile" in row:
        rate = rate * np.interp(time, np.arange(len(row["profile"])) * row["every"], row["profile"])
    out = []
    for n in range(count):
        came = np.repeat(np.arange(time.size), rng.poisson(rate * 0.1 / 1000))
        out.append(np.sort(time[came] + 0.1 * rng.random(came.size)))
    return out
'''

COURSE = '''
def course(row):
    """How a current changes over time: moments, and its strength between 0 and 1 from each moment on."""
    start, stop = row["start"], min(row.get("stop", DURATION), DURATION)
    if row["shape"] == "pulses":
        begin = np.arange(start, stop, 1000 / row["frequency"])
        edges = np.sort(np.concatenate([begin, np.minimum(begin + row["width"], stop)]))
        return edges, np.tile([1.0, 0.0], begin.size)
    if row["shape"] in ("ramp", "sine"):
        time = np.arange(start, stop, DT)
        middle = time + DT / 2 - start
        level = middle / (stop - start) if row["shape"] == "ramp" else 0.5 - 0.5 * np.cos(2 * np.pi * row["frequency"] * middle / 1000)
        return np.append(time, stop), np.append(level, 0.0)
    return np.array([start, stop]), np.array([1.0, 0.0])
'''

VALUES = '''
def values(group):
    """The numbers of every neuron in a group, one list for each name."""
    out = {name: np.full(group["count"], x) for name, x in {**group["set"], **group["start"]}.items()}
    for name, (width, low, high) in group.get("spread", {}).items():
        out[name] = np.clip(out[name] + width * rng.standard_normal(group["count"]), low, high)
    out.update({name: np.array(x) for name, x in group.get("each", {}).items()})
    return out
'''


def title(plan: Plan, simulator: str, more: Sequence[str]) -> List[str]:
    kinds = "; ".join(dict.fromkeys(words(k.cell.reference) for k in plan.kinds if k.cell.reference))
    return ["#!/usr/bin/env python3", f"# {words(plan.name)}, for {simulator}", *([f"# {words(plan.about)}"] if words(plan.about) else []),
            *([f"# {words(plan.reference or kinds)}"] if plan.reference or kinds else []), "#", "# Written by NeuroLab. Times are in ms and voltages in mV.", *[f"# {m}" for m in more], ""]


def tools(plan: Plan) -> List[str]:
    """The functions this network needs."""
    parts = [VALUES]
    if plan.ways:
        text = WIRE
        if any(w.pairs is not None for w in plan.ways):
            text = text.replace('    #pairs\n    if pattern == "one-to-one":\n', PAIRS)
        if any(w.senders_only is not None or w.listeners_only is not None for w in plan.ways):
            text = text.replace("    #some\n", SOME).replace("    #chosen\n", CHOSEN)
        parts.append(re.sub(r"    #\w+\n", "", text))
    if plan.inputs or plan.rain:
        parts.append(MOMENTS)
    if plan.pushes or plan.shaped is not None:
        parts.append(COURSE)
    return "\n".join(parts).split("\n")


def closing(plan: Plan, simulator: str, answer: Mapping[str, Any]) -> List[str]:
    """Counts, a table, a comparison, and a way back into NeuroLab. Expects ``fired`` as {group: [times of each neuron]}."""
    out = ["", "for name, trains in fired.items():", '    count = sum(len(x) for x in trains)', '    print(f"{name}: {count} spikes, {count / len(trains) / DURATION * 1000:.2f} per second and neuron")']
    if answer.get("spikes") is not None:
        out.append(f"print('In NeuroLab: {int(answer['total'])} spikes')")
    elif answer.get("rates") is not None:
        out += ["print('In NeuroLab, per second and neuron: " + ", ".join(f"{label(g.name)} {a:.1f} to {z:.1f}" for g, (a, z) in zip(plan.groups, answer["rates"])) + "')"]
    out += ["", "try:", "    import neurolab", "except ImportError:", "    pass  # the simulation works without NeuroLab; saving it there needs NeuroLab", "else:",
            "    trains = [np.sort(x) for group in fired.values() for x in group]", "    who = np.concatenate([np.full(len(x), n) for n, x in enumerate(trains)])",
            f"    saved = neurolab.save(np.concatenate(trains), who.astype(int), title={repr(words(plan.name, 60) + ' in ' + simulator)})",
            "    print('Saved in', saved.folder)"]
    return out
