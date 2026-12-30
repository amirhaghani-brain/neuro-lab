"""Wiring diagrams for the window: where every neuron is, who joins whom, and what a run did."""

from __future__ import annotations

import json
import re
import struct
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..engine.connectomes.diagram import CHEMICAL, ELECTRICAL, SIGNS, Connectome
from ..engine.connectomes.edits import change, listed
from ..engine.connectomes.run import best_way
from ..engine.connectomes.shelf import open_connectome, own
from ..engine.connectomes.sources import PUBLISHED, body_line

LINES = 420                  # connections that are drawn at once around chosen neurons
WAYS = 900                   # connections that are drawn between the neurons that take part in a run
WORDS = 11                   # colours of one label; the rest share one
#: How the axes of a source lie in the picture: to the right of the screen, towards the eye, up. The animal faces us, or its head is on the left.
AXES = {
    "https://flywire.ai": ((0, -1), (2, -1), (1, -1)),
    "https://openworm.org": ((1, 1), (0, 1), (2, 1)),
}


def packed(head: Dict[str, Any], *arrays: Tuple[str, np.ndarray]) -> bytes:
    """A description in JSON and arrays of numbers behind it, each beginning at a multiple of four bytes."""
    parts, at = [], 0
    head = {**head, "arrays": {}}
    for name, a in arrays:
        a = np.ascontiguousarray(a)
        body = a.tobytes()
        head["arrays"][name] = [{"f": "f32", "i": "i32", "u": "u8"}[a.dtype.kind] if a.dtype.itemsize in (1, 4) else "?", at, a.size]
        body += b"\0" * (-len(body) % 4)
        parts.append(body)
        at += len(body)
    text = json.dumps(head, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<I", len(text)) + text + b"".join(parts)


def _spread_out(c: Connectome) -> np.ndarray:
    """Places for a diagram that has none: neurons of a group lie together, joined groups side by side. Only a drawing."""
    n = len(c)
    lots = np.random.default_rng(1)
    if n <= 1200:                                            # neurons push each other away, connections pull them together
        x = lots.normal(size=(n, 3)) * n ** (1 / 3)
        a, b = np.r_[c.chemical.pre, c.electrical.pre], np.r_[c.chemical.post, c.electrical.post]
        for k in range(120):
            d = x[:, None] - x[None]
            r2 = (d ** 2).sum(-1) + 0.05
            push = (d / r2[..., None]).sum(1)
            pull = np.zeros_like(x)
            v = (x[b] - x[a]) * 0.35 / max(1.0, a.size / n) ** 0.7
            np.add.at(pull, a, v)
            np.add.at(pull, b, -v)
            step = push + pull - 0.02 * x
            size = np.linalg.norm(step, axis=1, keepdims=True)
            x += step / np.maximum(size, 1e-9) * np.minimum(size, 1.2 * (1 - k / 130))
        x *= 18
    else:
        words = c.labels[c.groups] if c.groups != "name" else None
        many = len(words.words) if words is not None else 1
        k = np.arange(many) + 0.5
        up, turn = 1 - 2 * k / many, np.pi * (1 + 5 ** 0.5) * k
        middle = np.c_[np.cos(turn) * np.sqrt(1 - up ** 2), np.sin(turn) * np.sqrt(1 - up ** 2), up] * (0 if many == 1 else 1.6)
        count = np.bincount(words.codes, minlength=many) if words is not None else np.array([n])
        ball = lots.normal(size=(n, 3))
        ball *= lots.random((n, 1)) ** (1 / 3) / np.linalg.norm(ball, axis=1, keepdims=True)
        code = words.codes if words is not None else np.zeros(n, dtype=int)
        x = (middle[code] + ball * (count[code] / n)[:, None] ** (1 / 3)) * 9 * n ** (1 / 3)
    return x.astype(np.float32)


def _seen(c: Connectome, x: np.ndarray, middle: np.ndarray) -> np.ndarray:
    """Turn places so that they stand upright in the picture. The camera looks along -y, and its right hand points to -x."""
    axes = AXES.get(c.home, ((0, 1), (1, 1), (2, 1)))
    out = np.stack([(x[..., a] - middle[a]) * s for a, s in axes], -1)
    out[..., 0] *= -1
    return out.astype(np.float32)


class Wiring:
    """What the page about wiring diagrams asks for."""

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.lock = threading.RLock()
        self.changed: Dict[Tuple[str, Tuple[str, ...]], Tuple[Connectome, Connectome]] = {}
        self.places: Dict[int, np.ndarray] = {}

    # -- which diagram ---------------------------------------------------------------------------------------

    def open(self, ask: Dict[str, List[str]]) -> Connectome:
        name = (ask.get("name") or [""])[0]
        if not re.fullmatch(r"[A-Za-z][\w-]{0,59}", name):
            raise ValueError("That is not the name of a wiring diagram.")
        edits = json.loads((ask.get("edits") or ["[]"])[0])
        if not isinstance(edits, list) or len(edits) > 200 or not all(isinstance(e, str) and len(e) < 2000 for e in edits):
            raise ValueError("Changes are a list of sentences.")
        return self.get(name, edits)

    def get(self, name: str, edits: Sequence[str] = ()) -> Connectome:
        with self.lock:
            base = open_connectome(name, self.workspace)
            if not edits:
                return base
            key = (name, tuple(edits))
            if key in self.changed and self.changed[key][0] is base:
                self.changed[key] = self.changed.pop(key)
                return self.changed[key][1]
            # Continue from the longest beginning that is known, so that one more change does not repeat the others.
            start, done = base, 0
            for k in range(len(edits) - 1, 0, -1):
                got = self.changed.get((name, tuple(edits[:k])))
                if got and got[0] is base:
                    start, done = got[1], k
                    break
            c = change(start, *edits[done:])
            self.changed[key] = (base, c)
            while len(self.changed) > 4:
                self.changed.pop(next(iter(self.changed)))
            return c

    # -- what there is ---------------------------------------------------------------------------------------

    def shelf(self) -> Dict[str, Any]:
        mine = []
        for path in own(self.workspace)[:200]:
            try:
                with np.load(path, allow_pickle=False) as box:
                    head = json.loads(bytes(box["head"]).decode())
                    neurons, connections = int(box["sign"].size), int(box["chemical pre"].size)
                mine.append({"name": path.stem, "about": head.get("about", ""), "neurons": neurons, "connections": connections, "last": (head.get("notes") or [""])[-1]})
            except (ValueError, KeyError, OSError):
                mine.append({"name": path.stem, "about": "", "bad": True})
        return {"published": [{"name": p.name, "title": p.title, "about": p.about, "size": p.size, "cite": p.cite, "licence": p.licence, "home": p.home, "bytes": p.bytes, "here": p.here, "try": p.try_}
                              for p in PUBLISHED.values()], "own": mine, "changes": listed()}

    # -- the picture -----------------------------------------------------------------------------------------

    def place(self, c: Connectome) -> np.ndarray:
        """Where the neurons are in the picture, with the middle of all at zero."""
        if c.place is None:
            return _spread_out(c)
        x = np.array(c.place, dtype=np.float32)
        known = np.isfinite(x).all(1)
        middle = (x[known].min(0) + x[known].max(0)) / 2
        if not known.all():                                  # neurons without a place float beside the others
            lots = np.random.default_rng(1)
            size = (x[known].max(0) - x[known].min(0)) / 2
            x[~known] = middle + size * np.array([0.0, 0.0, 1.25]) + lots.normal(size=(int((~known).sum()), 3)) * size.max() * 0.03
        return _seen(c, x, middle)

    def picture(self, ask: Dict[str, List[str]]) -> bytes:
        c = self.open(ask)
        out, into = c.strength()
        weight = np.log1p(out + into)
        top = float(weight.max()) or 1.0
        shown, codes = [], []
        for key, column in c.labels.items():
            if key in ("name",) or not 1 < len(column.words) <= (400 if key == "type" else 140):
                continue
            counts = column.counts()
            if key == "type" and len(counts) > 24:
                continue
            first = [w for w, _ in counts if w][:WORDS]
            at = {w: k for k, w in enumerate(first)}
            codes.append((f"label{len(shown)}", np.array([at.get(w, len(first)) for w in column.words], dtype=np.uint8)[column.codes]))
            rest = len(c) - sum(n for w, n in counts if w in at)
            shown.append({"key": key, "words": [[w, dict(counts)[w]] for w in first] + ([["not said" if len(counts) <= len(first) + 1 else "all others", rest]] if rest else [])})
        threads: List[Tuple[str, np.ndarray]] = []
        if c.threads is not None and c.place is not None:
            pieces, whose = c.threads
            known = np.isfinite(c.place).all(1)
            middle = (c.place[known].min(0) + c.place[known].max(0)) / 2
            threads = [("threads", _seen(c, pieces.reshape(-1, 2, 3), middle).reshape(-1)), ("whose", whose.astype(np.int32))]
            if c.home == "https://openworm.org":             # the skin around it all
                line = body_line(pieces.reshape(-1, 3))
                threads.append(("body", np.c_[_seen(c, line[:, [1, 0, 2]], middle), line[:, 3].astype(np.float32)].reshape(-1)))
        head = {"name": c.name, "about": c.about, "source": c.source, "licence": c.licence, "home": c.home, "notes": list(c.notes), "counted": c.counted, "neurons": len(c), "connections": int(c.chemical.size),
                "gaps": int(c.electrical.size), "synapses": float(c.chemical.count.sum()), "how": best_way(c), "measured": c.place is not None, "labels": shown, "group": c.groups if c.groups != "name" else "",
                "sets": [[k, int(v.size)] for k, v in c.sets.items()], "effects": {str(s): int((c.sign == s).sum()) for s in SIGNS}, "names": list(c.names(np.arange(len(c)))) if len(c) <= 3000 else None,
                "columns": [k for k in c.labels if k != "name"], "worm": c.home == "https://openworm.org", "own": c.name not in PUBLISHED,
                "tries": [vars(t) for t in PUBLISHED[c.name].tries] if c.name in PUBLISHED else []}
        few = [] if c.chemical.size + c.electrical.size > LINES else [("lines", np.concatenate([np.c_[x.pre, x.post, x.count, np.full(x.size, float(x is c.electrical))] for x in (c.chemical, c.electrical)]).astype(np.float32).reshape(-1))]
        return packed(head, *few, ("place", self.place(c).reshape(-1)), ("sign", (c.sign + 1).astype(np.uint8)), ("weight", (255 * weight / top).astype(np.uint8)), *codes, *threads)

    # -- questions -------------------------------------------------------------------------------------------

    def one(self, ask: Dict[str, List[str]]) -> Dict[str, Any]:
        """What is known about one neuron, by its position in the list: for the pointer."""
        c, i = self.open(ask), int(ask["at"][0])
        if not 0 <= i < len(c):
            raise ValueError("There is no such neuron.")
        return {"at": i, "name": c.names(i), "is": [v[i] for k, v in c.labels.items() if k in ("type", "class", "kind") and v[i] and v[i] != c.names(i)], "sign": int(c.sign[i])}

    @staticmethod
    def _who(c: Connectome, ask: Dict[str, List[str]]) -> np.ndarray:
        """Neurons by their positions, or by what the person wrote."""
        if ask.get("at"):
            who = np.unique([int(i) for i in ask["at"][0].split(",")[:400]])
            if who[0] < 0 or who[-1] >= len(c):
                raise ValueError("There is no such neuron.")
            return who
        return c.find((ask.get("who") or [""])[0])

    def find(self, ask: Dict[str, List[str]]) -> bytes:
        c = self.open(ask)
        who = self._who(c, ask)
        return packed({"count": int(who.size), "rows": c.told(who[:40])}, ("who", who.astype(np.int32)))

    def card(self, ask: Dict[str, List[str]]) -> bytes:
        """Some neurons, their partners, and the connections to draw."""
        c = self.open(ask)
        who = self._who(c, ask)
        inside = np.zeros(len(c), dtype=bool)
        inside[who] = True
        head: Dict[str, Any] = {"count": int(who.size), "rows": c.told(who[:12])}
        drawn: List[np.ndarray] = []
        for kind, links in ((CHEMICAL, c.chemical), (ELECTRICAL, c.electrical)):
            hit = np.flatnonzero(inside[links.pre] | inside[links.post])
            best = hit[np.argsort(-links.count[hit], kind="stable")[: LINES if kind == CHEMICAL else LINES // 3]]
            drawn.append(np.c_[links.pre[best], links.post[best], links.count[best], np.full(best.size, float(kind == ELECTRICAL))])
        for key, way, kind in (("to", "to", CHEMICAL), ("from", "from", CHEMICAL), ("gaps", "to", ELECTRICAL)):
            rows = c.partners(who, way, kind) if (kind == CHEMICAL or c.electrical.size) else []
            head[key] = {"count": len(rows), "sum": float(sum(r[1] for r in rows)), "rows": [{"at": int(i), "name": c.names(int(i)), "is": self._is(c, int(i)), "count": float(n), "share": float(s), "sign": int(c.sign[i])} for i, n, s in rows[:60]]}
        return packed(head, ("who", who.astype(np.int32)), ("lines", np.concatenate(drawn).astype(np.float32).reshape(-1)))

    @staticmethod
    def _is(c: Connectome, i: int) -> str:
        name = c.names(i)
        return next((c.labels[k][i] for k in ("type", "class") if k in c.labels and c.labels[k][i] and not name.lower().startswith(c.labels[k][i].lower())), "")

    def way(self, ask: Dict[str, List[str]]) -> Dict[str, Any]:
        c = self.open(ask)
        steps = c.path(ask["from"][0], ask["to"][0])
        return {"steps": [{"at": int(i), "name": c.names(int(i)), "is": self._is(c, int(i)), "count": float(n), "share": float(s), "sign": int(c.sign[i])} for i, n, s in steps]}

    # -- a run -----------------------------------------------------------------------------------------------

    def played(self, rec: Any, run: Optional[str] = None) -> bytes:
        """A run, with everything that is needed to play it on the diagram."""
        m = rec.meta
        if m.get("kind") != "connectome" or "rate" not in rec.arrays:
            raise ValueError("This run cannot be shown on a wiring diagram.")
        c = self.get(m["connectome"], m.get("edits") or [])
        if len(c) != m["neurons"] or c.chemical.size + c.electrical.size != m["connections"]:
            raise ValueError(f"The diagram '{m['connectome']}' has changed since this run.")
        spikes = m["how"] == "spikes"
        rate, driven = rec.arrays["rate"], rec.arrays["driven"]
        cells = rec.arrays["cells"] if spikes else np.flatnonzero(np.abs(rate) > 0.5).astype(np.int32)
        awake = np.zeros(len(c), dtype=bool)
        awake[cells] = True
        awake[rec.arrays["silent"]] = False
        drawn = []
        most = WAYS if spikes else WAYS // 3                      # without spikes the branches show the activity, where they are known
        for kind, links in ((0.0, c.chemical), (1.0, c.electrical)):
            hit = np.flatnonzero(awake[links.pre] & awake[links.post])
            much = links.count[hit] * np.sqrt(np.abs(rate[links.pre[hit]]) + 1e-6)
            best = hit[np.argsort(-much, kind="stable")[: most if not kind else most // 4]]
            drawn.append(np.c_[links.pre[best], links.post[best], links.count[best], np.full(best.size, kind)])
        size = np.abs(rate)
        who = np.flatnonzero(size > (0 if spikes else 0.5))
        who = who[np.argsort(-size[who], kind="stable")]
        seen = set(c.find(m["watch"]).tolist()) if m.get("watch") else set()
        shown = [*who[:300], *(i for i in who[300:] if int(i) in seen)]
        rows = [{"at": int(i), "name": c.names(int(i)), "is": self._is(c, int(i)), "rate": float(rate[i]), "spread": float(rec.arrays["spread"][i]), "sign": int(c.sign[i]), "driven": bool(i in driven), "watched": int(i) in seen} for i in shown]
        head = {"run": run, "how": m["how"], "duration": rec.duration, "drive": m["drive"], "silent": m.get("silent") or "", "watch": m.get("watch") or "", "trials": m["trials"], "seed": m["seed"], "summary": m.get("summary") or [],
                "notes": m.get("notes") or [], "reference": m.get("reference") or "", "answers": int(who.size - np.isin(driven, who).sum()), "rows": rows, "command": m.get("command") or ""}
        arrays = [("driven", driven), ("silent", rec.arrays["silent"]), ("lines", np.concatenate(drawn).astype(np.float32).reshape(-1)), ("cells", cells.astype(np.int32))]
        if spikes:
            arrays += [("times", rec.spike_times.astype(np.float32)), ("ids", rec.spike_ids.astype(np.int32))]
        else:
            volts = rec.arrays["volts"][cells]
            head["samples"] = int(volts.shape[1])
            arrays.append(("volts", volts.astype(np.float32).reshape(-1)))
        return packed(head, *arrays)


__all__ = ["Wiring", "packed"]
