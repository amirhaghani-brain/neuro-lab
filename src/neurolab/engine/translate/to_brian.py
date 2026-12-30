"""Write a model made of equations, or a whole network, as a Brian 2 script.

Everything is written without units, in NeuroLab's own ones: ms, mV, pA, pF, nS
and GOhm fit together, and so do uA/cm2, uF/cm2 and mS/cm2.
"""

from __future__ import annotations

import keyword
import re
from typing import Any, Dict, List, Mapping, Tuple

import numpy as np

from ..neurons.cells import CellModel
from ..language.custom import CustomModel, from_text
from ..language.formula import BRIAN, Formula, Language, needed
from ..language.library import as_equations, is_known
from ..recording import Recording
from ..networks.circuit import _gaps, _wired
from ..neurons.simulate import Stimulus

#: Names that Brian 2 uses for itself.
BUSY = {"i", "j", "N", "t", "dt", "xi", "ms", "mV", "I_syn", "lastspike", "not_refractory", "e", "e_", "inf"}

#: And what the script around the network uses, so a group or a stimulus cannot be called so.
RESERVED = BUSY | {"v", "I", "np", "net", "seed", "groups", "monitors", "name", "group", "spikes", "when", "pairs", "saved", "neurolab", "second", "Hz", "run", "collect", "print", "zip",
                   "range", "exp", "sin", "cos", "tan", "log", "sqrt", "clip", "abs", "int", "sign", "pi", "rand", "randn", "poisson", "duration", "defaultclock", "refractory", "lasttime"}


def _language(rename: Mapping[str, str]) -> Language:
    return Language(BRIAN.call, BRIAN.power, BRIAN.both, BRIAN.either, BRIAN.negate, lambda n: rename.get(n, n), BRIAN.modulo)


def _tidy(text: str) -> str:
    """Numbers as people write them, without the outermost brackets."""
    text = re.sub(r"(?<![\w.])(\d+)\.0(?![\d.])", r"\1", text)
    if text.startswith("(") and text.endswith(")"):
        depth = 0
        for k, ch in enumerate(text):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and k < len(text) - 1:
                return text
        return text[1:-1]
    return text


def _number(value: Any) -> str:
    return f"{float(value):.10g}"


def _list(values: Any) -> str:
    return "[" + ", ".join(_number(v) for v in np.ravel(values)) + "]"


def equations_of(cell: CellModel) -> CustomModel:
    return cell if isinstance(cell, CustomModel) else as_equations(cell.id)


class Writer:
    """One group of neurons, in Brian 2's words."""

    def __init__(self, cell: CustomModel, current: str, hold: bool = True) -> None:
        self.cell = cell
        self.names = {n: f"{n}_" for n in [*cell.states, *[p.name for p in cell.params], *[h for h, _ in cell.definition.equations.helpers]]
                      if n in BUSY and n != "I"}
        self.speak = _language({**self.names, "I": current})

    def say(self, formula: Formula) -> str:
        return _tidy(formula.write(self.speak))

    def name(self, n: str) -> str:
        return self.names.get(n, n)

    def equations(self) -> List[str]:
        d = self.cell.definition
        pause = " (unless refractory)" if d.refractory else ""
        lines = [f"{self.name(n)} = {self.say(f)} : 1" for n, f in needed([f for _, f in d.equations.rates], d.equations.helpers)]
        # An exponential must not run away in the step in which the neuron fires.
        lines += [f"d{self.name(n)}/dt = ({self.say(f)})/ms : 1" + (pause if n == "v" else "") for n, f in d.equations.rates]
        return lines

    def spike(self) -> Tuple[str, str, str]:
        """Threshold, reset and pause."""
        d = self.cell.definition
        if d.level is None:
            return "", "", "False"
        level = f"v > {self.say(d.level)}"
        if not self.cell.resets:
            return level, "", f"not ({self.say(d.rearm)})" if d.rearm else f"v > {self.say(d.level)}"
        reset = "; ".join(f"{self.name(n)} = {self.say(f)}" for n, f in d.reset)
        return level, reset, f"{self.say(d.refractory)}*ms" if d.refractory else "False"

    def capped(self, lines: List[str]) -> List[str]:
        """Keep exp() finite while a spike shoots up, as NeuroLab does."""
        d = self.cell.definition
        if not self.cell.resets or d.level is None or not any("exp(" in x for x in lines):
            return lines
        top = f"v_now = clip(v, -inf, {self.say(d.level)}) : 1"
        return [top, *[x if not x.startswith(("d", *[f"{self.name(n)} =" for n, _ in d.equations.helpers])) else
                       _swap(x) for x in lines]]


