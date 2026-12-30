"""A neuron or a network as a script for NEST, with its equations inside as NESTML.

NEST moves every neuron in the same small steps and puts spikes on those steps, so a spike can come
out up to one step away from where NeuroLab has it.
"""

from __future__ import annotations

import ast
from typing import Any, List, Mapping, Optional

from ..language.formula import Formula, needed
from .plain import BUSY, Plan, _Kind, _Plain, number, slug, words
from .scripts import closing, describe, is_deaf, refuse, title, tools
from .to_neuron import _peak, names_for
from .tongues import ATOM, Tongue

OWN = BUSY | set("e t ms mV real integer boolean string void left push drive vm vcap Itot state equations parameters internals input output update function "
                 "onReceive onCondition inline kernel spike continuous model emit_spike steps resolution timestep integrate_odes get_weight inf".split())

HELPERS = {
    "pick(": ["    function pick(yes boolean, a real, b real) real:", "        if yes:", "            return a", "        return b"],
    "exprel(": ["    function exprel(x real) real:", "        if abs(x) < 1e-5:", "            return 1.0 + x / 2.0", "        return (exp(x) - 1.0) / x"],
}


class _Nestml(Tongue):
    calls = {"log": "ln"}
    both, either, negate = "and", "or", "not "

    def __init__(self) -> None:
        super().__init__("")

    def variable(self, name: str) -> str:
        return name

    def constant(self, value: object) -> str:
        return number(float(value)) if isinstance(value, (int, float)) else str(value)

    def choice(self, node: ast.IfExp):  # type: ignore[no-untyped-def]
        return f"pick({self.say(node.test)}, {self.say(node.body)}, {self.say(node.orelse)})", ATOM

    def expr(self, node: ast.expr):  # type: ignore[no-untyped-def]
        if isinstance(node, ast.Name):
            return node.id, ATOM
        return super().expr(node)


SPEAK = _Nestml()


def _say(formula: Formula, names: Mapping[str, str]) -> str:
    return SPEAK.say(_Plain(names).visit(formula.tree))


