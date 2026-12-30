"""Choosing, running and reporting the checks."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field, replace
from typing import Dict, Iterator, List, Sequence, Tuple

from ..analysis import panels
from ..recording import Recording
from . import exact, published, simulators
from .rows import Check, Row

GROUPS: Dict[str, Tuple[str, str]] = {
    "exact": ("Solved on paper", "Problems with a certain answer. What is left over is the error of the calculation alone."),
    "papers": ("Printed in papers", "Other people's results, some of them more than seventy years old. Here the model itself has to be the same, too."),
    "simulators": ("Other simulators", "NEURON and NEST answered the same questions with their own neurons and very small steps. Small errors add up along a run, so the last spike is the hardest one."),
}
CHECKS: Tuple[Check, ...] = tuple(replace(c, group=group) for group, module in (("exact", exact), ("papers", published), ("simulators", simulators)) for c in module.CHECKS)


@dataclass
class Outcome:
    """What a check found."""

    check: Check
    rows: List[Row] = field(default_factory=list)
    trouble: str = ""                    # why it could not finish
    missing: bool = False                # it needs a wiring diagram that is not on this computer
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.trouble and all(r.ok for r in self.rows)

    @property
    def said(self) -> str:
        """The finding in a few words."""
        if self.missing:
            return f"left out. It needs: lab connectome get {self.check.needs}"
        if self.trouble:
            return self.trouble
        wrong = [r for r in self.rows if not r.ok]
        if wrong:
            return "; ".join(f"{r.what}: {written(r.got, r.unit)}, but should be {should(r)}" for r in wrong)
        if len(self.rows) == 1:
            row = self.rows[0]
            return f"{written(row.got, row.unit)}, should be {should(row)}" + ("" if isinstance(row.right, tuple) else f", off by {share(row.off).replace('<', 'less than')}")
        furthest = max(r.off for r in self.rows)
        return f"{len(self.rows)} numbers agree" + (f", off by {'at most ' if furthest >= 1e-6 else ''}{share(furthest).replace('<', 'less than')}" if furthest else " exactly")


def choose(names: Sequence[str] = ()) -> List[Check]:
    """Checks by their names, or the names of their groups. All of them without a name."""
    if not names:
        return list(CHECKS)
    out = []
    for name in names:
        found = [c for c in CHECKS if name.lower() in (c.key, c.group)]
        if not found:
            raise LookupError(f"There is no check called '{name}'. The groups are {', '.join(GROUPS)}, and `lab accuracy --list` shows every name.")
        out += [c for c in found if c not in out]
    return out


def _here(name: str) -> bool:
    from ..connectomes.sources import find

    return find(name).here


def run(checks: Sequence[Check]) -> Iterator[Outcome]:
    """Work through the checks. Each answer comes as soon as it is there."""
    for c in checks:
        if c.needs and not _here(c.needs):
            yield Outcome(c, missing=True)
            continue
        start = time.perf_counter()
        try:
            yield Outcome(c, c.work(), seconds=time.perf_counter() - start)
        except Exception as error:  # noqa: BLE001 - a crash is a failed check, not the end of the report
            yield Outcome(c, trouble=f"stopped with an error: {error}", seconds=time.perf_counter() - start)


def written(value: float, unit: str = "") -> str:
    if not math.isfinite(value):
        return "nothing"
    text = f"{value:,.0f}" if float(value).is_integer() and abs(value) >= 1000 else f"{value:.5g}"
    return f"{text} {unit}" if unit and unit != "%" else text + unit


def should(row: Row) -> str:
    if isinstance(row.right, tuple):
        low, high = row.right
        return f"{low:g} to {written(high, row.unit)}"
    return written(row.right, row.unit)


def share(part: float) -> str:
    """A share as a percentage that never pretends to be zero."""
    percent = round(100 * part, 12)
    return "0" if not part else "< 0.0001%" if percent < 1e-4 else "0.0001%" if percent < 1.5e-4 else "over 1,000%" if percent > 1000 else f"{percent:.2g}%"


def report(outcomes: Sequence[Outcome], names: Sequence[str] = ()) -> Recording:
    """All findings as one page."""
    done = [o for o in outcomes if not o.missing]
    rows = [r for o in done for r in o.rows]
    good, broken = sum(r.ok for r in rows), [o for o in done if o.trouble]
    wrong = [o for o in done if o.rows and not o.ok]
    left = [o for o in outcomes if o.missing]
    told = [f"All {good} numbers are as close to the right answer as they have to be." if good == len(rows) and not broken else f"{good} of {len(rows)} numbers are as close to the right answer as they have to be."]
    told += [f"{o.check.title}: {o.said}." for o in (*wrong, *broken)]
    if left:
        needs = list(dict.fromkeys(o.check.needs for o in left))
        told.append(f"{len(left)} {'check was' if len(left) == 1 else 'checks were'} left out, because {'its' if len(left) == 1 else 'their'} wiring diagram is not on this computer. Get it with: " + ", ".join(f"lab connectome get {n}" for n in needs))
    shown = []
    scored = [(o.check.title, min(r.digits for r in o.rows)) for o in done if o.rows and not all(isinstance(r.right, tuple) for r in o.rows)]
    if len(scored) > 1:
        shown.append(panels.bars("Digits that agree", [t for t, _ in scored], [round(d, 1) for _, d in scored], "digits",
                                 note="The least exact number of each check counts. 2 digits means off by a hundredth, 3 by a thousandth. Papers give their numbers with two to four digits, and a run with chance in it is never the same twice."))
    for group, (title, about) in GROUPS.items():
        mine = [o for o in done if o.check.group == group and o.rows]
        if mine:
            shown.append(panels.table(title, ["Check", "Number", "NeuroLab", "Should be", "Off by", "Allowed", "Result"], [
                ["" if k else o.check.title, r.what, written(r.got, r.unit), should(r), "in between" if isinstance(r.right, tuple) and r.ok else share(r.off),
                 "in between" if isinstance(r.right, tuple) else share(r.within), "agrees" if r.ok else "differs"] for o in mine for k, r in enumerate(o.rows)], note=about))
    shown.append(panels.table("Where the right answers come from", ["Check", "What is calculated", "Right answer"], [[o.check.title, o.check.asks, o.check.source] for o in outcomes]))
    rec = panels.analysis(
        "How right is NeuroLab?", told, shown, tool="accuracy", command=" ".join(["lab accuracy", *names]),
        key=[["Numbers that agree", f"{good} of {len(rows)}", ""], ["Checks", len(done), ""], *([["Left out", len(left), ""]] if left else []), ["Time", round(sum(o.seconds for o in done), 1), "s"]],
        notes=["The allowed distance belongs to each check and does not depend on the result. A model can be calculated without any error and still be a poor picture of a real neuron: these checks are about the calculation."],
        data={"checks": [{"name": o.check.key, "group": o.check.group, "ok": o.ok if not o.missing else None, "trouble": o.trouble, "source": o.check.source,
                          "numbers": [{"what": r.what, "got": r.got, "right": list(r.right) if isinstance(r.right, tuple) else r.right, "unit": r.unit, "off": r.off, "allowed": r.within, "ok": r.ok} for r in o.rows]} for o in outcomes]})
    return rec
