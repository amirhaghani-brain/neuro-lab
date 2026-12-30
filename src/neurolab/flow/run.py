"""Runs a flow: works out the order, does each block once, and does only the changed ones again."""

from __future__ import annotations

import heapq
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from . import blocks as B
from . import cells as N
from .own import NotYet, asking, own_blocks, own_flows
from .values import NAMES, FlowError, stamp

MOST_BLOCKS = 300
DEEPEST = 6
Tell = Callable[[Dict[str, Any]], None]
CELLS = ("neuron", "network")


class Stopped(Exception):
    """Somebody asked for something newer."""


@dataclass
class Step:
    """One block of a flow, ready to run."""

    id: str
    kind: B.Kind
    settings: Dict[str, Any]
    name: str
    ins: List[B.Port] = field(default_factory=list)
    outs: List[B.Port] = field(default_factory=list)
    wires: List[Dict[str, Any]] = field(default_factory=list)          # that arrive here
    bad: Optional[FlowError] = None


def check(flow: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The blocks and wires of a flow, each with what it must have."""
    if not isinstance(flow, Mapping) or not isinstance(flow.get("blocks", []), list) or not isinstance(flow.get("wires", []), list):
        raise FlowError("This is not a flow.")
    blocks, wires, seen = [], [], set()
    for n, b in enumerate(flow.get("blocks", [])):
        if not isinstance(b, Mapping) or not b.get("id") or not b.get("kind"):
            raise FlowError(f"Block {n + 1} has no id or no kind.")
        id = str(b["id"])[:40]
        if id in seen or not id.replace("_", "").isalnum():
            raise FlowError(f"Block {n + 1} has the id '{id}', which is taken or not a plain word.")
        seen.add(id)
        blocks.append({**b, "id": id, "kind": str(b["kind"]), "set": dict(b.get("set") or {})})
    if len(blocks) > MOST_BLOCKS:
        raise FlowError(f"That is over {MOST_BLOCKS} blocks.")
    for w in flow.get("wires", []):
        if not (isinstance(w, Mapping) and all(isinstance(w.get(k), (list, tuple)) and len(w[k]) == 2 for k in ("from", "to"))):
            raise FlowError("A wire goes from [block, output] to [block, input].")
        if w["from"][0] in seen and w["to"][0] in seen:
            wires.append({"from": [str(q) for q in w["from"]], "to": [str(q) for q in w["to"]], "set": dict(w.get("set") or {})})
    return blocks, wires


def loops(ids: Sequence[str], after: Mapping[str, Set[str]]) -> List[List[str]]:
    """Blocks in the order in which they can run. Those that wait for each other come together (Tarjan's strongly connected parts)."""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    stack: List[str] = []
    out: List[List[str]] = []

    for root in ids:
        if root in index:
            continue
        work = [(root, iter(sorted(after[root])))]
        index[root] = low[root] = len(index)
        stack.append(root)
        while work:
            at, more = work[-1]
            for q in more:
                if q not in index:
                    index[q] = low[q] = len(index)
                    stack.append(q)
                    work.append((q, iter(sorted(after[q]))))
                    break
                if q in stack:
                    low[at] = min(low[at], index[q])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[at])
                if low[at] == index[at]:
                    part = []
                    while True:
                        q = stack.pop()
                        part.append(q)
                        if q == at:
                            break
                    out.append(part)
    # Of all orders that work, take the one closest to how the blocks are listed.
    place = {id: i for i, id in enumerate(ids)}
    part_of = {id: k for k, p in enumerate(out) for id in p}
    waits = [0] * len(out)
    joined = {(part_of[a], part_of[b]) for a in ids for b in after[a] if part_of[a] != part_of[b]}
    for _, b in joined:
        waits[b] += 1
    first = [min(place[id] for id in p) for p in out]
    ready = [(first[k], k) for k in range(len(out)) if not waits[k]]
    heapq.heapify(ready)
    order = []
    while ready:
        _, k = heapq.heappop(ready)
        order.append(sorted(out[k], key=place.__getitem__))
        for a, b in joined:
            if a == k:
                waits[b] -= 1
                if not waits[b]:
                    heapq.heappush(ready, (first[b], b))
    return order


@dataclass
class Group:
    """Several blocks folded into one. They run like all others; only the picture of them is one block."""

    id: str
    name: str
    ins: List[Dict[str, Any]]                      # key, label, and which inputs inside it leads to
    outs: List[Dict[str, Any]]                     # key, label, and which output inside it comes from
    members: List[str]
    show: str                                      # the block whose result the folded one shows


def unfold(blocks: List[Dict[str, Any]], wires: List[Dict[str, Any]], known: Mapping[str, Mapping[str, Any]], depth: int = 0) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Group]]:
    """Take the blocks out of every folded one. ``b4`` inside of ``b2`` is then called ``b2__b4``."""
    groups: List[Group] = []
    out: List[Dict[str, Any]] = []
    for b in blocks:
        folded = b["set"] if b["kind"] == "group" else known.get(b["kind"])
        if folded is None:
            out.append(b)
            continue
        if depth >= DEEPEST:
            raise FlowError("Blocks are folded into each other too deeply. Does one of them hold itself?")
        inside = folded.get("inside") or {}
        inner, joined = check(inside)
        before = b["id"] + "__"
        inner = [{**q, "id": before + q["id"]} for q in inner]
        joined = [{**w, "from": [before + w["from"][0], w["from"][1]], "to": [before + w["to"][0], w["to"][1]]} for w in joined]
        ins = [{**p, "to": [[before + a, k] for a, k in p.get("to", [])]} for p in folded.get("in") or []]
        outs = [{**p, "from": [before + p["from"][0], p["from"][1]]} for p in folded.get("out") or [] if p.get("from")]
        inner, joined, deeper = unfold(inner, joined, known, depth + 1)
        ids = [q["id"] for q in inner]
        show = before + str(folded.get("show") or "")
        groups.append(Group(b["id"], str(b.get("name") or folded.get("name") or "Folded blocks")[:60], ins, outs, ids, show))
        groups += deeper
        out += inner
        # What was joined to the folded block is now joined to the blocks inside it.
        fresh = []
        for w in wires:
            ends = [w["from"]]
            if w["from"][0] == b["id"]:
                ends = [p["from"] for p in outs if p["key"] == w["from"][1]]
            aims = [w["to"]]
            if w["to"][0] == b["id"]:
                aims = [q for p in ins if p["key"] == w["to"][1] for q in p["to"]]
            fresh += [{**w, "from": e, "to": a} for e in ends for a in aims]
        wires = fresh + joined
    # A folded block may lead to another folded one, so go on until every wire ends at a block that is there.
    names = {g.id: g for g in groups}
    changed = True
    while changed:
        changed, fresh = False, []
        for w in wires:
            a, c = names.get(w["from"][0]), names.get(w["to"][0])
            if a or c:
                changed = True
                ends = [p["from"] for p in a.outs if p["key"] == w["from"][1]] if a else [w["from"]]
                aims = [q for p in c.ins if p["key"] == w["to"][1] for q in p["to"]] if c else [w["to"]]
                fresh += [{**w, "from": e, "to": q} for e in ends for q in aims]
            else:
                fresh.append(w)
        wires = fresh
    if len(out) > MOST_BLOCKS:
        raise FlowError(f"That is over {MOST_BLOCKS} blocks.")
    return out, wires, groups


