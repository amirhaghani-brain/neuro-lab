"""A neuron or a network as a script for NEURON, with its own mechanism file inside.

Each model becomes a point process that carries its own voltage, so the equations stay what they
are. NEURON's variable time step (CVODE) finds the moment of a spike by itself.
"""

from __future__ import annotations

import ast
from typing import Any, Dict, Mapping, Optional

from ..language.formula import Formula, needed
from .plain import BUSY, Plan, _Kind, _Plain, number, slug, words
from .scripts import closing, describe, is_deaf, refuse, title, tools
from .tongues import ATOM, POWER, SIGN, Tongue

OWN = BUSY | set("v t dt area diam L Ra cm nseg i e_ on w r flag push free vm celsius secondorder usetable exprelr".split())


class _Nmodl(Tongue):
    """Arithmetic in NMODL's spelling."""

    calls = {"abs": "fabs", "min": "lesser", "max": "larger"}

    def __init__(self) -> None:
        super().__init__("")

    def variable(self, name: str) -> str:
        return name

    def constant(self, value: object) -> str:
        return number(float(value)) if isinstance(value, (int, float)) else str(value)

    def power(self, base: ast.expr, exponent: ast.expr):  # type: ignore[no-untyped-def]
        if isinstance(base, ast.Name) and isinstance(exponent, ast.Constant) and exponent.value in (2.0, 3.0, 4.0):
            return super().power(base, exponent)
        return f"{self.at(base, ATOM)}^{self.at(exponent, ATOM)}", POWER

    def choice(self, node: ast.IfExp):  # type: ignore[no-untyped-def]
        return f"pick({self.say(node.test)}, {self.say(node.body)}, {self.say(node.orelse)})", ATOM

    def expr(self, node: ast.expr):  # type: ignore[no-untyped-def]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return f"!({self.say(node.operand)})", SIGN
        if isinstance(node, ast.Name):
            return node.id, ATOM
        return super().expr(node)


SPEAK = _Nmodl()


def _say(formula: Formula, names: Mapping[str, str]) -> str:
    return SPEAK.say(_Plain(names).visit(formula.tree))


def names_for(kind: _Kind, own: set) -> Dict[str, str]:
    """What the quantities of a model are called, so that nothing meets a word of the simulator."""
    cell = kind.cell
    out: Dict[str, str] = {}
    for name in [*cell.states, *[p.name for p in cell.params], *[h for h, _ in cell.definition.equations.helpers]]:
        plain = "".join(ch if ch.isascii() else f"u{ord(ch):x}" for ch in name)
        while plain in own or plain in out.values():
            plain += "x"
        out[name] = "vm" if name == "v" else "I" if name == "I" else plain
    return out


