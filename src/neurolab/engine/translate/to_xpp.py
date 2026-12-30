"""One neuron as a file for XPPAUT, the program for phase planes and bifurcations.

XPPAUT knows equations and events, but no delays between neurons, so a network cannot go there.
Its names are not longer than nine letters and do not tell capitals from small letters.
"""

from __future__ import annotations

import ast
import re
from typing import Dict, List, Mapping

import numpy as np

from ..language.formula import Formula, needed
from .plain import Plan, _Plain, number, words
from .tongues import COMPARE, Tongue

OWN = {"t", "pi", "dt", "x", "sin", "cos", "tan", "atan", "atan2", "sinh", "cosh", "tanh", "exp", "delay", "ln", "log", "log10", "abs", "max", "min", "heav", "flr", "mod",
       "sign", "del_shft", "shift", "ceil", "ran", "normal", "if", "then", "else", "besselj", "bessely", "erf", "erfc", "hom_bcs", "int", "sum", "of", "done", "par", "init",
       "aux", "global", "number", "wiener", "table", "markov", "bdry", "only", "options", "param", "p", "i", "arg1", "arg2", "asin", "acos", "sqrt", "not", "poisson", "lgamma",
       "hold", "on", "last", "push"}


class _Words(Tongue):
    """Arithmetic in XPPAUT's spelling."""

    both, either = "&", "|"

    def __init__(self) -> None:
        super().__init__("")

    def variable(self, name: str) -> str:
        return name

    def constant(self, value: object) -> str:
        return number(float(value)) if isinstance(value, (int, float)) else str(value)

    def power(self, base: ast.expr, exponent: ast.expr):  # type: ignore[no-untyped-def]
        return f"({self.say(base)})^({self.say(exponent)})", 9

    def choice(self, node: ast.IfExp):  # type: ignore[no-untyped-def]
        return f"(if({self.say(node.test)})then({self.say(node.body)})else({self.say(node.orelse)}))", 10

    def expr(self, node: ast.expr):  # type: ignore[no-untyped-def]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return f"not({self.say(node.operand)})", 10
        if isinstance(node, ast.BoolOp):
            sign = self.both if isinstance(node.op, ast.And) else self.either
            return sign.join(f"({self.say(v)})" for v in node.values), COMPARE
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            args = [self.say(a) for a in node.args]
            name = {"floor": "flr", "log": "ln", "exprel": "exprel"}.get(node.func.id, node.func.id)
            return f"{name}({','.join(args)})", 10
        text, level = super().expr(node)
        return (f"({text})", 10) if text.startswith("-") else (text, level)