class _Folded:
    """Tells about a folded block what its insides tell about themselves."""

    def __init__(self, groups: List[Group], steps: Mapping[str, Step], tell: Tell):
        self.tell, self.groups, self.steps = tell, groups, steps
        self.news: Dict[str, Dict[str, Any]] = {}

    def __call__(self, news: Dict[str, Any]) -> None:
        self.tell(news)
        self.news[news["block"]] = news
        for g in self.groups:
            if news["block"] in g.members:
                self.tell(self.of(g))

    def of(self, g: Group) -> Dict[str, Any]:
        got = [self.news.get(id, {"state": "waiting"}) for id in g.members]
        names = [self.steps[id].name for id in g.members]
        out: Dict[str, Any] = {"block": g.id, "in": [self._port(p["to"][0], p, True) for p in g.ins if p["to"] and p["to"][0][0] in self.steps],
                               "out": [self._port(p["from"], p, False) for p in g.outs if p["from"][0] in self.steps]}
        for state in ("failed", "asks", "running"):
            here = next((i for i, n in enumerate(got) if n["state"] == state), None)
            if here is not None:
                n = got[here]
                return {**out, "state": state, "text": f"{names[here]}: {n['text']}" if n.get("text") else "", "part": n.get("part"), "step": names[here]}
        done = sum(n["state"] == "done" for n in got)
        if done < len(got):
            return {**out, "state": "waiting", "text": next((n.get("text", "") for n in got if n["state"] == "waiting" and n.get("text")), "")}
        last = self.news.get(g.show) or got[-1]
        gives = {p["key"]: self.news.get(p["from"][0], {}).get("gives", {}).get(p["from"][1]) for p in g.outs}
        return {**out, **{k: last[k] for k in ("text", "panel", "panels", "scene", "notes", "printed", "big", "glow", "mark") if k in last}, "state": "done", "gives": {k: v for k, v in gives.items() if v},
                "shows": last.get("block"), "seconds": round(sum(n.get("seconds", 0) for n in got), 3)}

    def _port(self, end: Sequence[str], p: Mapping[str, Any], come: bool) -> Dict[str, Any]:
        step = self.steps[end[0]]
        port = next((q for q in (step.ins if come else step.outs) if q.key == end[1]), None)
        told = port.told() if port else {"takes": list(NAMES), "many": False, "need": False, "into": ""}
        return {**told, "key": p["key"], "label": str(p.get("label") or p["key"])}


