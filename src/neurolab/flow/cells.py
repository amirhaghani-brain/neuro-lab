"""Blocks of neurons. Each holds a program in Neuro. Blocks that send to each other in a loop are simulated as one network."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..engine.networks import circuit as C
from ..engine.language.neuro import NeuroError, Program, compile_text
from ..engine.recording import Recording
from .values import FlowError, Signal, Spikes, Value

MOST_SENDERS = 5000


@dataclass
class Entry:
    """Something that arrives at a group: a current over time, or spikes that act through synapses."""

    group: str
    value: Value
    wire: Mapping[str, Any]


def program_of(text: str, name: str = "neuron") -> Program:
    try:
        return compile_text(text, name)
    except NeuroError as error:
        raise FlowError(str(error).partition(": ")[2] or str(error), error.line) from None


def synapse(wire: Mapping[str, Any], sender: str, listener: str, sizes: Tuple[int, int]) -> Dict[str, Any]:
    """What a wire of spikes means: the numbers of its synapses."""
    size = float(wire.get("strength", 2.0)) * (-1.0 if wire.get("holds") else 1.0)
    row: Dict[str, Any] = {"from": [sender], "to": [listener], "delay": max(0.0, float(wire.get("delay", 1.0)))}
    if wire.get("way") == "jump":
        row.update(kind="kick", weight=size)
    else:
        row.update(kind="current", weight=size, decay=max(0.1, float(wire.get("fade", 5.0))))
    chance = float(wire.get("chance", 100.0)) / 100
    if wire.get("pairs") == "one":
        if sizes[0] != sizes[1]:
            raise FlowError(f"One to one needs as many senders as listeners. Here {sizes[0]} send to {sizes[1]}.")
        row["pattern"] = "one-to-one"
    elif chance < 1:
        row["chance"] = min(1.0, max(chance, 1e-4))
    return row


def simulate(blocks: Mapping[str, Program], inside: Sequence[Tuple[str, str, str, str, Mapping[str, Any]]], outside: Mapping[str, Sequence[Entry]],
             duration: float, seed: int = 1, progress: Optional[Callable[[float], None]] = None) -> Tuple[Recording, Dict[str, Dict[str, Value]]]:
    """Run one block, or several that listen to each other.

    ``inside`` holds the wires between them: block, group, block, group, settings.
    Gives the whole recording and, for every block, what leaves it.
    """
    alone = len(blocks) == 1
    data: Dict[str, Any] = {"name": "network", "groups": {}, "inputs": {}, "background": {}, "synapses": {}, "stimuli": {}, "neurons": {}, "time": duration}
    name_of: Dict[Tuple[str, str], str] = {}
    for id, program in blocks.items():
        own = copy.deepcopy(program.data)
        before = "" if alone else f"{id}_"
        kinds = {k: before + k for k in own.get("neurons") or {}}
        data["neurons"].update({kinds[k]: v for k, v in (own.get("neurons") or {}).items()})
        for table in ("groups", "inputs"):
            for key, row in (own.get(table) or {}).items():
                name_of[id, key] = before + key
                if table == "groups" and row.get("neuron") in kinds:
                    row["neuron"] = kinds[row["neuron"]]
                data[table][before + key] = row
        for table in ("background", "synapses", "stimuli"):
            for key, row in (own.get(table) or {}).items():
                for end in ("from", "to"):
                    if end in row:
                        row[end] = [before + g for g in ([row[end]] if isinstance(row[end], str) else row[end])]
                data[table][before + key] = row
        if alone:
            data["name"] = own.get("name") or "network"
            for key in ("dt",):
                if key in own:
                    data[key] = own[key]
    size = {k: int(g.get("count", 100)) for k, g in {**data["groups"], **data["inputs"]}.items()}
    feeds: Dict[str, List[Callable[[np.ndarray], np.ndarray]]] = {}
    for n, (a, g, b, h, wire) in enumerate(inside, 1):
        x, y = name_of[a, g], name_of[b, h]
        data["synapses"][f"wire_{n}"] = synapse(wire, x, y, (size[x], size[y]))
    for id, entries in outside.items():
        for n, entry in enumerate(entries, 1):
            to = name_of[id, entry.group]
            if isinstance(entry.value, Signal):
                rows = len(entry.value.values)
                if rows not in (1, size[to]):
                    raise FlowError(f"This signal has {rows} channels and {entry.group} has {size[to]} neurons. Give one channel for each neuron, or one for all.")
                gain = float(entry.wire.get("gain", 1.0))
                feeds.setdefault(to, []).append(lambda t, s=entry.value, k=gain: k * s.at(t, fill=0.0))
            elif isinstance(entry.value, Spikes):
                many = len(entry.value.trains)
                if not many or not entry.value.count:
                    continue
                if many > MOST_SENDERS:
                    raise FlowError(f"That is {many:,} senders on one wire. Take fewer than {MOST_SENDERS:,}.")
                key = f"from_outside_{id}_{n}" if not alone else f"from_outside_{n}"
                data["inputs"][key] = {"times": [np.maximum(t, 0).tolist() for t in entry.value.trains]}
                data["synapses"][f"{key}_to_{to}"] = synapse(entry.wire, key, to, (many, size[to]))
            else:
                raise FlowError("Neurons take a signal, which acts as a current, or spikes. A table has to be turned into one of them first.")
    total = sum(size.values())
    data["record"] = {"voltage": 3 if total > 12 else 12}
    data = {k: v for k, v in data.items() if v not in ({}, None)}
    try:
        spec = C.complete(data, data["name"], None)
        rec = C.simulate_circuit(spec, duration=duration, seed=seed, progress=progress, feeds=feeds)
    except (ValueError, FloatingPointError) as error:
        raise FlowError(str(error)) from None
    trains = rec.trains()
    spans = {name: (a, b) for name, a, b in rec.groups}
    volts = rec.trace("voltage")
    out: Dict[str, Dict[str, Value]] = {}
    for id, program in blocks.items():
        got: Dict[str, Value] = {}
        for key in [*(program.data.get("groups") or {}), *(program.data.get("inputs") or {})]:
            a, b = spans[name_of[id, key]]
            got[key] = Spikes(trains[a:b], rec.duration, [f"{key} {i + 1}" if b - a > 1 else key for i in range(b - a)])
        if volts is not None:
            before = "" if alone else f"{id}_"
            rows = [i for i, label in enumerate(volts.labels) if any(label.startswith(name_of[id, g] + " ") for g in program.data["groups"])]
            single = {g for g in program.data["groups"] if size[name_of[id, g]] == 1}
            names = [volts.labels[i][len(before):] for i in rows]
            names = [n.rsplit(" ", 1)[0] if n.rsplit(" ", 1)[0] in single else n for n in names]
            got["voltage"] = Signal(volts.data[rows], volts.dt, "mV", names)
        out[id] = got
    return rec, out