def _mechanism(kind: _Kind, name: str, names: Mapping[str, str], plan: Plan) -> str:
    cell, d = kind.cell, kind.cell.definition
    rates = [f for _, f in d.equations.rates]
    texts = " ".join(f.text for f in [*rates, *[f for _, f in d.equations.helpers], *[f for _, f in d.reset], *[f for f in (d.level, d.refractory) if f]])
    receptors = plan.receptors
    params = [p for p in cell.params if p.name != "I"]
    out = [f"TITLE {words(cell.name, 60)}", f": {words(cell.reference or 'Written by NeuroLab')}", "", "NEURON {", f"    POINT_PROCESS {name}"]
    out += [f"    RANGE {', '.join(['I', 'push', *[names[p.name] for p in params]])}", "}", "", "PARAMETER {", "    I = 0  : the current that is always there", "    push = 0  : and what comes from an electrode"]
    out += [f"    {names[p.name]} = {number(float(p.default))}" + (f"  : {words(p.help, 70)}" if p.help else "") for p in params]
    states = [names[s] for s in cell.states]
    held, terms, flows, more = [], ["I", "push"], [], []
    capped = cell.resets and d.level is not None and ("exp" in texts or "**" in texts or "^" in texts)
    deaf = d.refractory is not None and is_deaf(kind, plan)
    v = "vcap" if capped else "vm"
    for n, r in enumerate(receptors):
        if r["kind"] == "kick":
            continue
        held.append(f"s{n}")
        level = f"s{n}"
        more.append(f"    s{n}' = -s{n}/{number(r['decay'])}")
        if r["rise"]:
            held.append(f"f{n}")
            more.append(f"    f{n}' = -f{n}/{number(r['rise'])}")
            level = f"(s{n} - f{n})*{number(_peak(r['decay'], r['rise']))}"
        if r["kind"] == "conductance":
            block = f"/(1 + {number(r['magnesium'] / 3.57)}*exp(-0.062*vm))" if r["magnesium"] else ""
            level = f"{level}{block}*({number(r['reversal'])} - vm)"
        terms.append(level)
        flows.append(n)
    start = [f"    {names[s]} = {names[s]}_0" for s in cell.states]
    out[5] = out[5].replace("RANGE ", "RANGE " + ", ".join(f"{s}_0" for s in states) + ", ")
    out += [f"    {s}_0 = 0  : where {s} starts" for s in states]
    out += ["}", "", "ASSIGNED {", "    free  : 1 while the voltage is free to move, 0 in the pause after a spike", "}", "", "STATE {", "    " + " ".join([*states, *held]), "}", "",
            "INITIAL {", *start, *[f"    {s} = 0" for s in held], "    free = 1", *(["    net_send(0, 1)"] if d.level is not None else []), "}", "",
            "BREAKPOINT {", "    SOLVE states METHOD derivimplicit", "}", ""]
    using = {**names, "v": v, "I": "Itot"}
    helpers = needed(rates, d.equations.helpers)
    local = ["Itot", *(["vcap"] if capped else []), *[names[h] for h, _ in helpers]]
    out += ["DERIVATIVE states {", f"    LOCAL {', '.join(local)}", f"    Itot = {' + '.join(terms)}"]
    if capped:
        assert d.level is not None
        out += [f"    {names[h]} = {_say(f, names)}" for h, f in needed([d.level], d.equations.helpers)]
        out.append(f"    vcap = lesser(vm, {_say(d.level, names)})")
    out += [f"    {names[h]} = {_say(f, using)}" for h, f in helpers]
    out += [f"    {names[s]}' = " + (f"free*({_say(f, using)})" if s == "v" and d.refractory is not None else _say(f, using)) for s, f in d.equations.rates]
    out += [*more, "}", ""]
    # Events
    body = ["NET_RECEIVE(weight, receptor) {", "    INITIAL { receptor = receptor }  : without this line NEURON sets it to 0", "    if (flag == 0) {  : a spike arrives"]
    for n, r in enumerate(receptors):
        body.append(f"        if (receptor == {n}) {{")
        if r["kind"] == "kick":
            body.append(f"            {'if (free == 1) { vm = vm + weight }' if d.refractory is not None else 'vm = vm + weight'}")
        else:
            lines = [f"            s{n} = s{n} + weight", *([f"            f{n} = f{n} + weight"] if r["rise"] else [])]
            body += ["            if (free == 1) {  : what arrives in the pause is lost", *["    " + x for x in lines], "            }"] if deaf else lines
        body.append("        }")
    body.append("    }")
    if d.level is not None:
        extra = needed([d.level], d.equations.helpers)
        if extra:
            raise ValueError(f"The threshold of {cell.name} uses a quantity that is worked out from others, which a NEURON event cannot do.")
        body += ["    if (flag == 1) {", f"        WATCH (vm > {_say(d.level, names)}) 2", "    }", "    if (flag == 2) {  : it fires", "        net_event(t)"]
        for n_, f in d.reset:
            if needed([f], d.equations.helpers):
                raise ValueError(f"The reset of {cell.name} uses a quantity that is worked out from others, which a NEURON event cannot do.")
            body.append(f"        {names[n_]} = {_say(f, names)}")
        if d.refractory is not None:
            body += [f"        if ({_say(d.refractory, names)} > 0) {{", "            free = 0", *([f"            {x} = 0" for x in held] if deaf else []), f"            net_send({_say(d.refractory, names)}, 3)", "        }"]
        body.append("    }")
        if d.refractory is not None:
            body += ["    if (flag == 3) {", "        free = 1", "    }"]
    body.append("}")
    out += body
    whole = "\n".join(out)
    small = {"lesser(": "FUNCTION lesser(a, b) { if (a < b) { lesser = a } else { lesser = b } }", "larger(": "FUNCTION larger(a, b) { if (a > b) { larger = a } else { larger = b } }",
             "pick(": "FUNCTION pick(yes, a, b) { if (yes) { pick = a } else { pick = b } }",
             "exprel(": "FUNCTION exprel(x) { if (fabs(x) < 1e-5) { exprel = 1 + x/2 } else { exprel = (exp(x) - 1)/x } }"}
    out += ["", *[text for mark, text in small.items() if mark in whole]]
    return "\n".join(out).rstrip() + "\n"


def _peak(decay: float, rise: float) -> float:
    from .to_brian import _peak as peak

    return peak(decay, rise)


