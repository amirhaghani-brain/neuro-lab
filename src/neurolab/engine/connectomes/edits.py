"""Change a wiring diagram with short sentences.

    keep class=motor                       only these neurons
    remove AVAL, AVAR                      without them
    around MN9, 2 steps, from, at least 5  the circuit around some neurons (to, from or both)
    strong 5                               only connections of 5 synapses or more
    AVAL -> AVBL = 20                      set a connection. Zero takes it out
    AVAL -> class=motor * 0.5              make connections stronger or weaker
    AVAL -- AVBL = 3                       gap junctions
    add N1 class=motor                     a new neuron
    N1 holds back                          or: excites, unknown
    call taste = sugar-shiu, MN9           a name for some neurons
    scramble 1                             the same neurons, joined at random

The window, the command line and Python all use these, so an edit reads the same everywhere.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Tuple

from .diagram import CHEMICAL, ELECTRICAL, Connectome

NUMBER = r"(\d+(?:\.\d+)?(?:e[+-]?\d+)?)"


def _keep(c: Connectome, m: "re.Match[str]") -> Connectome:
    return c.keep(m[1])


def _around(c: Connectome, m: "re.Match[str]") -> Connectome:
    who, rest = m[1], ""
    # What follows the neurons is about the cut: "2 steps", "from", "at least 5", "at most 400".
    words = [w.strip() for w in m[1].split(",")]
    said = re.compile(rf"(?:{NUMBER}\s+steps?|to|from|both|at least\s+{NUMBER}|at most\s+{NUMBER})", re.I)
    those = [w for w in words if not said.fullmatch(w)]
    rest = ", ".join(w for w in words if said.fullmatch(w))
    who = ", ".join(those)

    def find(rule: str, otherwise: float) -> float:
        got = re.search(rule, rest, re.I)
        return float(got[1]) if got else otherwise

    way = next((w for w in ("to", "from", "both") if re.search(rf"\b{w}\b", rest, re.I)), "both")
    return c.around(who, int(find(rf"{NUMBER}\s+step", 1)), way, find(rf"at least\s+{NUMBER}", 1), int(find(rf"at most\s+{NUMBER}", 0)))


def _add(c: Connectome, m: "re.Match[str]") -> Connectome:
    labels = dict(re.findall(r'([A-Za-z]\w*)=("[^"]*"|\S+)', m[2] or ""))
    odd = [k for k in labels if k not in c.labels or k == "name"]
    if odd:
        raise ValueError(f"the neurons of {c.name} have no '{odd[0]}'. They have: {', '.join(k for k in c.labels if k != 'name')}")
    return c.add(m[1], **{k: v.strip('"') for k, v in labels.items()})


RULES: Tuple[Tuple[str, Callable[[Connectome, "re.Match[str]"], Connectome]], ...] = (
    (r"keep\s+(.+)", _keep),
    (r"(?:remove|without)\s+(.+)", lambda c, m: c.without(m[1])),
    (r"around\s+(.+)", _around),
    (rf"strong\s+{NUMBER}", lambda c, m: c.strong(float(m[1]))),
    (r"scramble(?:\s+(\d{1,9}))?", lambda c, m: c.scrambled(int(m[1] or 1))),
    (r"call\s+([\w-]+)\s*=\s*(.+)", lambda c, m: c.called(m[1], m[2])),
    (r'add\s+([\w.+-]+)((?:\s+[A-Za-z]\w*=(?:"[^"]*"|\S+))*)', _add),
    (rf"(.+?)\s*->\s*(.+?)\s*(?:\*|x\s)\s*{NUMBER}", lambda c, m: c.scaled(m[1], m[2], float(m[3]))),
    (rf"(.+?)\s*->\s*(.+?)\s*=\s*{NUMBER}", lambda c, m: c.join(m[1], m[2], float(m[3]), CHEMICAL)),
    (rf"(.+?)\s*--\s*(.+?)\s*=\s*{NUMBER}", lambda c, m: c.join(m[1], m[2], float(m[3]), ELECTRICAL)),
    (r"(.+?)\s+(excites?|holds? back|unknown)", lambda c, m: c.signed(m[1], {"e": 1, "h": -1, "u": 0}[m[2][0].lower()])),
)
SENTENCES: Dict[str, str] = {
    "keep class=motor": "only these neurons",
    "remove AVAL, AVAR": "without them",
    "around MN9, 2 steps, from, at least 5": "the circuit around some neurons",
    "strong 5": "only connections of 5 or more",
    "AVAL -> AVBL = 20": "set a connection; 0 takes it out",
    "AVAL -> class=motor * 0.5": "make connections stronger or weaker",
    "AVAL -- AVBL = 3": "set gap junctions",
    "add N1 class=motor": "a new neuron",
    "N1 holds back": "or: excites, unknown",
    "call taste = sugar-shiu, MN9": "a name for some neurons",
    "scramble 1": "the same neurons, joined at random",
}


def change(c: Connectome, *sentences: str) -> Connectome:
    """Apply edits in the order they are given. The diagram itself stays as it is; you get a new one."""
    for sentence in sentences:
        for text in filter(None, (s.strip() for s in re.split(r"[;\n]", sentence))):
            for rule, do in RULES:
                m = re.fullmatch(rule, text, re.I)
                if m:
                    c = do(c, m)
                    break
            else:
                raise ValueError(f"I do not understand '{text}'. An edit reads like one of these:\n  " + "\n  ".join(f"{k:<40}{v}" for k, v in SENTENCES.items()))
    return c


def listed() -> List[Tuple[str, str]]:
    return list(SENTENCES.items())


__all__ = ["SENTENCES", "change", "listed"]