def _swap(line: str) -> str:
    left, equals, right = line.partition(" = ")
    return left + equals + re.sub(r"\bv\b", "v_now", right)


def cell_script(rec: Recording) -> str:
    """One neuron (or a sweep) from its equations."""
    m = rec.meta
    cell = from_text(m["definition"], str(m["model"]))
    stim = Stimulus(**(m.get("stimulus") or {}))
    if m.get("waveform"):
        raise ValueError("This run used a recorded current, which a short script cannot hold. Export a run with a simple stimulus instead.")
    if stim.noise:
        raise ValueError("This run used noise. Two simulators never draw the same random numbers, so the script could not match it. "
                         "Export a run without noise.")
    from ..files.export import _shape

    w = Writer(cell, "(I*shape(t))")
    threshold, reset, pause = w.spike()
    lines = w.capped(w.equations())
    fixed, given = [], []
    for p in cell.params:
        value = m["params"][p.name]
        name = w.name(p.name)
        if np.ndim(value):
            lines.append(f"{name} : 1 (constant)")
            given.append(f"cells.{name} = {_list(value)}")
        else:
            fixed.append(f"{name} = {_number(value)}" + (f"  # {p.help}" + (f", in {p.unit}" if p.unit else "") if p.help else ""))
    n = max(1, rec.units)
    params = {k: np.broadcast_to(np.asarray(v, dtype=float), (n,)) for k, v in m["params"].items()}
    start = cell.init(params, n)
    given += [f"cells.{w.name(s)} = {_list(start[s]) if np.ptp(start[s]) else _number(start[s][0])}" for s in cell.states]
    return CELL.format(name=cell.name, run=_plain(rec.name), reference=cell.reference or "Written with NeuroLab.", step=_number(min(0.01, cell.dt)),
                       duration=_number(rec.duration), fixed="\n".join(fixed), shape=_shape(stim, rec.duration), count=n,
                       equations="\n    ".join(lines), threshold=threshold or "False", reset=reset, refractory=pause, start="\n".join(given))


def _plain(text: str) -> str:
    return "".join(ch for ch in text if ch.isalnum() or ch in " -_.,=()")[:80]


CELL = '''#!/usr/bin/env python3
"""{name}: the neuron from the NeuroLab run "{run}", in Brian 2.

{reference}
Times are in ms and voltages in mV; the equations themselves carry no units.
"""

import numpy as np
from brian2 import *

prefs.codegen.target = "numpy"
defaultclock.dt = {step}*ms
duration = {duration}*ms

{fixed}

# The current over time, as a multiplier of I
when = np.arange(0, {duration}, 0.1)
shape = TimedArray({shape}, dt=0.1*ms)

cells = NeuronGroup({count}, """
    {equations}
    """, threshold="{threshold}", reset="{reset}", refractory="{refractory}", method="rk4")
{start}

spikes = SpikeMonitor(cells)
voltage = StateMonitor(cells, "v", record=True, dt=0.1*ms)
run(duration)
print(f"{{spikes.num_spikes}} spikes")

try:
    import neurolab
except ImportError:
    pass  # the simulation works without NeuroLab; saving it there needs NeuroLab
else:
    saved = neurolab.save(spikes, voltage, title="{name} in Brian 2")
    print("Saved in", saved.folder)
    print("Compare it with another run:  lab compare 1 2")
'''


# -- networks ------------------------------------------------------------------------------