def write_xpp(plan: Plan) -> str:
    """The neuron of a plan as an .ode file."""
    if plan.neurons != 1 or plan.ways or plan.rain or plan.inputs:
        raise ValueError("XPPAUT has no connections between neurons, so only a single neuron can go there. Choose one neuron, or another language for the network.")
    kind, group = plan.kinds[0], plan.groups[0]
    cell, d = kind.cell, kind.cell.definition
    if group.noise:
        raise ValueError("This neuron gets random input. Export a run without noise for XPPAUT.")
    names: Dict[str, str] = {}

    def fresh(name: str) -> str:
        plain = re.sub(r"[^a-z0-9_]", "", name.lower())[:8].strip("_") or "q"
        out, n = plain, 1
        while out in OWN or out in names.values():
            n += 1
            out = f"{plain[:7]}{n}"
        return out

    for s in ["v", *[s for s in cell.states if s != "v"], *[p.name for p in cell.params if p.name != "I"], *[h for h, _ in d.equations.helpers]]:
        names[s] = fresh(s)
    names["I"] = "itot"
    speak = _Words()

    def say(formula: Formula, using: Mapping[str, str] = names) -> str:
        return speak.say(_Plain(using).visit(formula.tree))

    params = {k: float(v) for k, v in group.params.items()}
    start = cell.init({k: np.array([v]) for k, v in params.items()}, 1)
    formulas = [f for _, f in d.equations.rates]
    used = kind.used([*formulas, *[f for f in (d.level, d.rearm, d.refractory) if f], *[f for _, f in d.reset]])
    out: List[str] = [f"# {words(plan.name)}: {words(cell.name)}" + (f". {words(cell.reference)}" if cell.reference else ""),
                      "# Written by NeuroLab. Times are in ms and voltages in mV.", "# Open it with: xppaut FILE, then Initialconds, Go. For the phase plane: Viewaxes, 2D.", ""]
    changed = [f"{new} is {old}" for old, new in names.items() if new != old and old != "I"]
    if changed:
        out += [f"# XPPAUT needs short names in small letters: {', '.join(changed)}"[:900], ""]
    for p in cell.params:
        if p.name in used and p.name != "I":
            out.append(f"par {names[p.name]}={number(params[p.name])}")
    # The current
    lines, terms = [], []
    if plan.shaped is not None:
        rows = [{"current": params["I"], **{k: getattr(plan.shaped, k) for k in ("shape", "start", "stop", "frequency", "width")}}]
    else:
        rows = [row for _, row, _ in plan.pushes]
        if params["I"]:
            out.append(f"par steady={number(params['I'])}")
            terms.append("steady")
    for n, row in enumerate(rows, 1):
        mark = "" if len(rows) == 1 else str(n)
        stop = plan.duration if row["stop"] is None else float(row["stop"])
        out.append(f"par amp{mark}={number(row['current'])}, ton{mark}={number(row['start'])}, toff{mark}={number(stop)}")
        since = f"(t-ton{mark})"
        level = {"ramp": f"*{since}/(toff{mark}-ton{mark})", "sine": f"*(0.5-0.5*cos(2*pi*{number(row['frequency'])}*{since}/1000))",
                 "pulses": f"*heav({number(row['width'])}-mod({since},{number(1000.0 / max(row['frequency'], 1e-9))}))"}.get(row["shape"], "")
        lines.append(f"drive{mark}=amp{mark}*heav({since})*heav(toff{mark}-t){level}")
        terms.append(f"drive{mark}")
    out += ["", "# The current", *lines, f"itot={'+'.join(terms) or '0'}", ""]
    if any("exprel(" in f.text for f in [*formulas, *[f for _, f in d.equations.helpers]]):
        out += ["exprel(y)=if(abs(y)<1e-5)then(1+y/2)else((exp(y)-1)/y)", ""]
    if cell.states != ("v",) or d.equations.helpers:
        out.append("# The equations")
    line = say(d.level) if d.level is not None else ""
    top = "min(v," + line + ")" if cell.resets and "exp" in " ".join(f.text for f in formulas) and not d.level.names & {*cell.states, *[h for h, _ in d.equations.helpers]} else ""  # type: ignore[union-attr]
    using = {**names, "v": "vcap"} if top else names
    if top:
        out.append(f"vcap={top}")
    for n, f in needed(formulas, d.equations.helpers):
        out.append(f"{names[n]}={say(f, using)}")
    for s, f in d.equations.rates:
        rate = say(f, using)
        out.append(f"{names[s]}'=" + (f"if(t<hold)then(0)else({rate})" if s == "v" and d.refractory is not None else rate))
    if d.refractory is not None:
        out.append("hold'=0")
    if cell.resets and d.level is not None:
        steps, now = [], dict(names)
        for n, f in d.reset:
            wanted = needed([f], d.equations.helpers)
            if wanted:
                raise ValueError("The reset of this neuron uses a quantity that is worked out from others, which an XPPAUT event cannot do.")
            steps.append(f"{names[n]}={say(f, now)}")
        if d.refractory is not None:
            steps.append(f"hold=t+{say(d.refractory)}")
        out += ["", "# The spike and its reset", f"global 1 v-({line}) {{{';'.join(steps)}}}"]
    elif line:
        out += ["", f"# NeuroLab counts a spike when v rises through {line}"]
    out += ["", *[f"init {names[s]}={number(float(start[s][0]))}" for s in cell.states]]
    if d.refractory is not None:
        out.append("init hold=-1")
    low, high = cell.v_range
    step = min(plan.dt, 0.05)
    out += ["", f"@ total={number(plan.duration)}, dt={number(step)}, meth=rungekutta, maxstor={int(plan.duration / step) + 100}, bounds=1000000",
            f"@ xlo=0, xhi={number(plan.duration)}, ylo={number(low)}, yhi={number(high)}, xp=t, yp=v", "done"]
    return "\n".join(out) + "\n"
