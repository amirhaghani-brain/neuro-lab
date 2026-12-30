"""A whole neuron: voltage along every branch, not only at one point.

The shape (see :mod:`morph`) is cut into short pieces. Each piece is a patch of
membrane with its own channels, joined to its neighbours by the resistance of
the fluid inside the branch. In every piece the current adds up to nothing:

    C dV/dt  =  sum of g (V_neighbour - V)  -  channels  -  leak  +  what you inject

That is the cable equation, cut into pieces. All pieces are solved together with
the implicit Euler method, as the NEURON simulator does by default (see
:mod:`treesolve`), so a very small node of Ranvier next to a long myelin sheath stays stable and correct.

Channels: sodium and potassium of cortical cells (Destexhe & Pare 1999) with the slow
M current of Pospischil et al. (2008), or the squid axon of Hodgkin and Huxley (1952).
Shapes that are grown and channel densities that are chosen here make a likely
neuron, not a copy of a real one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from .morph import APICAL, AXON, BASAL, INTERNODE, NODE, PARTS, SOMA, START, Pieces, Shape, cut, shape_of
from ..recording import Recording, Trace
from .treesolve import Tree

REFERENCE = "channels: Destexhe & Pare 1999, J. Neurophysiology 81:1531-1547, and Pospischil et al. 2008, Biological Cybernetics 99:427-441; method: Hines & Carnevale 1997, Neural Computation 9:1179-1209"
SQUID = "Hodgkin & Huxley 1952, J. Physiology 117:500-544"
SALT = 0.3               # how well the fluid around neurons conducts, in S/m
LOW, HIGH, FINE = -200.0, 150.0, 0.05   # the voltages for which channel speeds are worked out beforehand

# Channel densities in S/cm2 for each part of the cell; `cap` in uF/cm2. Myelin is many layers of membrane
# in series, which divides its capacity and its leak by their number.
Part = Dict[str, float]
# `shift` moves all gates along the voltage, `shut` only the gate that closes the sodium channel. In cell body and
# dendrites that gate sits a little lower. This was chosen, so that spikes start in the axon; Destexhe et al. (2001) use -10 mV.
# The start of the axon opens earlier than the rest, by up to 14 mV in Hu et al. 2009, Nature Neuroscience 12:996-1002.
CORTEX: Dict[int, Part] = {
    SOMA: {"sodium": 0.14, "potassium": 0.035, "slow": 6e-4, "leak": 3.5e-5, "cap": 1.0, "shift": 0.0, "shut": -4.5},
    BASAL: {"sodium": 0.0125, "potassium": 0.015, "slow": 3.5e-4, "leak": 3.5e-5, "cap": 1.0, "shift": 0.0, "shut": -4.5},
    APICAL: {"sodium": 0.0125, "potassium": 0.015, "slow": 3.5e-4, "leak": 3.5e-5, "cap": 1.0, "shift": 0.0, "shut": -4.5},
    START: {"sodium": 0.9, "potassium": 0.40, "slow": 1.7e-3, "leak": 3.5e-5, "cap": 1.0, "shift": -9.0, "shut": 0.0},
    INTERNODE: {"sodium": 0.0, "potassium": 0.0, "slow": 0.0, "leak": 3e-6, "cap": 0.02, "shift": 0.0, "shut": 0.0},
    NODE: {"sodium": 1.6, "potassium": 0.12, "slow": 0.0, "leak": 2e-3, "cap": 1.0, "shift": -9.0, "shut": 0.0},
    AXON: {"sodium": 0.08, "potassium": 0.03, "slow": 0.0, "leak": 3e-5, "cap": 1.0, "shift": -9.0, "shut": 0.0},
}


def _with(base: Mapping[int, Part], **changes: Mapping[str, float]) -> Dict[int, Part]:
    names = {"soma": (SOMA,), "dendrites": (BASAL, APICAL), "axon": (START, NODE, AXON)}
    out = {k: dict(v) for k, v in base.items()}
    for name, parts in changes.items():
        for k in names[name]:
            out[k].update(parts)
    return out


# What fits each grown shape. A traced neuron uses the pyramidal set unless you choose another.
SETS: Dict[str, Dict[int, Part]] = {
    "pyramidal": CORTEX,
    "fast": _with(CORTEX, soma={"slow": 0.0, "potassium": 0.08}, axon={"slow": 0.0}, dendrites={"slow": 0.0, "leak": 8e-5}),
    "purkinje": _with(CORTEX, dendrites={"sodium": 0.0002, "potassium": 0.005, "slow": 5e-5}, soma={"sodium": 0.2, "potassium": 0.12, "slow": 1e-3},
                      axon={"slow": 3e-3}),
    "motor": _with(CORTEX, soma={"potassium": 0.08, "slow": 8e-3}, axon={"slow": 0.02}),
    "passive": {k: {**v, "sodium": 0.0, "potassium": 0.0, "slow": 0.0} for k, v in CORTEX.items()},
}
FITS = {"pyramidal": "pyramidal", "small pyramidal": "pyramidal", "basket": "fast", "purkinje": "purkinje", "motor": "motor",
        "stellate": "pyramidal", "granule": "pyramidal"}
CHANNELS = {"na": "sodium", "sodium": "sodium", "k": "potassium", "potassium": "potassium", "m": "slow", "slow": "slow", "leak": "leak"}


def _ratio(x: np.ndarray, width: float) -> np.ndarray:
    """x / (1 - exp(-x / width)), also where x is zero."""
    y = x / width
    small = np.abs(y) < 1e-6
    return np.where(small, width * (1 + y / 2), x / (1 - np.exp(-np.where(small, 1.0, y))))


def cortex_rates(v: np.ndarray, vt: float = -58.0) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    """How fast each gate opens and closes, per ms, at 36 degrees."""
    u = v - vt
    am, bm = 0.32 * _ratio(u - 13, 4), 0.28 * _ratio(-(u - 40), 5)
    ah, bh = 0.128 * np.exp(-(u - 17) / 18), 4 / (1 + np.exp(-(u - 40) / 5))
    an, bn = 0.032 * _ratio(u - 15, 5), 0.5 * np.exp(-(u - 10) / 40)
    slow = 608.0 / (3.3 * np.exp((v + 35) / 20) + np.exp(-(v + 35) / 20))
    p = 1 / (1 + np.exp(-(v + 35) / 10))
    return {"m": (am, bm), "h": (ah, bh), "n": (an, bn), "p": (p / slow, (1 - p) / slow)}


def squid_rates(v: np.ndarray, celsius: float = 6.3) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    k = 3.0 ** ((celsius - 6.3) / 10)
    am, bm = 0.1 * _ratio(v + 40, 10), 4 * np.exp(-(v + 65) / 18)
    ah, bh = 0.07 * np.exp(-(v + 65) / 20), 1 / (1 + np.exp(-(v + 35) / 10))
    an, bn = 0.01 * _ratio(v + 55, 10), 0.125 * np.exp(-(v + 65) / 80)
    none = np.zeros_like(v)
    return {"m": (k * am, k * bm), "h": (k * ah, k * bh), "n": (k * an, k * bn), "p": (none, none + 1.0)}


@dataclass
class _Input:
    kind: str                # "current", "synapse" or "field"
    piece: int
    start: float
    stop: float
    size: float              # nA, nS or uA
    label: str = ""
    times: List[float] = field(default_factory=list)
    rise: float = 0.3
    fall: float = 3.0
    pull: float = 0.0        # reversal potential, mV
    at: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    wave: Optional[Callable[[float], float]] = None

    def told(self) -> Dict[str, Any]:
        out = {"kind": self.kind, "piece": self.piece, "start": self.start, "stop": self.stop, "size": self.size, "label": self.label}
        if self.kind == "synapse":
            out.update(times=[round(t, 3) for t in self.times], rise=self.rise, fall=self.fall, pull=self.pull)
        if self.kind == "field":
            out["at"] = [float(x) for x in self.at]
        if self.wave is not None:
            out["shape"] = "your function"
        return out


class Cell:
    """A neuron with its shape. Put things into it, run it, and read any part of it.

        cell = Cell("pyramidal")
        cell.inject(0.8, at="soma", start=10, stop=60)     # nA
        cell.synapse(at="tuft", times=[80, 85, 90], weight=3)   # nS
        result = cell.run(120)

    ``what`` is a name that can be grown (pyramidal, small pyramidal, basket,
    purkinje, motor, stellate, granule), the path of an SWC file, or a shape.
    """

    def __init__(self, what: Union[str, Path, Shape] = "pyramidal", seed: int = 1, channels: str = "", name: str = "",
                 longest: float = 25.0, inside: float = 120.0):
        self.shape = shape_of(what, seed)
        self.pieces: Pieces = cut(self.shape, longest)
        self.name = name or self.shape.name
        self.seed, self.inside, self.longest = seed, float(inside), float(longest)
        if not 1 <= self.inside <= 10_000:
            raise ValueError("inside (the resistance of the fluid) must be between 1 and 10,000 ohm cm")
        self.channels = channels or FITS.get(self.shape.name, "pyramidal")
        if self.channels not in SETS and self.channels != "squid":
            raise KeyError(f"No set of channels called '{channels}'. There are: {', '.join([*SETS, 'squid'])}")
        n, part = len(self.pieces), self.pieces.part
        if self.channels == "squid":
            table = {k: {"sodium": 0.12, "potassium": 0.036, "slow": 0.0, "leak": 3e-4, "cap": 1.0, "shift": 0.0, "shut": 0.0} for k in PARTS}
            self.pull = {"sodium": 50.0, "potassium": -77.0, "leak": -54.387}
            self.start_at = -65.0
        else:
            table = SETS[self.channels]
            self.pull = {"sodium": 50.0, "potassium": -90.0, "leak": -72.0}
            self.start_at = -72.0
        self.celsius = 6.3
        self.density = {k: np.array([table[int(p)][k] for p in part]) for k in ("sodium", "potassium", "slow", "leak", "cap", "shift", "shut")}
        self.area = 2 * np.pi * self.pieces.radius * self.pieces.length      # um2
        self.area[0] = 4 * np.pi * self.pieces.radius[0] ** 2
        self.inputs: List[_Input] = []
        self.watched: List[Tuple[str, int]] = [("soma", 0)]
        self.ears: List[Tuple[str, Tuple[float, float, float]]] = []
        self.blocked: List[Tuple[str, str, float]] = []
        assert n == len(self.area)

    def __len__(self) -> int:
        return len(self.pieces)

    def __repr__(self) -> str:
        return f"<Cell {self.name}: {len(self)} pieces, {self.shape.lengths.sum() / 1000:.1f} mm of branches>"

    # -- finding a place -----------------------------------------------------------------------------

    def where(self, at: Any) -> int:
        """The piece at a place: a name, a number, a point (x, y, z), or a name with a distance such as ``("apical", 300)``."""
        q = self.pieces
        if isinstance(at, (int, np.integer)) and not isinstance(at, bool):
            if not 0 <= int(at) < len(q):
                raise IndexError(f"This neuron has pieces 0 to {len(q) - 1}, not {at}")
            return int(at)
        if isinstance(at, (tuple, list, np.ndarray)) and len(at) == 3:
            return int(np.argmin(((q.middle - np.asarray(at, dtype=float)) ** 2).sum(axis=1)))
        if isinstance(at, (tuple, list)) and len(at) == 2:
            pick = self.those(str(at[0]))
            return int(pick[np.argmin(np.abs(q.path[pick] - float(at[1])))])
        text = str(at).strip().lower()
        words = text.rsplit(None, 1)  # "apical 300" says the same as ("apical", 300)
        if len(words) == 2 and words[1].replace(".", "", 1).isdigit():
            return self.where((words[0], float(words[1])))
        if text in ("soma", "cell body", "body"):
            return 0
        if text in ("start of the axon", "axon start", "hillock", "start"):
            pick = self.those("start")
            return int(pick[len(pick) // 2])
        if text in ("axon end", "end of the axon", "terminal"):
            pick = self.those("axon", "myelin", "node", "start")
            return int(pick[np.argmax(q.path[pick])])
        if text in ("tuft", "apical tip", "top"):
            pick = self.those("apical") if (q.part == APICAL).any() else self.those("dendrite")
            return int(pick[np.argmax(q.path[pick])])
        if text in ("trunk", "apical"):
            pick = self.those("apical")
            return int(pick[np.argmax(q.radius[pick] - np.abs(q.path[pick] - 0.4 * q.path[pick].max()) / 100)])
        if text in ("dendrite", "dendrites", "basal"):
            pick = self.those("dendrite" if (q.part == BASAL).any() else "apical")
            far = q.path[pick]
            return int(pick[np.argmin(np.abs(far - 0.75 * far.max()))])
        if text in ("node", "axon"):
            pick = self.those(text) if text == "axon" and not (q.part == NODE).any() else self.those("node")
            return int(pick[len(pick) // 2])
        raise KeyError(f"I do not know the place '{at}'. Use soma, start of the axon, axon, axon end, trunk, tuft or dendrite, "
                       '"apical 300" with a distance in micrometres, a point (x, y, z), or the number of a piece.')

    def those(self, *names: str) -> np.ndarray:
        """All pieces of a part: soma, dendrite, apical, dendrites, start, axon, myelin, node, all."""
        groups = {"soma": (SOMA,), "dendrite": (BASAL,), "basal": (BASAL,), "apical": (APICAL,), "dendrites": (BASAL, APICAL),
                  "start": (START,), "axon": (AXON,), "myelin": (INTERNODE,), "node": (NODE,), "nodes": (NODE,),
                  "whole axon": (START, AXON, INTERNODE, NODE), "all": tuple(PARTS)}
        wanted: List[int] = []
        for name in names:
            if name.lower() not in groups:
                raise KeyError(f"No part called '{name}'. There are: {', '.join(groups)}")
            wanted.extend(groups[name.lower()])
        pick = np.nonzero(np.isin(self.pieces.part, wanted))[0]
        if not len(pick):
            raise KeyError(f"This neuron has no {' or '.join(names)}")
        return pick

    def place(self, piece: int) -> str:
        """A place in words."""
        q = self.pieces
        return PARTS[int(q.part[piece])] + (f", {q.path[piece]:.0f} um from the cell body" if piece else "")

    # -- putting things in ---------------------------------------------------------------------------

    def inject(self, current: Union[float, Callable[[float], float]], at: Any = "soma", start: float = 0.0, stop: float = np.inf) -> "Cell":
        """Current through a pipette, in nA. ``current`` may also be a function of the time in ms."""
        wave = current if callable(current) else None
        self.inputs.append(_Input("current", self.where(at), float(start), float(stop), 1.0 if wave else float(current), _named(at), wave=wave))
        return self

    def synapse(self, at: Any = "dendrite", times: Union[float, Sequence[float]] = (10.0,), weight: float = 1.0, kind: str = "excite",
                rise: Optional[float] = None, fall: Optional[float] = None) -> "Cell":
        """A synapse that opens at the given times (ms). ``weight`` is its largest conductance, in nS."""
        kinds = {"excite": (0.3, 3.0, 0.0), "slow": (4.0, 80.0, 0.0), "inhibit": (0.5, 8.0, -75.0)}
        if kind not in kinds:
            raise KeyError(f"A synapse can be {', '.join(kinds)}, not '{kind}'")
        up, down, pull = kinds[kind]
        up, down = rise or up, fall or down
        if not 0 < up < down:
            raise ValueError("a synapse must rise faster than it falls")
        moments = sorted(float(t) for t in np.atleast_1d(np.asarray(times, dtype=float)))
        self.inputs.append(_Input("synapse", self.where(at), 0.0, np.inf, float(weight), _named(at), moments, up, down, pull))
        return self

    def stimulate(self, current: float, at: Sequence[float], start: float = 1.0, width: float = 0.2) -> "Cell":
        """Current from a small electrode outside the cell, in uA. ``at`` is its place (x, y, z) in um."""
        spot = tuple(float(x) for x in at)
        if len(spot) != 3:
            raise ValueError("an electrode needs a place (x, y, z) in micrometres")
        self.inputs.append(_Input("field", -1, float(start), float(start) + float(width), float(current), "electrode", at=spot))
        return self

    def watch(self, *places: Any) -> "Cell":
        """Places whose voltage you want as a curve. The cell body is always one of them."""
        for at in places:
            k = self.where(at)
            if k not in [w[1] for w in self.watched]:
                self.watched.append((_named(at) if isinstance(at, str) else self.place(k), k))
        return self

    def listen(self, at: Sequence[float], name: str = "") -> "Cell":
        """An electrode beside the cell that hears it, as in a real recording."""
        spot = tuple(float(x) for x in at)
        self.ears.append((name or f"electrode {len(self.ears) + 1}", spot))
        return self

    def block(self, channel: str, part: str = "all", by: float = 1.0) -> "Cell":
        """Take channels away, as a drug does: ``cell.block("sodium", part="dendrites")``."""
        key = CHANNELS.get(channel.strip().lower())
        if key is None:
            raise KeyError(f"No channel called '{channel}'. There are: sodium, potassium, slow, leak")
        if not 0 <= by <= 1:
            raise ValueError("by must be between 0 (nothing) and 1 (all of it)")
        self.density[key][self.those(part)] *= 1 - by
        self.blocked.append((key, part, float(by)))
        return self

    def set(self, channel: str, density: float, part: str = "all") -> "Cell":
        """Choose how much of a channel there is, in S/cm2."""
        key = CHANNELS.get(channel.strip().lower())
        if key is None or not (np.isfinite(density) and density >= 0):
            raise ValueError("give sodium, potassium, slow or leak, and a density of zero or more")
        self.density[key][self.those(part)] = float(density)
        return self

    # -- the physics ---------------------------------------------------------------------------------

    def links(self) -> Tree:
        """How well each pair of pieces is joined, in nS. Pieces that meet at one point share that point."""
        q, n = self.pieces, len(self.pieces)
        half = 1e9 / (self.inside * 1e4 * (q.length / 2) / (np.pi * q.radius ** 2))   # nS from the middle to an end
        kids: Dict[int, List[int]] = {}
        for i in range(1, n):
            kids.setdefault(int(q.parent[i]), []).append(i)
        a, b, g = [], [], []
        for p, own in kids.items():
            if p == 0:                               # the cell body has one voltage, so nothing is lost inside it
                for c in own:
                    a.append(p)
                    b.append(c)
                    g.append(half[c])
                continue
            group = [p, *own]
            total = half[group].sum()
            for k, c in enumerate(group):
                for e in group[k + 1:]:
                    a.append(c)
                    b.append(e)
                    g.append(half[c] * half[e] / total)
        return Tree(q.parent, np.array(a, dtype=int), np.array(b, dtype=int), np.array(g, dtype=float))

    def run(self, duration: float = 100.0, dt: float = 0.025, frames: Optional[float] = None, seed: Optional[int] = None,
            rest: float = 60.0, progress: Optional[Callable[[float], None]] = None) -> Recording:
        """Simulate for ``duration`` ms and give back voltages of the watched places and of every piece.

        ``frames`` is the time between two kept pictures of the whole cell, in ms.
        """
        if not (np.isfinite(duration) and 0 < duration <= 20_000):
            raise ValueError("duration must be between 0 and 20,000 ms")
        if not 0.0005 <= dt <= 0.1:
            raise ValueError("dt must be between 0.0005 and 0.1 ms")
        n, area, d = len(self), self.area, self.density
        steps = int(round(duration / dt))
        keep = max(1, int(round((frames or max(0.1, duration / 1500)) / dt)))
        cap = d["cap"] * area * 0.01                     # pF
        g_na, g_k, g_m, g_l = (d[k] * area * 10 for k in ("sodium", "potassium", "slow", "leak"))   # nS
        join = self.links()
        # The channels change the system at every step. A guess for each piece is built into the matrix once;
        # what is left over is small, and a few short corrections remove it. Very small, very leaky pieces
        # (nodes, the start of the axon) are too stiff for that, so for them the change is solved exactly.
        guess = g_l + 0.12 * g_na * 0.3 + g_k * 0.1 + g_m * 0.2
        base = join.solver(cap / dt + guess)
        stiff = np.nonzero((g_na * 0.35 + g_k * 0.5) * base.diagonal() > 0.6)[0]
        across = base.columns(stiff)
        corner = across[stiff]
        one = np.eye(len(stiff))

        grid = np.arange(LOW, HIGH + FINE, FINE)
        rates = squid_rates(grid, self.celsius) if self.channels == "squid" else cortex_rates(grid)
        steady = np.array([a / (a + b) for a, b in (rates[k] for k in "mhnp")])
        fade = np.array([np.exp(-dt * (a + b)) for a, b in (rates[k] for k in "mhnp")])
        table = np.concatenate([steady * (1 - fade), fade]).T       # gate <- first + second * gate
        close = table[:, 1::4]
        shift, shut = -d["shift"] - LOW, -d["shut"] / FINE
        most = len(grid) - 2
        v = np.full(n, self.start_at)
        spot = ((v + shift) / FINE).astype(int)
        gate = steady[:, spot]
        gate[1] = steady[1, spot + shut.astype(int)]
        e_na, e_k, e_l = self.pull["sodium"], self.pull["potassium"], self.pull["leak"]

        currents = [i for i in self.inputs if i.kind == "current"]
        fields = [i for i in self.inputs if i.kind == "field"]
        syn = [i for i in self.inputs if i.kind == "synapse"]
        outside = [1000 * f.size / (4 * np.pi * SALT * np.maximum(np.sqrt(((self.pieces.middle - np.array(f.at)) ** 2).sum(axis=1)), 1.0)) for f in fields]
        push = [-join.flow(e) for e in outside]
        sy = np.zeros((2, len(syn)))
        sy_at = np.array([s.piece for s in syn], dtype=int)
        sy_pull = np.array([s.pull for s in syn])
        sy_fade = np.array([[np.exp(-dt / s.rise) for s in syn], [np.exp(-dt / s.fall) for s in syn]]).reshape(2, len(syn))
        sy_peak = np.array([s.size / _peak(s.rise, s.fall) for s in syn])
        arrive: Dict[int, List[int]] = {}
        for k, s in enumerate(syn):
            for t in s.times:
                arrive.setdefault(int(round(t / dt)), []).append(k)

        from .. import stage

        kept = (steps + keep - 1) // keep
        live = stage.open_track(stage.cell_head(self._meta(dt), duration, keep * dt, n))
        everywhere = np.empty((n, kept), dtype=np.float32)
        fast = max(1, int(round(0.05 / dt)))
        watch = np.array([w[1] for w in self.watched])
        curves = np.empty((len(watch), (steps + fast - 1) // fast))
        ears = np.zeros((len(self.ears), curves.shape[1]))
        hear = np.array([1 / (4 * np.pi * SALT * np.maximum(np.sqrt(((self.pieces.middle - np.array(at)) ** 2).sum(axis=1)), self.pieces.radius + 1.0))
                         for _, at in self.ears]).reshape(len(self.ears), n)       # pA / (S/m um) -> uV once divided by 1
        calm = int(round(rest / dt))
        spikes: List[float] = []
        above, before = False, float(v[0])
        last = v.copy()
        for step in range(-calm, steps):
            now = step * dt
            if step >= 0:
                if step % keep == 0:
                    everywhere[:, step // keep] = v
                    if live is not None:
                        live.frame(v)
                if step % fast == 0:
                    curves[:, step // fast] = v[watch]
                    if len(ears):
                        ears[:, step // fast] = hear @ (-join.flow(v) + _given(currents, now, n))
            place = (v + shift) / FINE
            spot = np.clip(place.astype(int), 0, most)
            part = (place - spot)[:, None]
            row = table[spot]
            row = row + (table[spot + 1] - row) * part
            place = place + shut
            spot = np.clip(place.astype(int), 0, most)
            part = (place - spot)[:, None]
            low = close[spot]
            row[:, 1::4] = low + (close[spot + 1] - low) * part
            gate = row[:, :4].T + row[:, 4:].T * gate
            m, h, k4, p = gate
            na, k = g_na * m * m * m * h, g_k * (k4 * k4) * (k4 * k4) + g_m * p
            leak = na + k + g_l
            drive = cap / dt * v + na * e_na + k * e_k + g_l * e_l
            if step >= 0:
                for i in currents:
                    if i.start <= now < i.stop:
                        drive[i.piece] += 1000 * (i.wave(now) if i.wave else i.size)
                for i, f in enumerate(fields):
                    if f.start <= now < f.stop:
                        drive += push[i]
                if syn:
                    for a in arrive.get(step, ()):
                        sy[:, a] += 1
                    sy *= sy_fade
                    open_ = sy_peak * (sy[1] - sy[0])
                    np.add.at(leak, sy_at, open_)
                    np.add.at(drive, sy_at, open_ * sy_pull)
            rest_of = leak - guess
            soft = rest_of.copy()
            soft[stiff] = 0.0
            sharp = rest_of[stiff]
            solve = np.linalg.inv(one + corner * sharp) if len(stiff) else one
            guessed, last = 2 * v - last, v
            for _ in range(12):
                new = base(drive - soft * guessed)
                if len(stiff):
                    new -= across @ (sharp * (solve @ new[stiff]))
                left = np.abs(new - guessed).max()
                guessed = new
                if left < 0.01:
                    break
                if not left < 1e4:
                    left = np.inf
                    break
            if not left < 0.05:              # far from the guess, as under a strong electrode: solve all pieces at once
                new = join.solver(cap / dt + leak)(drive)
            v = new
            if not step % 400 and progress and step > 0:
                progress(step / steps)
            here = float(v[0])
            if step >= 0:
                if not above and here >= 0 > before:
                    spikes.append(now + dt * (1 - here / (here - before)) if here != before else now)
                    above = True
                elif above and here < -20:
                    above = False
            before = here
        if not np.isfinite(everywhere).all():
            raise ValueError("The voltage ran away. Use a smaller dt or less current.")
        rec = self._recorded(duration, dt, keep * dt, fast * dt, np.array(spikes), curves, everywhere, ears)
        if live is not None:
            live.close(**stage.cell_tail(rec))
        return rec

    def _meta(self, dt: float) -> Dict[str, Any]:
        s, q, d = self.shape, self.pieces, self.density
        return {
            "kind": "shape", "model": self.name, "dt": dt, "seed": self.seed, "reference": SQUID if self.channels == "squid" else REFERENCE,
            "channels": self.channels, "note": s.note, "inputs": [i.told() for i in self.inputs],
            "ears": [[name, list(at)] for name, at in self.ears], "blocked": [list(b) for b in self.blocked], "watched": [[a, int(b)] for a, b in self.watched],
            "shape": {"x": np.round(s.points, 2).tolist(), "r": np.round(s.radius, 3).tolist(), "up": s.parent.tolist(), "part": s.part.tolist(),
                      "piece": q.of.tolist(), "path": np.round(s.path, 1).tolist()},
            # what a reader needs to work out every current of a piece again
            "membrane": {"area": np.round(self.area, 2).tolist(), "inside": self.inside, "pull": self.pull, "length": np.round(q.length, 2).tolist(),
                         "radius": np.round(q.radius, 3).tolist(), "parent": q.parent.tolist(), "part": q.part.tolist(),
                         **{k: [float(f"{x:.4g}") for x in v] for k, v in d.items()}},
        }

    def _recorded(self, duration: float, dt: float, frame: float, fast: float, spikes: np.ndarray, curves: np.ndarray, everywhere: np.ndarray,
                  ears: np.ndarray) -> Recording:
        traces = [Trace("voltage", curves, fast, "mV", [w[0] for w in self.watched])]
        if len(ears):
            traces.append(Trace("outside", ears, fast, "uV", [e[0] for e in self.ears]))
        traces.append(Trace("everywhere", np.round(everywhere, 2), frame, "mV"))
        return Recording(self.name, duration, spikes, np.zeros(len(spikes), dtype=int), 1, traces, unit_labels=[self.name], meta=self._meta(dt))

    # -- questions ------------------------------------------------------------------------------------

    def resistance(self, at: Any = "soma") -> float:
        """Input resistance at a place, in MOhm: how many mV one nA gives, with the channels closed as at rest."""
        k = self.where(at)
        return float(self.links().solver(self.density["leak"] * self.area * 10).columns(np.array([k]))[k, 0] * 1000)


def _given(currents: Sequence[_Input], now: float, n: int) -> np.ndarray:
    out = np.zeros(n)
    for i in currents:
        if i.start <= now < i.stop:
            out[i.piece] -= 1000 * (i.wave(now) if i.wave else i.size)
    return out * 0.0 + out


def _peak(rise: float, fall: float) -> float:
    t = np.log(fall / rise) * rise * fall / (fall - rise)
    return float(np.exp(-t / fall) - np.exp(-t / rise))


def _named(at: Any) -> str:
    if isinstance(at, str):
        return at
    if isinstance(at, (tuple, list)) and len(at) == 2:
        return f"{at[0]}, {at[1]} um"
    if isinstance(at, (tuple, list, np.ndarray)):
        return "(" + ", ".join(f"{float(x):.0f}" for x in at) + ")"
    return f"piece {at}"