def circuit_script(rec: Recording) -> str:
    """The same network for Brian 2. Its random wiring and noise are drawn anew, so compare rates, not single spikes."""
    spec = rec.meta["circuit"]
    body: List[str] = []
    channels: Dict[Tuple[Any, ...], str] = {}
    by_group: Dict[str, List[Tuple[str, Mapping[str, Any]]]] = {k: [] for k in spec["groups"]}

    def channel(to: str, row: Mapping[str, Any]) -> str:
        if row["kind"] == "kick":
            return "v"
        tag = (to, row["kind"], row["decay"], row["rise"], row["reversal"], row["magnesium"])
        if tag not in channels:
            channels[tag] = f"g{sum(1 for t in channels if t[0] == to) + 1}"
            by_group[to].append((channels[tag], row))
        return channels[tag]

    ways = [(name, row, s, t) for name, row in spec["synapses"].items() if row["kind"] != "gap" for s in row["from"] for t in row["to"]]
    gaps = [g for g in _gaps(spec, np.random.default_rng([int(rec.meta.get("seed", 1)), 4])) if g.count]
    joined: Dict[str, List[str]] = {k: [] for k in spec["groups"]}
    halves = []                                       # Brian 2 sums a current for the listeners of a path, so every junction is written once for each side
    for g in gaps:
        for s, t, i, j in ((g.source, g.target, g.a, g.b), (g.target, g.source, g.b, g.a)):
            joined[t].append(f"I_gap{len(joined[t]) + 1}")
            halves.append((g.name, s, t, i, j, g.strength, joined[t][-1]))
    for _, row, _, to in ways:
        channel(to, row)
    for row in spec["background"].values():
        for to in row["to"]:
            channel(to, row)

    def safe(name: str) -> str:
        plain = re.sub(r"\W", "_", name, flags=re.ASCII).lstrip("_") or "x"
        return f"{plain}_x" if plain in RESERVED or keyword.iskeyword(plain) else f"x{plain}" if plain[0].isdigit() else plain

    for key, g in spec["groups"].items():
        cell = equations_of(from_text(spec["neurons"][g["neuron"]], safe(g["neuron"])) if g["neuron"] in spec["neurons"] else
                            as_equations(g["neuron"]) if is_known(g["neuron"]) else None)
        w = Writer(cell, "I_all")
        threshold, reset, pause = w.spike()
        lines = w.capped(w.equations())
        terms, more = ["I"], []
        rest = cell.definition.refractory
        deaf = bool(g.get("deaf")) and rest is not None and not (rest.text in g["params"] and not g["params"][rest.text] and not g["spread"].get(rest.text) and rest.text not in (g.get("each") or {}))
        still = " (unless refractory)" if deaf else ""       # Brian 2 then also ignores what synapses add in the pause
        for g_name, row in by_group[key]:
            level = g_name if not row["rise"] else f"{g_name}*{_number(_peak(row['decay'], row['rise']))}"
            if row["kind"] == "conductance":
                block = f"/(1 + {_number(row['magnesium'] / 3.57)}*exp(-0.062*v))" if row["magnesium"] else ""
                terms.append(f"{level}*({_number(row['reversal'])} - v){block}")
            else:
                terms.append(level)
            if row["rise"]:
                more += [f"{g_name} = {g_name}s - {g_name}f : 1", f"d{g_name}s/dt = -{g_name}s/({_number(row['decay'])}*ms) : 1{still}",
                         f"d{g_name}f/dt = -{g_name}f/({_number(row['rise'])}*ms) : 1{still}"]
            else:
                more.append(f"d{g_name}/dt = -{g_name}/({_number(row['decay'])}*ms) : 1{still}")
            if deaf:
                reset = "; ".join([x for x in [reset] if x] + [f"{x} *= int({pause} <= 0*ms)" for x in ([f"{g_name}s", f"{g_name}f"] if row["rise"] else [g_name])])
        for gap in joined[key]:
            terms.append(gap)
            more.append(f"{gap} : 1")
        pushes = [(n, row) for n, row in spec["stimuli"].items() if key in row["to"]]
        chosen = [(f"gets_{safe(n)}", row["only"][key]) for n, row in spec["background"].items() if key in (row.get("only") or {})]
        more += [f"{x} : 1 (constant)" for x, _ in chosen]
        for n, row in pushes:
            count = g["count"]
            if key in (row.get("only") or {}):
                terms.append(f"{safe(n)}(t)*gets_{safe(n)}")
                more.append(f"gets_{safe(n)} : 1 (constant)")
                chosen.append((f"gets_{safe(n)}", row["only"][key]))
                continue
            low = int(round(row["part"][0] * count))
            high = max(low + 1, int(round(row["part"][1] * count)))
            terms.append(f"{safe(n)}(t)*int(i >= {low} and i < {high})")
        noise = f" + {_number(g['noise'])}*xi*sqrt(ms)" if g["noise"] else ""
        if noise:
            # White noise can only enter where the current does. It is split off into a current that is held for one step.
            terms.append("I_noise")
            more.append("I_noise : 1")
        lines = [f"I_all = {' + '.join(terms)} : 1", *lines, *more]
        params = [f"{w.name(p.name)} : 1 (constant)" for p in cell.params]
        body.append(f"# {key}: {cell.name}\n{safe(key)} = NeuronGroup({g['count']}, \"\"\"\n    " + "\n    ".join([*lines, *params]) +
                    f"\n    \"\"\", threshold=\"{threshold}\", reset=\"{reset}\", refractory=\"{pause}\", method=\"{'euler' if len(by_group[key]) else 'rk4'}\", name=\"{safe(key)}\")")
        for p in cell.params:
            spread, base = g["spread"].get(p.name), g["params"][p.name]
            each = (g.get("each") or {}).get(p.name)
            if each is not None:
                value = _list(each)
            elif spread:
                value = f"{_number(base)} + {_number(spread)}*np.random.randn({g['count']})"
                if p.name != "I":
                    value = f"np.clip({value}, {_number(min(p.low, base))}, {_number(max(p.high, base))})"
            else:
                value = _number(base)
            body.append(f"{safe(key)}.{w.name(p.name)} = {value}")
        start = cell.init({p.name: np.array([g["params"][p.name]]) for p in cell.params}, 1)
        for s in cell.states:
            more_v = f" + {_number(g['scatter'])}*np.random.rand({g['count']})" if s == "v" and g["scatter"] else ""
            body.append(f"{safe(key)}.{w.name(s)} = {_number(start[s][0])}{more_v}")
        for x, who in chosen:
            body.append(f"{safe(key)}.{x}[{[n - 1 for n in who]}] = 1")
        if noise:
            body.append(f"{safe(key)}.run_regularly(\"I_noise = {_number(g['noise'])}*randn()/sqrt(dt/ms)\")")
        body.append("")
    for key, row in spec["inputs"].items():
        stop = "inf" if row["stop"] is None else _number(row["stop"])
        if "times" in row:
            who = [i for i, times in enumerate(row["times"]) for _ in times]
            when = [t + row["start"] for times in row["times"] for t in times]
            body.append(f"{safe(key)} = SpikeGeneratorGroup({row['count']}, {who}, {_list(when)}*ms, name=\"{safe(key)}\")")
        else:
            wave = f"*(1 + {_number(row['wave']['depth'])}*sin(2*pi*{_number(row['wave']['frequency'])}*t/second))" if row.get("wave") else ""
            if row.get("profile"):
                body.append(f"{safe(key)}_profile = TimedArray({_list(row['profile'])}, dt={_number(row['every'])}*ms)")
                wave += f"*{safe(key)}_profile(t)"
            body.append(f"{safe(key)} = PoissonGroup({row['count']}, rates=\"{_number(row['rate'])}*Hz*int(t/ms >= {_number(row['start'])} and "
                        f"t/ms < {stop}){wave}\", name=\"{safe(key)}\")")
    for n, row in spec["stimuli"].items():
        from ..files.export import _shape

        shape = _shape(Stimulus(row["shape"], row["start"], row["stop"], row["frequency"], row["width"]), rec.duration)
        body.append(f"when = np.arange(0, {_number(rec.duration)}, 0.1)\n{safe(n)} = TimedArray({_number(row['current'])}*{shape}, dt=0.1*ms)")
    kept: List[str] = []
    for n, row in spec["background"].items():
        for to in row["to"]:
            g_name, weight = channel(to, row), _number(row["weight"])
            stop = "inf" if row["stop"] is None else _number(row["stop"])
            when = f"int(t/ms >= {_number(row['start'])} and t/ms < {stop})*"
            factor = ""
            if row.get("profile"):
                body.append(f"{safe(n)}_profile = TimedArray({_list(row['profile'])}, dt={_number(row['every'])}*ms)")
                factor = f"*{safe(n)}_profile(t)"
            if to in (row.get("only") or {}):
                when += f"gets_{safe(n)}*"
            if spec["groups"][to].get("deaf"):
                when += "int(not_refractory)*"
            for target in ([g_name] if not row["rise"] or row["kind"] == "kick" else [f"{g_name}s", f"{g_name}f"]):
                name = f"{safe(n)}_{safe(to)}" + target[-1:] * (len(target) > 2)
                body.append(f"{name} = {safe(to)}.run_regularly(\"{target} += {when}{weight}*poisson({_number(row['rate'])}*dt/second{factor})\")")
    names = [safe(k) for k in [*spec["groups"], *spec["inputs"]]]
    for n, row, s, t in ways:
        many = len(row["from"]) * len(row["to"]) > 1
        name = safe(f"syn_{n}_{s}_{t}" if many else f"syn_{n}")
        body += ["", *_synapses(name, row, safe(s), safe(t), channel(t, row), s == t, spec, s, t)]
        kept.append(name)
    for n, (name, s, t, i, j, strength, into) in enumerate(halves, 1):
        body += ["", f"# Gap junctions: {_plain(name)}, the current into {_plain(t)}", f"gap_{n} = Synapses({safe(s)}, {safe(t)}, \"\"\"g_gap : 1 (constant)",
                 f"    {into}_post = g_gap*(v_pre - v_post) : 1 (summed)\"\"\", name=\"gap_{n}\")", f"gap_{n}.connect(i={i.tolist()}, j={j.tolist()})", f"gap_{n}.g_gap = {_list(strength)}"]
    return CIRCUIT.format(name=_plain(spec["name"]), about=spec["about"], reference=spec["reference"], step=_number(rec.meta["dt"]),
                          duration=_number(rec.duration), body="\n".join(body), groups=", ".join(names), names=[*spec["groups"], *spec["inputs"]],
                          seed=int(rec.meta.get("seed", 1)))


