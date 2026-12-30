"""One number with its right answer, and one check that makes such numbers."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple, Union

MOST_DIGITS = 12
FILE = Path(__file__).resolve().parents[2] / "data" / "references.json"


@lru_cache(maxsize=1)
def references() -> Dict[str, Any]:
    """What NEURON and NEST answered, written by ``tools/references.py``."""
    return dict(json.loads(FILE.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Row:
    """One number: what NeuroLab got, what is right, and how far off it may be.

    ``within`` is a share of the right answer, so 0.01 is one percent. Where ``right`` is a pair, every number between
    the two is right.
    """

    what: str
    got: float
    right: Union[float, Tuple[float, float]]
    unit: str = ""
    within: float = 0.01

    @property
    def off(self) -> float:
        """How far off, as a share of the right answer."""
        if isinstance(self.right, tuple):
            low, high = self.right
            return 0.0 if low <= self.got <= high else min(abs(self.got - low), abs(self.got - high)) / (high - low)
        if not math.isfinite(self.got):
            return math.inf
        return abs(self.got - self.right) / abs(self.right) if self.right else abs(self.got)

    @property
    def ok(self) -> bool:
        return self.off <= (0.0 if isinstance(self.right, tuple) else self.within)

    @property
    def digits(self) -> float:
        """How many digits agree: 2 when it is off by a hundredth, 3 by a thousandth."""
        return min(float(MOST_DIGITS), max(0.0, -math.log10(self.off))) if self.off > 0 else float(MOST_DIGITS)


@dataclass(frozen=True)
class Check:
    """One question with a known answer."""

    key: str
    title: str
    asks: str                                   # what is calculated, in a sentence
    source: str                                 # where the right answer comes from
    work: Callable[[], List[Row]]
    seconds: float = 1.0                        # about how long it takes
    needs: str = ""                             # a wiring diagram that has to be fetched first
    group: str = ""