def _model(kind: _Kind, name: str, names: Mapping[str, str], plan: Plan) -> str:
    cell, d = kind.cell, kind.cell.definition
    rates = [f for _, f in d.equations.rates]
    if d.level is not None and needed([d.level, *[f for _, f in d.reset], *([d.refractory] if d.refractory else [])], d.equations.helpers):
        raise ValueError(f"The threshold or the reset of {cell.name} uses a quantity that is worked out from others, which I cannot write for NEST yet.")
    receptors, params = plan.receptors, [p for p in cell.params if p.name != "I"]
    texts = " ".join(f.text for f in [*rates, *[f for _, f in d.equations.helpers]])
    capped = cell.resets and d.level is not None and ("exp" in texts or "**" in texts or "^" in texts)
    v = "vcap" if capped else "vm"
    states = [names[s] for s in cell.states]
    held: List[str] = []
    deaf = d.refractory is not None and is_deaf(kind, plan)
    flows, terms = [], ["I", "push", "drive"]
    for n, r in enumerate(receptors):
        if r["kind"] == "kick":
            continue
        held.append(f"s{n}")
        flows.append(f"        s{n}' = -s{n} / {number(r['decay'])} / (1 ms)")
        level = f"s{n}"
        if r["rise"]:
            held.append(f"f{n}")
            flows.append(f"        f{n}' = -f{n} / {number(r['rise'])} / (1 ms)")
            level = f"(s{n} - f{n}) * {number(_peak(r['decay'], r['rise']))}"
        if r["kind"] == "conductance":
            block = f" / (1.0 + {number(r['magnesium'] / 3.57)} * exp(-0.062 * vm))" if r["magnesium"] else ""
            level = f"{level}{block} * ({number(r['reversal'])} - vm)"
        terms.append(level)
    out = [f"# {words(cell.name, 60)}", f"model {name}:", "    state:", *[f"        {s} real = 0.0" for s in [*states, *held]]]
    if d.refractory is not None:
        out.append("        left integer = 0  # steps until the voltage may move again")
    if d.level is not None and not cell.resets:
        out.append("        above integer = 1  # 1 until the voltage has come back under the threshold")
    out += ["", "    equations:", f"        inline Itot real = {' + '.join(terms)}"]
    using = {**names, "v": v, "I": "Itot"}
    if capped:
        assert d.level is not None
        out.append(f"        inline vcap real = min(vm, {_say(d.level, names)})  # above this it has fired")
    out += [f"        inline {names[h]} real = {_say(f, using)}" for h, f in needed(rates, d.equations.helpers)]
    out += [f"        {names[s]}' = ({_say(f, using)}) / (1 ms)" for s, f in d.equations.rates]
    out += [*flows, "", "    parameters:", "        I real = 0.0  # the current that is always there", "        push real = 0.0  # what an electrode adds from the first moment"]
    out += [f"        {names[p.name]} real = {number(float(p.default))}" + (f"  # {words(p.help, 70)}" if p.help else "") for p in params]
    out += ["", "    input:", *[f"        in{n} <- spike" for n in range(len(receptors))], "        drive real <- continuous", "", "    output:", "        spike", ""]
    for n, r in enumerate(receptors):
        out.append(f"    onReceive(in{n}):")
        if r["kind"] == "kick":
            out += ["        if left == 0:", f"            vm += get_weight(in{n}, t)"] if d.refractory is not None else [f"        vm += get_weight(in{n}, t)"]
        else:
            lines = [f"        s{n} += get_weight(in{n}, t)", *([f"        f{n} += get_weight(in{n}, t)"] if r["rise"] else [])]
            out += ["        if left == 0:  # what arrives in the pause is lost", *["    " + x for x in lines]] if deaf else lines
        out.append("")
    out.append("    update:")
    if d.level is not None and not cell.resets:
        out += [f"        if vm <= {_say(d.level, names)}:", "            above = 0"]
    if d.refractory is not None:
        rest = [*[names[s] for s in cell.states if s != "v"], *held]
        out += ["        if left > 0:", "            left -= 1", *([f"            integrate_odes({', '.join(rest)})"] if rest else []), "        else:", "            integrate_odes()"]
    else:
        out.append("        integrate_odes()")
    if d.level is not None:
        free = ("left == 0 and " if d.refractory is not None else "") + ("" if cell.resets else "above == 0 and ")
        out += ["", f"    onCondition({free}vm > {_say(d.level, names)}):"]
        out += [f"        {names[n]} = {_say(f, names)}" for n, f in d.reset]
        if not cell.resets:
            out.append("        above = 1")
        if d.refractory is not None:
            out.append(f"        left = steps(({_say(d.refractory, names)}) * 1 ms)")
        if deaf:
            out += ["        if left > 0:", *[f"            {x} = 0.0" for x in held]]
        out.append("        emit_spike()")
    whole = "\n".join(out)
    for mark, text in HELPERS.items():
        if mark in whole:
            out += ["", *text]
    return "\n".join(out)


