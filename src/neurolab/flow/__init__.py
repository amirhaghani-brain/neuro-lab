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
from typing import Any, Dict, List, Mapping, Optional, Union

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
            self.data.update(file)
        elif file is not None:
            try:
                self.data.update(json.loads(Path(file).expanduser().read_text(encoding="utf-8")))
            except json.JSONDecodeError as error:
                raise FlowError(f"{Path(file).name} is not a flow: line {error.lineno} cannot be read.") from None
        check(self.data)
        self._runner = Runner(workspace)

    def __repr__(self) -> str:
        return f"Flow of {len(self.data['blocks'])} blocks: " + ", ".join(b.get("name") or b["kind"] for b in self.data["blocks"][:8])

    def add(self, kind: str, name: str = "", **settings: Any) -> str:
        """Add a block and get its id. ``KINDS`` lists the kinds, and each knows its settings."""
        kinds = self._runner.kinds()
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