def _peak(decay: float, rise: float) -> float:
    top = np.log(decay / rise) * decay * rise / (decay - rise)
    return float(1.0 / (np.exp(-top / decay) - np.exp(-top / rise)))


def _synapses(name: str, row: Mapping[str, Any], source: str, target: str, channel: str, same: bool, spec: Mapping[str, Any], s: str,
              t: str) -> List[str]:
    # The names end in _syn because a neuron may well have a w or a u of its own.
    model, pre, post = ["w_syn : 1"], [], []
    act = "w_syn"
    if row.get("fatigue"):
        use, recover, helped = (_number(row["fatigue"][k]) for k in ("use", "recover", "facilitate"))
        model += ["x_syn : 1", "u_syn : 1", "last_syn : second"]
        pre += [f"x_syn = 1 - (1 - x_syn)*exp(-(t - last_syn)/({recover}*ms))" if float(recover) else "x_syn = 1",
                f"u_syn = u_syn*exp(-(t - last_syn)/({helped}*ms))" if float(helped) else "u_syn = 0", f"u_syn += {use}*(1 - u_syn)", "last_syn = t"]
        act += "*u_syn*x_syn"
    if row["saturates"]:
        model += ["o_syn : 1", "o_last : second"]
        pre += [f"o_syn = o_syn*exp(-(t - o_last)/({_number(row['decay'])}*ms))", "o_last = t"]
        act += f"*{_number(row['saturates'])}*(1 - o_syn)"
    kinds = [channel] if not row["rise"] or row["kind"] == "kick" else [f"{channel}s", f"{channel}f"]
    pre += [f"{k}_post += {act}" for k in kinds]
    if row["saturates"]:
        pre.append(f"o_syn += {_number(row['saturates'])}*(1 - o_syn)")
    if row.get("fatigue"):
        pre.append("x_syn -= u_syn*x_syn")
    learn = row.get("learn")
    if learn:
        top = _number(learn["max"])
        up_tau, down_tau = (learn["tau"], learn["tau"]) if learn["rule"] == "balance" else (learn["tau_up"], learn["tau_down"])
        model += [f"da_syn/dt = -a_syn/({_number(up_tau)}*ms) : 1 (event-driven)", f"db_syn/dt = -b_syn/({_number(down_tau)}*ms) : 1 (event-driven)"]
        if learn["rule"] == "balance":
            goal = _number(2 * learn["target"] * learn["tau"] / 1000)
            pre.append(f"w_syn = clip(w_syn + {_number(learn['speed'])}*(b_syn - {goal}), 0, {top})")
            post.append(f"w_syn = clip(w_syn + {_number(learn['speed'])}*a_syn, 0, {top})")
        else:
            pre.append(f"w_syn = clip(w_syn - {_number(learn['down'])}*b_syn*{'w_syn' if learn['soft'] else top}, 0, {top})")
            post.append(f"w_syn = clip(w_syn + {_number(learn['up'])}*a_syn*{f'({top} - w_syn)' if learn['soft'] else top}, 0, {top})")
        pre.append("a_syn += 1")
        post.append("b_syn += 1")
    lines = [f"{name} = Synapses({source}, {target}, \"\"\"{chr(10) + '    ' + (chr(10) + '    ').join(model)}\n    \"\"\",",
             f"    on_pre=\"{'; '.join(pre)}\"," + (f" on_post=\"{'; '.join(post)}\"," if post else "") + f" delay={_number(row['delay'])}*ms, name=\"{name}\")"]
    others = "i != j" if same else ""
    senders = spec["groups"].get(s) or spec["inputs"].get(s)
    away = f"abs((i + 0.5)/{senders['count']} - (j + 0.5)/{spec['groups'][t]['count']})"
    near = f"exp(-0.5*(clip({away}, 0, 1 - {away})/{_number(row['near'])})**2)" if row.get("near") else ""
    some = (row.get("only_from") or {}).get(s), (row.get("only_to") or {}).get(t)
    times = None
    if row["pattern"] == "list" or any(some) and row["pattern"] != "random":
        i, j, times = _wired(np.random.default_rng(0), row, s, t, senders["count"], spec["groups"][t]["count"], name)
        lines.append(f"{name}.connect(i={i.tolist()}, j={j.tolist()})")
        near = ""
    elif any(some):
        if "each" in row or near:
            raise ValueError(f"{_plain(name)} joins only some neurons, with {'a fixed number of inputs' if 'each' in row else 'a reach'}. I can translate that only when it goes by chance alone.")
        who = [str([n - 1 for n in x]) if x else f"range({size})" for x, size in zip(some, (senders["count"], spec["groups"][t]["count"]))]
        lines.append(f"pairs = [(a, b) for a in {who[0]} for b in {who[1]} if {'a != b and ' if same else ''}np.random.rand() < {_number(row.get('chance', 1))}]")
        lines.append(f"{name}.connect(i=[a for a, _ in pairs], j=[b for _, b in pairs])")
    elif row["pattern"] == "one-to-one":
        lines.append(f"{name}.connect(j=\"i\")")
    elif "each" in row:
        lines.append(f"{name}.connect(p={_number(row['each'] / max(1, senders['count'] - same))}" + (f", condition=\"{others}\"" if others else "") + ")")
    else:
        chance = _number(row.get("chance", 1))
        parts = ([f"condition=\"{others}\""] if others else []) + (
            [f"p=\"{chance}*{near}\""] if near and "chance" in row else [f"p={chance}"] if "chance" in row else [])
        lines.append(f"{name}.connect({', '.join(parts)})")
    weight = _number(row["weight"])
    if near and "chance" not in row:
        weight += f"*{near}"
    if times is not None:
        model.append("n_syn : 1 (constant)  # how many synapses join the two")
        lines[0] = f"{name} = Synapses({source}, {target}, \"\"\"{chr(10) + '    ' + (chr(10) + '    ').join(model)}\n    \"\"\","
        lines.append(f"{name}.n_syn = {_list(times)}")
        weight += "*n_syn"
    if row["spread"]:
        limit = "0, inf" if row["weight"] >= 0 else "-inf, 0"
        weight = f"clip({weight} + {_number(row['spread'])}*randn(), {limit})"
    lines.append(f"{name}.w_syn = \"{weight}\"")
    if row["delay_spread"]:
        lines[1] = lines[1].replace(f" delay={_number(row['delay'])}*ms,", "")
        lines.append(f"{name}.delay = \"clip({_number(row['delay'])} + {_number(row['delay_spread'])}*randn(), 0, inf)*ms\"")
    if row.get("fatigue"):
        lines += [f"{name}.x_syn = 1", f"{name}.last_syn = -1e6*ms"]
    if row["saturates"]:
        lines.append(f"{name}.o_last = -1e6*ms")
    return lines


CIRCUIT = '''#!/usr/bin/env python3
"""{name}, written for Brian 2 by NeuroLab.

{about}
{reference}

Times are in ms and voltages in mV; the equations themselves carry no units.
The random wiring and noise are drawn anew here, so compare firing rates and
rhythms with the NeuroLab run, not single spikes.
"""

import numpy as np
from brian2 import *

defaultclock.dt = {step}*ms
seed({seed})
np.random.seed({seed})

{body}

groups = [{groups}]
monitors = [SpikeMonitor(g) for g in groups]
net = Network(collect())
net.add(monitors)
net.run({duration}*ms)
for name, group, spikes in zip({names}, groups, monitors):
    print(f"{{name}}: {{spikes.num_spikes / group.N / ({duration} / 1000):.2f}} spikes a second")

try:
    import neurolab
except ImportError:
    pass  # the simulation works without NeuroLab; saving it there needs NeuroLab
else:
    saved = neurolab.save(*monitors, title="{name} in Brian 2")
    print("Saved in", saved.folder)
'''