def write_nest(plan: Plan, answer: Optional[Mapping[str, Any]] = None) -> str:
    refuse(plan, "NEST")
    names = [names_for(k, OWN) for k in plan.kinds]
    models = [f"nl{n}_{slug(k.cell.id).replace('-', '_')}"[:32] + "_neuron" for n, k in enumerate(plan.kinds)]
    out = title(plan, "NEST", ["Needs: NEST 3 and NESTML 8 or later (conda install -c conda-forge nest-simulator, then pip install nestml).",
                               "The first run compiles the equations, which takes about a minute."])
    out += ["import pathlib", "import numpy as np", "import nest", "from pynestml.frontend.pynestml_frontend import generate_nest_target", "", f"DURATION = {number(plan.duration)}",
            f"DT = {number(plan.dt)}  # every spike falls on one of these steps", f"rng = np.random.default_rng({plan.seed})", "", "# The equations, in NESTML", "equations = {"]
    for kind, model, own in zip(plan.kinds, models, names):
        out += [f'    "{model}": """', _model(kind, model, own, plan).replace("\\", "/"), '""",']
    module = "nl_" + slug(plan.name).replace("-", "_")[:30] + "_module"
    out += ["}", "", *describe(plan, names), "", *tools(plan), "", "# Compile the equations next to this file", f'home = pathlib.Path(__file__).resolve().parent / "{slug(plan.name)}-nest"',
            "home.mkdir(exist_ok=True)", "for name, text in equations.items():", '    (home / f"{name}.nestml").write_text(text.strip() + "\\n")',
            "nest.ResetKernel()", "nest.verbosity = nest.VerbosityLevel.ERROR if hasattr(nest, \"VerbosityLevel\") else \"M_ERROR\"",
            f'if generate_nest_target(input_path=str(home), target_path=str(home / "build"), install_path=str(home / "installed"), module_name="{module}", logging_level="ERROR"):', '    raise SystemExit("NESTML could not read the equations: see the messages above.")', f'nest.Install(str(next((home / "installed").rglob("{module}*")).with_suffix("")))', "nest.resolution = DT", "",
            "# The neurons", f"models = {models!r}", "cells = {}", "for name, group in groups.items():", "    each = values(group)",
            '    each["vm"] = each["vm"] + group.get("scatter", 0.0) * rng.random(group["count"])', '    cells[name] = nest.Create(models[group["model"]], group["count"], {key: list(map(float, x)) for key, x in each.items()})', "",
            "def ports(group):", '    """The numbers NEST gave to the receptors, in the order of the equations."""',
            '    known = nest.GetDefaults(models[group["model"]]).get("receptor_types", {"IN0": 0})', "    return [known[name] for name in sorted(known, key=lambda x: int(x[2:]))] if len(known) > 1 else [0]", ""]
    if plan.inputs or plan.rain:
        out += ["def on_steps(train):", '    """Moments on the steps of the simulation. A spike needs one step to arrive, so it leaves one step early."""',
                "    return list(np.maximum(np.round(np.asarray(train) / DT), 2) * DT - DT)", ""]
    if plan.pushes or plan.shaped is not None:
        out += ["# Currents from an electrode. The first value is set in the neuron, later changes come from a generator, one step early", "everyone = [cell for group in cells.values() for cell in group]", "drive = {}", "for row in pushes:",
                "    time, level = course(row)", '    for first, last in row["to"]:', "        for n in range(first, last):", '            drive.setdefault(n, []).append((time, level * row.get("current", 1.0)))',
                "for n, rows in drive.items():", "    time = np.unique(np.round(np.concatenate([[0.0], *[r[0] for r in rows]]) / DT).astype(int))",
                "    level = sum(np.where(time * DT >= r[0][0] - DT / 2, r[1][np.maximum(np.searchsorted(np.round(r[0] / DT), time, side='right') - 1, 0)], 0.0) for r in rows)"]
        if plan.shaped is not None:
            out += ["    level = level * everyone[n].I  # the neuron's own current follows this course", "    everyone[n].I = 0.0"]
        out += ["    everyone[n].push = float(level[0])", "    later = time > 1", "    if later.any():",
                '        source = nest.Create("step_current_generator", params={"amplitude_times": list((time[later] - 1) * DT), "amplitude_values": list(level[later] - level[0])})',
                '        nest.Connect(source, everyone[n], syn_spec={"delay": DT})', ""]
    if plan.inputs:
        out += ["for name, row in senders.items():", '    cells[name] = nest.Create("spike_generator", row["count"], [{"spike_times": on_steps(x)} for x in moments(row, row["count"])])', ""]
    if plan.ways:
        out += ["for row in connections:", '    before, after = cells[row["from"]], cells[row["to"]]', '    i, j, weight, delay = wire(row, len(before), len(after), row["from"] == row["to"])', "    if i.size:",
                *(['        delay = delay + DT if row["from"] in senders else delay  # those spikes left one step early'] if plan.inputs else []),
                '        port = ports(groups[row["to"]])[row["receptor"]]', "        nest.Connect(np.array(before.tolist())[i], np.array(after.tolist())[j], \"one_to_one\",",
                '                     {"weight": weight, "delay": delay, "receptor_type": np.full(i.size, port)})', ""]
    if plan.rain:
        some = any(row.get("only") for row, _, _ in plan.rain)
        out += ["for row in rain:", '    group = cells[row["to"]]' + (' if "only" not in row else cells[row["to"]][row["only"]]' if some else ""), '    drops = nest.Create("spike_generator", len(group), [{"spike_times": on_steps(x)} for x in moments(row, len(group))])',
                '    nest.Connect(drops, group, "one_to_one", {"weight": row["weight"], "delay": DT, "receptor_type": ports(groups[row["to"]])[row["receptor"]]})', ""]
    out += ["# Listen, and run", "ears = {name: nest.Create(\"spike_recorder\") for name in groups}", "for name, ear in ears.items():", "    nest.Connect(cells[name], ear)",
            'voltmeter = nest.Create("multimeter", params={"record_from": ["vm"], "interval": DT})', "nest.Connect(voltmeter, cells[next(iter(groups))][0])", "nest.Simulate(DURATION)",
            "fired = {}", "for name, ear in ears.items():", '    came = ear.get("events")', '    fired[name] = [came["times"][came["senders"] == n] for n in cells[name].tolist()]']
    out += closing(plan, "NEST", answer or {})
    return "\n".join(out) + "\n"
