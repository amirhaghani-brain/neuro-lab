"""How right is NeuroLab? Numbers with a known right answer, calculated again on this computer.

====================  ==================================================================
``exact.py``          problems that somebody solved on paper, so the right answer is certain
``published.py``      numbers printed in papers: squid axons, networks, a worm and a fly
``simulators.py``     what NEURON and NEST answer to the same question
====================  ==================================================================

A check calculates and hands back rows: what NeuroLab got, what is right, and how far off it may be.
The allowed distance was chosen before the run, from how exact the method can be.
"""

from .checks import CHECKS, GROUPS, Check, Outcome, Row, choose, report, run

__all__ = ["CHECKS", "GROUPS", "Check", "Outcome", "Row", "choose", "report", "run"]