class Runner:
    """Keeps what every block gave, so that a change is followed only from where it was made."""

    def __init__(self, workspace: Optional[Path] = None, most: int = 400):
        self.workspace, self.most = workspace, most
        self.kept: Dict[str, B.Outcome] = {}
        self.made: Dict[str, str] = {}               # block -> stamp of its newest result
        self.memo: Dict[str, Any] = {}               # what was learned, kept while the settings stay the same

    def kinds(self) -> Dict[str, B.Kind]:
        return {**B.KINDS, **own_blocks(self.workspace)}

    def told(self) -> List[Dict[str, Any]]:
        """All kinds as plain data, for a page that offers them. Folded blocks that were kept have the ports of their insides."""
        out = [k.told() for k in self.kinds().values()]
        for key, folded in own_flows(self.workspace).items():
            row = {"key": key, "name": folded["name"], "group": "Yours", "about": str(folded.get("about") or "Blocks that you folded into one"), "more": f"From blocks/{key[4:]}.flow", "settings": [], "presets": [], "in": [], "out": [], "folded": folded}
            try:
                steps, _, groups = self._steps({"blocks": [{"id": "b1", "kind": key}], "wires": []})
                port = _Folded(groups, steps, lambda news: None).of(groups[0])
                row["in"], row["out"] = port["in"], port["out"]
            except (FlowError, LookupError, TypeError, ValueError) as error:
                row["about"] = f"It cannot be read: {error}"
            out.append(row)
        waits = asking(self.workspace)
        return [{**row, "python": waits[row["key"]]} if row["key"] in waits else row for row in out]

    def _steps(self, flow: Mapping[str, Any]) -> Tuple[Dict[str, Step], List[Dict[str, Any]], List[Group]]:
        blocks, wires = check(flow)
        blocks, wires, groups = unfold(blocks, wires, own_flows(self.workspace))
        kinds = self.kinds()
        steps: Dict[str, Step] = {}
        for b in blocks:
            kind = kinds.get(b["kind"])
            if kind is None:
                gone = B.Kind(b["kind"], b["kind"], "", "", (), lambda s: ([], []), lambda *a: B.Outcome())
                steps[b["id"]] = Step(b["id"], gone, {}, str(b.get("name") or b["kind"]), bad=FlowError(f"There is no block called '{b['kind']}' here."))
                continue
            step = Step(b["id"], kind, {}, str(b.get("name") or kind.name)[:60])
            try:
                step.settings = kind.fill(b["set"])
                step.ins, step.outs = kind.ports(step.settings)
            except FlowError as error:
                step.bad = error
            steps[b["id"]] = step
        wires = [w for w in wires if w["from"][0] in steps and w["to"][0] in steps]
        for w in wires:
            steps[w["to"][0]].wires.append(w)
        return steps, wires, groups

    def run(self, flow: Mapping[str, Any], tell: Tell = lambda news: None, scripts: bool = True, stop: Callable[[], bool] = lambda: False) -> Dict[str, B.Outcome]:
        """Do everything that is not done yet. ``tell`` hears about every block as it goes along."""
        steps, wires, groups = self._steps(flow)
        tell = _Folded(groups, steps, tell) if groups else tell
        world = B.World(float(min(max(float(flow.get("time") or 1000), 1), 600_000)), int(flow.get("seed") or 1), self.workspace, scripts, memo=self.memo)
        for s in steps.values():
            news: Dict[str, Any] = {"block": s.id, "state": "waiting", "in": [p.told() for p in s.ins]}
            if s.outs or not s.bad:
                news["out"] = [p.told() for p in s.outs]
            if s.bad:
                news.update(state="failed", text=str(s.bad), line=s.bad.line)
            elif s.kind.key == "note":
                news["state"] = "done"
            tell(news)
        after: Dict[str, Set[str]] = {id: set() for id in steps}
        for w in wires:
            after[w["from"][0]].add(w["to"][0])
        done: Dict[str, B.Outcome] = {}
        marks: Dict[str, str] = {}
        for part in loops(list(steps), after):
            if stop():
                raise Stopped
            looped = len(part) > 1 or part[0] in after[part[0]]
            group = [steps[id] for id in part]
            if any(s.bad for s in group):
                for s in group:
                    if not s.bad:
                        tell({"block": s.id, "state": "waiting", "text": f"Waits for {next(q.name for q in group if q.bad)}."})
                continue
            if group[0].kind.key == "note":
                continue
            began = time.perf_counter()
            try:
                if looped:
                    self._loop(group, steps, done, marks, world, tell, stop)
                else:
                    self._one(group[0], steps, done, marks, world, tell, stop)
            except NotYet as error:
                for s in group:
                    tell({"block": s.id, "state": "asks", "text": str(error)})
            except _Waits as error:
                for s in group:
                    tell({"block": s.id, "state": "waiting", "text": str(error)})
            except FlowError as error:
                for s in group:
                    tell({"block": s.id, "state": "failed", "text": str(error), "line": error.line, "seconds": time.perf_counter() - began})
            except (Stopped, KeyboardInterrupt):
                raise
            except MemoryError:
                for s in group:
                    tell({"block": s.id, "state": "failed", "text": "That needs more memory than there is. Take a shorter piece."})
            except Exception as error:  # noqa: BLE001 - a block must never take the others down
                for s in group:
                    tell({"block": s.id, "state": "failed", "text": f"{type(error).__name__}: {error}", "seconds": time.perf_counter() - began})
        while len(self.kept) > self.most:
            old = next(k for k in self.kept if k not in marks.values()) if any(k not in marks.values() for k in self.kept) else next(iter(self.kept))
            self.kept.pop(old)
        for old in list(self.memo)[:-120]:
            del self.memo[old]
        return done

    def _arrivals(self, step: Step, steps: Mapping[str, Step], done: Mapping[str, B.Outcome], marks: Mapping[str, str], inside: Set[str] = frozenset()) -> Tuple[Dict[str, List[B.Arrived]], List[Any]]:      # type: ignore[assignment]
        """What reaches a block, after checking that it fits."""
        ports = {p.key: p for p in step.ins}
        got: Dict[str, List[B.Arrived]] = {}
        what: List[Any] = []
        for w in step.wires:
            (source, out), (_, key) = w["from"], w["to"]
            if source in inside:
                continue
            sender = steps[source]
            if key not in ports:
                raise FlowError(f"It has no input called '{key.strip()}' any more. Take that wire away, or name it again.")
            if source not in done:
                raise _Waits(f"Waits for {sender.name}.")
            value = done[source].outs.get(out)
            if value is None:
                have = ", ".join(done[source].outs) or "nothing"
                raise FlowError(f"{sender.name} does not give '{out.strip()}'. It gives {have}.")
            port = ports[key]
            if value.kind not in port.takes:
                raise FlowError(f"“{port.label}” takes {' or '.join(NAMES[t] for t in port.takes)}, and {sender.name} gives {NAMES[value.kind]}." + _bridge(value.kind, port.takes))
            if got.get(key) and not port.many:
                raise FlowError(f"“{port.label}” takes one wire, and there are more.")
            got.setdefault(key, []).append(B.Arrived(value, w["set"], sender.name))
            what.append([key, marks[source], out, sorted((k, str(v)) for k, v in w["set"].items()), sender.name if step.kind.key in ("chart", "compare", "learn") else ""])
        for p in step.ins:
            if p.need and p.key not in got and step.kind.key not in ("equation", "script") and not step.kind.key.startswith("own/"):
                raise _Waits(f"Connect something to “{p.label}”.")
        return got, what

    def _one(self, step: Step, steps: Mapping[str, Step], done: Dict[str, B.Outcome], marks: Dict[str, str], world: B.World, tell: Tell, stop: Callable[[], bool]) -> None:
        got, what = self._arrivals(step, steps, done, marks)
        mark = stamp(step.kind.key, sorted((k, str(v)) for k, v in step.settings.items()), what, world.duration, world.seed, step.kind.sources(step.settings, world))
        out, began = self.kept.pop(mark, None), time.perf_counter()
        if out is None:
            tell({"block": step.id, "state": "running"})
            world.tell = _progress(step.id, tell, stop)
            out = step.kind.work(step.settings, got, world)
        self._keep(step, mark, out, done, marks, tell, time.perf_counter() - began)

    def _loop(self, group: List[Step], steps: Mapping[str, Step], done: Dict[str, B.Outcome], marks: Dict[str, str], world: B.World, tell: Tell, stop: Callable[[], bool]) -> None:
        """Blocks of neurons that listen to each other become one simulation."""
        ids = {s.id for s in group}
        odd = next((s for s in group if s.kind.key not in CELLS), None)
        if odd is not None:
            raise FlowError(f"{' → '.join(s.name for s in group)} is a loop, and only neurons can wait for each other. Take one wire away" + (f", or put the maths of {odd.name} into the neuron." if odd.kind.key == "equation" else "."))
        inside, outside, what, programs = [], {}, [], {}
        for s in group:
            programs[s.id] = N.program_of(s.settings["text"])
            groups = list(programs[s.id].data["groups"])
            for w in s.wires:
                if w["from"][0] in ids:
                    if w["from"][1] == "voltage":
                        raise FlowError("In a loop, neurons reach each other through their spikes. Take the wire from the spikes instead of the voltage.")
                    if w["to"][1] not in groups:
                        raise FlowError(f"{s.name} has no input called '{w['to'][1]}' any more.")
                    inside.append((w["from"][0], w["from"][1], s.id, w["to"][1], w["set"]))
            got, own = self._arrivals(s, steps, done, marks, ids)
            outside[s.id] = [N.Entry(key, a.value, a.wire) for key, all_of_them in got.items() for a in all_of_them]
            what.append([s.id, s.settings["text"], own])
        mark = stamp("loop", what, [[*w[:4], sorted((k, str(v)) for k, v in w[4].items())] for w in inside], world.duration, world.seed)
        began, first = time.perf_counter(), self.kept.get(f"{mark}-{group[0].id}")
        if first is None:
            for s in group:
                tell({"block": s.id, "state": "running"})
            say = [_progress(s.id, tell, stop) for s in group]
            span = max([e.value.duration for entries in outside.values() for e in entries if e.value.kind != "table"], default=world.duration)       # type: ignore[union-attr]
            rec, outs = N.simulate(programs, inside, outside, B._span(span), world.seed, lambda u: [f(u, "") for f in say][0])
            for s in group:
                out = B._cells_said(rec, outs[s.id])
                out.notes.append("Simulated as one network together with " + ", ".join(q.name for q in group if q is not s) + ".")
                self.kept[f"{mark}-{s.id}"] = out
        for s in group:
            self._keep(s, f"{mark}-{s.id}", self.kept.pop(f"{mark}-{s.id}"), done, marks, tell, time.perf_counter() - began)

    def _keep(self, step: Step, mark: str, out: B.Outcome, done: Dict[str, B.Outcome], marks: Dict[str, str], tell: Tell, seconds: float) -> None:
        self.kept[mark] = out                              # last in line, so that it is forgotten last
        self.made[step.id] = mark
        done[step.id], marks[step.id] = out, mark
        news = {"block": step.id, "state": "done", "mark": mark, "text": out.say, "seconds": round(seconds, 3), "gives": {k: {"kind": v.kind, "said": v.said(), "unit": getattr(v, "unit", "")} for k, v in out.outs.items()},
                "panel": out.panels[0] if out.panels else None, "panels": len(out.panels), "scene": out.scene is not None, "notes": out.notes, "printed": bool(out.text)}
        if out.big:
            news["big"] = out.big
        if out.glow is not None:
            news["glow"] = round(out.glow, 3)
        if out.ports:
            news["out"] = [p.told() for p in out.ports["out"]]
        tell(news)


class _Waits(Exception):
    """Something before it is not there yet."""


def _bridge(kind: str, takes: Sequence[str]) -> str:
    """Which block turns one into the other."""
    name = {("spikes", "signal"): "Firing rate or Synapse", ("signal", "spikes"): "Find spikes", ("table", "signal"): "Columns to signal", ("table", "examples"): "Examples from a table", ("answers", "table"): "The strongest wins"}.get((kind, takes[0]))
    return f" Put “{name}” between them." if name else ""


def _progress(id: str, tell: Tell, stop: Callable[[], bool]) -> Callable[[float, str], None]:
    last = [0.0]

    def say(part: float, step: str = "") -> None:
        if stop():
            raise Stopped
        now = time.perf_counter()
        if now - last[0] > 0.15:
            last[0] = now
            tell({"block": id, "state": "running", "part": round(float(part), 3), "step": step})

    return say
