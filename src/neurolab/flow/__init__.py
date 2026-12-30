"""Flows: blocks that take something in, change it, and pass it on, joined by wires.

    import neurolab as nl

    flow = nl.Flow(time=1000)
    push = flow.add("wave", size=2, base=2, rate=4)
    cell = flow.add("neuron")
    flow.join(push, cell)
    done = flow.run()
    print(done[cell].say)
    flow.save("my-first.flow")

The canvas of the Studio shows the same thing and writes the same file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

from ..engine.recording import Recording
from . import pictures, training  # noqa: F401 - they add their blocks
from .blocks import KINDS, Kind, Outcome
from .run import Runner, check
from .values import Answers, Examples, FlowError, Signal, Spikes, Table

__all__ = ["Flow", "FlowError", "Signal", "Spikes", "Table", "Examples", "Answers", "KINDS", "Kind", "Outcome", "Runner"]


class Flow:
    """Blocks and wires. ``Flow("file.flow")`` opens one that was saved."""

    def __init__(self, file: Union[str, Path, Mapping[str, Any], None] = None, *, time: float = 1000.0, seed: int = 1, workspace: Optional[Path] = None):
        self.data: Dict[str, Any] = {"flow": 1, "time": float(time), "seed": int(seed), "blocks": [], "wires": []}
        if isinstance(file, Mapping):
            self.data.update(json.loads(json.dumps(file)))
        elif file is not None:
            try:
                self.data.update(json.loads(Path(file).expanduser().read_text(encoding="utf-8")))
            except json.JSONDecodeError as error:
                raise FlowError(f"{Path(file).name} is not a flow: line {error.lineno} cannot be read.") from None
        check(self.data)
        self._runner = Runner(workspace)
        self._kinds = self._runner.kinds()

    def __repr__(self) -> str:
        return f"Flow of {len(self.data['blocks'])} blocks: " + ", ".join(b.get("name") or b["kind"] for b in self.data["blocks"][:8])

    @property
    def title(self) -> str:
        return str(self.data.get("title") or "A canvas")

    def kinds(self) -> Dict[str, Kind]:
        """Every kind of block there is, your own ones included."""
        return self._kinds

    def blocks(self) -> List[Dict[str, Any]]:
        """All blocks, also those inside of folded ones."""
        def inside(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            return [q for b in blocks for q in (inside(b["set"]["inside"]["blocks"]) if b["kind"] == "group" else [b])]

        return inside(self.data["blocks"])

    def block(self, name: str) -> Dict[str, Any]:
        """The block with this id, or with this name."""
        b = next((b for b in self.data["blocks"] if b["id"] == name), None) or next((b for b in self.blocks() if self._said(b).lower() == name.strip().lower()), None)
        if b is None:
            raise FlowError(f"There is no block '{name}'. There are: {', '.join(self._said(q) for q in self.data['blocks'][:12])}")
        return b

    def _said(self, b: Mapping[str, Any]) -> str:
        kind = self._kinds.get(b["kind"])
        return str(b.get("name") or (kind.name if kind else b["kind"].split("/")[-1]))

    def name(self, id: str) -> str:
        """What stands on the block. Blocks inside of a folded one say so."""
        at, names = self.data["blocks"], []
        for part in id.split("__"):
            b = next((b for b in at if b["id"] == part), None)
            if b is None:
                return names[-1] if names else id
            names.append(self._said(b))
            at = b["set"]["inside"]["blocks"] if b["kind"] == "group" else []
        return " / ".join(names)

    def recording(self, done: Mapping[str, Outcome], show: Sequence[str] = ()) -> Recording:
        """What was found, as a result that can be kept. Without ``show``: the blocks that no other one listens to."""
        from ..engine.analysis.panels import analysis

        heard = {w["from"][0] for w in self.data["wires"]}
        ends = [id for id in show if id in done] or [b["id"] for b in self.data["blocks"] if b["id"] in done and b["id"] not in heard and done[b["id"]].panels] or list(done)[-1:]
        many = len(ends) > 1
        panels = [{**p, "title": f"{self.name(id)}: {p['title']}" if many and p.get("title") and p["title"] != self.name(id) else p.get("title") or self.name(id)} for id in ends for p in done[id].panels]
        said = [" ".join(q for q in (f"{self.name(id)}:" if many else "", done[id].big and f"{done[id].big}.", done[id].say) if q) for id in ends]
        return analysis(self.title, said, panels, notes=list(dict.fromkeys(n for id in ends for n in done[id].notes)), tool="flow", duration=float(self.data["time"]), seed=int(self.data["seed"]),
                        data={"flow": self.data, "blocks": {self.name(id): o.say for id, o in done.items()}})

    def add(self, kind: str, name: str = "", **settings: Any) -> str:
        """Add a block and get its id. ``KINDS`` lists the kinds, and each knows its settings."""
        kinds = self._kinds
        if kind not in kinds:
            raise FlowError(f"There is no block called '{kind}'. There are: {', '.join(kinds)}")
        known = [s["key"] for s in kinds[kind].settings]
        for k in settings:
            if k not in known:
                raise FlowError(f"{kind} has no setting '{k}'. It has: {', '.join(known) or 'none'}")
        kinds[kind].fill(settings)
        n = 1 + max([int(b["id"][1:]) for b in self.data["blocks"] if b["id"][1:].isdigit()], default=0)
        self.data["blocks"].append({"id": f"b{n}", "kind": kind, "name": name, "set": settings, "at": [60 + 300 * ((n - 1) % 4), 60 + 220 * ((n - 1) // 4)]})
        return f"b{n}"

    def join(self, sender: str, listener: str, out: str = "", into: str = "", **settings: Any) -> "Flow":
        """A wire from one block to another. Without names, it takes the first output and the first input that fit."""
        steps, _, _ = self._runner._steps(self.data)
        for id in (sender, listener):
            if id not in steps:
                raise FlowError(f"There is no block '{id}'.")
            if steps[id].bad:
                raise FlowError(f"{steps[id].name}: {steps[id].bad}")
        outs, ins = steps[sender].outs, steps[listener].ins
        if steps[sender].kind.key == "recording" and not outs:
            outs = [type("Port", (), {"key": out or "spikes", "takes": ("signal", "spikes", "table")})()]
        pairs = [(o.key, i.key) for o in outs for i in ins if (not out or o.key == out) and (not into or i.key.strip() == into) and set(o.takes) & set(i.takes)]
        if not pairs:
            raise FlowError(f"Nothing of {steps[sender].name} fits into {steps[listener].name}.")
        self.data["wires"].append({"from": [sender, pairs[0][0]], "to": [listener, pairs[0][1]], "set": settings})
        return self

    def run(self, tell: Any = None) -> Dict[str, Outcome]:
        """Run it and get what every block gave, by its id. The first block that cannot do its work stops it."""
        failed: List[Dict[str, Any]] = []

        def hear(news: Dict[str, Any]) -> None:
            if news["state"] == "failed":
                failed.append(news)
            if tell:
                tell(news)

        done = self._runner.run(self.data, hear)
        if failed:
            names = {b["id"]: b.get("name") or b["kind"] for b in self.data["blocks"]}
            raise FlowError(f"{names.get(failed[0]['block'], 'A block')}: {failed[0]['text']}", failed[0].get("line", 0))
        return done

    def save(self, file: Union[str, Path]) -> Path:
        path = Path(file).expanduser()
        path = path if path.suffix else path.with_suffix(".flow")
        path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return path