def write_neuron(plan: Plan, answer: Optional[Mapping[str, Any]] = None) -> str:
    refuse(plan, "NEURON")
    names = [names_for(k, OWN) for k in plan.kinds]
    models = [f"NL{n}{slug(k.cell.id).replace('-', '')}"[:24] for n, k in enumerate(plan.kinds)]
    out = title(plan, "NEURON", ["Needs: pip install neuron, and a C compiler for the mechanism. Run it with python3."])
    out += ["import pathlib", "import subprocess", "import numpy as np", "from neuron import h, load_mechanisms", "", f"DURATION = {number(plan.duration)}", f"DT = {number(plan.dt)}  # delays are rounded to this",
            f"rng = np.random.default_rng({plan.seed})", "", "# The equations, in NEURON's own language", "mechanisms = {"]
    for kind, model, own in zip(plan.kinds, models, names):
        out += [f'    "{model}": """', _mechanism(kind, model, own, plan).rstrip().replace("\\", "/"), '""",']
    out += ["}", "", *describe(plan, names), "", *tools(plan), "", "# Compile the mechanisms next to this file", f'home = pathlib.Path(__file__).resolve().parent / "{slug(plan.name)}-neuron"',
            "home.mkdir(exist_ok=True)", "for name, text in mechanisms.items():", '    (home / f"{name}.mod").write_text(text.strip() + "\\n")',
            'done = subprocess.run(["nrnivmodl"], cwd=home, capture_output=True, text=True)', "if done.returncode:", "    raise SystemExit(done.stdout[-3000:] + done.stderr[-3000:])",
            "load_mechanisms(str(home))", 'h.load_file("stdrun.hoc")', "",
            "# The neurons: each one is a point process with its own voltage. The compartment around it does nothing", "holder = h.Section(name=\"holder\")", f"models = {[m for m in models]!r}",
            "cells, kept = {}, []", "for name, group in groups.items():", "    each = values(group)", "    cells[name] = []", '    for n in range(group["count"]):',
            '        cell = getattr(h, models[group["model"]])(holder(0.5))', "        for key, value in each.items():", '            at = key + "_0" if key in group["start"] else key',
            "            setattr(cell, at, float(value[n]))", '        cell.vm_0 += group.get("scatter", 0.0) * rng.random()', "        cells[name].append(cell)", ""]
    if plan.pushes or plan.shaped is not None:
        out += ["# Currents. Two values at one moment make a step", "everyone = [cell for group in cells.values() for cell in group]", "drive = {}", "for row in pushes:", "    time, level = course(row)",
                '    for first, last in row["to"]:', "        for n in range(first, last):", '            drive.setdefault(n, []).append((time, level * row.get("current", 1.0)))',
                "for n, rows in drive.items():", "    time = np.unique(np.concatenate([[0.0, DURATION], *[r[0] for r in rows]]))",
                "    level = sum(np.where(time >= r[0][0], r[1][np.maximum(np.searchsorted(r[0], time, side='right') - 1, 0)], 0.0) for r in rows)"]
        if plan.shaped is not None:
            out += ["    level = level * everyone[n].I  # the neuron's own current follows this course", "    everyone[n].I = 0.0"]
        out += ["    times, levels = h.Vector(np.repeat(time, 2)[1:]), h.Vector(np.repeat(level, 2)[:-1])", "    levels.play(everyone[n]._ref_push, times, True)", "    kept += [times, levels]", ""]
    if plan.inputs or plan.rain:
        out += ["# Spikes from outside are put into the queue one by one", "queue = []", ""]
    if plan.inputs:
        out += ["trains = {name: moments(row, row[\"count\"]) for name, row in senders.items()}", ""]
    if plan.ways:
        out += ["for row in connections:", '    listeners = cells[row["to"]]', '    inside = row["from"] in cells', f'    many = len(cells[row["from"]]) if inside else {"senders[row[\"from\"]][\"count\"]" if plan.inputs else "0"}',
                '    for i, j, weight, delay in zip(*wire(row, many, len(listeners), row["from"] == row["to"])):', "        if inside:",
                '            wire_ = h.NetCon(cells[row["from"]][i], listeners[j], 0, delay, weight)', '            wire_.weight[1] = row["receptor"]']
        if plan.inputs:
            out += ["        else:", "            wire_ = h.NetCon(None, listeners[j], 0, 0, weight)", '            wire_.weight[1] = row["receptor"]', '            queue += [(wire_, float(t + delay)) for t in trains[row["from"]][i]]']
        out += ["        kept.append(wire_)", ""]
    if plan.rain:
        some = any(row.get("only") for row, _, _ in plan.rain)
        out += ["for row in rain:", '    group = [cells[row["to"]][n] for n in row["only"]] if "only" in row else cells[row["to"]]' if some else '    group = cells[row["to"]]',
                "    for cell, train in zip(group, moments(row, len(group))):", '        wire_ = h.NetCon(None, cell, 0, 0, row["weight"])', '        wire_.weight[1] = row["receptor"]',
                "        kept.append(wire_)", "        queue += [(wire_, float(t)) for t in train]", ""]
    if plan.inputs or plan.rain:
        out += ["def fill_queue():", "    for wire_, t in queue:", "        wire_.event(t)", "", "", "kept.append(h.FInitializeHandler(1, fill_queue))", ""]
    out += ["# Listen, and run with a variable time step", "ears = {name: [h.Vector() for _ in group] for name, group in cells.items()}", "for name, group in cells.items():", "    for cell, ear in zip(group, ears[name]):",
            "        wire_ = h.NetCon(cell, None)", "        wire_.record(ear)", "        kept.append(wire_)", "voltage, clock = h.Vector(), h.Vector()", "voltage.record(next(iter(cells.values()))[0]._ref_vm)",
            "clock.record(h._ref_t)", "solver = h.CVode()", "solver.active(True)", "solver.atol(1e-5)", "solver.maxstep(0.25)", "solver.condition_order(2)  # find the moment of a spike between two steps", "h.finitialize()", "h.continuerun(DURATION)", "fired = {name: [np.array(x) for x in group] for name, group in ears.items()}"]
    out += closing(plan, "NEURON", answer or {})
    return "\n".join(out) + "\n"
