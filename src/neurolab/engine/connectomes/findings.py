"""What a wiring diagram shows, as answers that can be saved, reported and exported like every other run."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..analysis import panels
from ..recording import Recording
from .diagram import CHEMICAL, ELECTRICAL, SIGNS, Connectome, Who, _some
from .edits import change
from .measure import against_chance, summary
from .run import GRADED, SPIKES, Answer, called, let_run

SAME = "Every neuron here is the same simple one; only the wiring differs. This asks what the wiring alone can explain."


def _amount(value: float) -> str:
    return f"{value:,.0f}" if value >= 100 or value == round(value) else f"{value:.1f}"


def _label(c: Connectome, i: int) -> str:
    """A name, and what the neuron is where that says more."""
    name = c.names(int(i))
    more = next((c.labels[k][int(i)] for k in ("type", "class") if k in c.labels and c.labels[k][int(i)] and not name.lower().startswith(c.labels[k][int(i)].lower())), "")
    return f"{name} ({more})" if more else name


def group_table(c: Connectome, most: int = 14) -> Tuple[List[str], np.ndarray]:
    """Synapses from every group of neurons to every other, as a square of numbers."""
    column = c.labels[c.groups]
    rows = [w for w, _ in column.counts()][:most]
    at = {w: k for k, w in enumerate(rows)}
    spot = np.array([at.get(w, len(rows)) for w in column.words])[column.codes]
    size = len(rows) + 1
    grid = np.bincount(spot[c.chemical.pre] * size + spot[c.chemical.post], c.chemical.count, size * size).reshape(size, size)
    return [w or "not named" for w in rows], grid[:-1, :-1]


def overview(c: Connectome, chance: int = 0, seed: int = 1) -> Recording:
    """The whole diagram: how large, how it is joined, and whether that is more than chance."""
    m = summary(c)
    out, into = c.degree()
    sent, got = c.strength()
    said = [f"{m['neurons']:,} neurons with {m['connections']:,} connections"
            + (f" and {m['gaps']:,} pairs with gap junctions" if m["gaps"] else "") + f". Each neuron sends to {m['out']:.0f} others on average."]
    if m["connections"]:
        a, b = int(c.chemical.pre[m["strongest"]]), int(c.chemical.post[m["strongest"]])
        said.append(f"The strongest connection goes from {_label(c, a)} to {_label(c, b)}, with {_amount(float(c.chemical.count[m['strongest']]))} {c.counted}.")
        said.append(f"{m['returned']:.0%} of the connections are answered by one that goes back.")
    if m["calming"]:
        said.append(f"{m['exciting']:,} neurons excite their listeners and {m['calming']:,} hold them back" + (f"; for {m['unknown']:,} nobody knows." if m["unknown"] else "."))
    key = [["Neurons", m["neurons"]], ["Connections", m["connections"]], [c.counted.capitalize(), m["count"]], *([["Pairs with gap junctions", m["gaps"]]] if m["gaps"] else []),
           ["Answered connections", 100 * m["returned"], "%"], ["Pairs that are joined", 100 * m["chance"], "%"]]
    shown = []
    names = c.groups
    if names != "name":
        counts = [(w or "not named", n) for w, n in c.labels[names].counts()][:14]
        shown.append(panels.bars(f"Neurons of each {names}", [w for w, _ in counts], [n for _, n in counts], "neurons"))
        words, grid = group_table(c)
        whole = grid.sum(1, keepdims=True)
        shown.append(panels.heat(f"Who sends to whom, by {names}", 100 * grid / np.where(whole, whole, 1), "to", "from", f"% of the {c.counted} of a row", x_names=words, y_names=words,
                                 note="Each row adds up to 100%, except for groups that are not shown."))
    if m["connections"]:
        top = max(int(out.max()), int(into.max()), 2)
        edges = np.unique(np.round(np.geomspace(1, top + 1, 22)).astype(int)) if top > 60 else np.arange(0, top + 2)
        lines = []
        for name, many in (("sends to", out), ("hears from", into)):
            count, _ = np.histogram(many, edges)
            lines.append(panels.line(name, (edges[:-1] + edges[1:] - 1) / 2, count / np.diff(edges), style="both"))
        shown.append(panels.xy("How many partners a neuron has", lines, "partners", "neurons for each number", log_x=top > 60, log_y=top > 60, note="A few neurons have far more partners than the rest."))
    best = np.argsort(-(sent + got), kind="stable")[:15]
    shown.append(panels.table("The neurons with the most " + c.counted, ["Neuron", "Sends to", "Hears from", c.counted.capitalize() + " out", c.counted.capitalize() + " in", "Effect"],
                              [[_label(c, i), int(out[i]), int(into[i]), float(sent[i]), float(got[i]), SIGNS[int(c.sign[i])]] for i in best]))
    compared = against_chance(c, chance, seed) if chance else []
    if compared:
        for row in compared:
            strong = abs(row["z"]) > 3
            value = (lambda v: f"{v:.0%}") if row["key"] != "steps" else (lambda v: f"{v:.2f}")
            said.append(f"{row['what'].capitalize()}: {value(row['here'])}, and {value(row['random'])} when the same neurons are joined at random"
                        + (f". That is no accident (z = {row['z']:.0f})." if strong else ". Chance alone explains that."))
        shown.append(panels.table("Compared with chance", ["", "Here", "At random", "Spread", "z"], [[r["what"], r["here"], r["random"], r["spread"], r["z"]] for r in compared],
                                  note=f"At random: {chance} diagrams with the same neurons and as many connections for each."))
    if c.sets:
        shown.append(panels.table("Named groups you can use", ["Name", "Neurons", "Who"], [[k, int(v.size), ", ".join(c.names(np.asarray(v)[:4])) + (" ..." if v.size > 4 else "")] for k, v in c.sets.items()]))
    return panels.analysis(f"The wiring of {c.name}", said, shown, key=key, notes=[*([("Made from: " if any(n.startswith(("kept", "took out", "joined at random")) for n in c.notes) else "") + c.about + "."] if c.about else []), *(n[:1].upper() + n[1:] + "." for n in c.notes), *([f"Licence: {c.licence}."] if c.licence else [])],
                           reference=c.source, tool="connectome", data={"summary": m, "chance": compared})


def _partner_rows(c: Connectome, rows: Sequence[Tuple[int, float, float]]) -> List[List[Any]]:
    return [[_label(c, i), n, 100 * share, SIGNS[int(c.sign[i])]] for i, n, share in rows]


def card(c: Connectome, who: Who, most: int = 25) -> Recording:
    """One neuron, or a few of them together: what they are, whom they hear and whom they tell."""
    those = c.find(who)
    told = c.told(those[:60])
    title = _label(c, int(those[0])) if those.size == 1 else (who if isinstance(who, str) else _some(c, those))
    to, back = c.partners(those, "to"), c.partners(those, "from")
    gaps = c.partners(those, "to", ELECTRICAL)
    said = [f"{title} {'sends' if those.size == 1 else 'send'} to {len(to):,} neurons and {'hears' if those.size == 1 else 'hear'} from {len(back):,}"
            + (f". Gap junctions join {'it' if those.size == 1 else 'them'} to {len(gaps):,}." if gaps else ".")]
    if to:
        said.append(f"The strongest link out goes to {_label(c, to[0][0])}: {_amount(to[0][1])} {c.counted}, {to[0][2]:.0%} of all that this neuron gets.")
    if back:
        said.append(f"The strongest link in comes from {_label(c, back[0][0])}: {_amount(back[0][1])} {c.counted}, {back[0][2]:.0%} of all that arrives.")
    shown = []
    for name, rows in (("Sends to", to), ("Hears from", back), ("Gap junctions with", gaps)):
        if rows:
            shown.append(panels.bars(name, [c.names(i) for i, _, _ in rows[:12]], [n for _, n, _ in rows[:12]], c.counted))
            shown.append(panels.table(f"{name}: the strongest {min(most, len(rows))} of {len(rows):,}" if len(rows) > most else f"{name}: all {len(rows)}",
                                      ["Neuron", c.counted.capitalize(), "Share (%)", "Effect"], _partner_rows(c, rows[:most]),
                                      note="Share: of everything that the listener gets." if name != "Hears from" else "Share: of everything that arrives here."))
    known = [k for k in c.labels if any(r[k] for r in told)]
    shown.append(panels.table("What is known", ["Name", "Id", *[k.capitalize() for k in known if k != "name"], "Effect", "Out", "In"],
                              [[r["name"], r["id"], *[r[k] for k in known if k != "name"], SIGNS[r["sign"]], r["out"], r["in"]] for r in told], note="" if those.size <= 60 else f"The first 60 of {those.size:,}."))
    return panels.analysis(f"{c.name}: {title}", said, shown, key=[["Sends to", len(to)], ["Hears from", len(back)], *([["Gap junctions with", len(gaps)]] if gaps else [])], reference=c.source, tool="connectome",
                           data={"neurons": [str(i) for i in c.ids[those[:2000]]], "to": [[int(i), n, s] for i, n, s in to[:200]], "from": [[int(i), n, s] for i, n, s in back[:200]]})


def way(c: Connectome, a: Who, b: Who) -> Recording:
    """The strongest way from some neurons to others."""
    steps = c.path(a, b)
    one, two = (x if isinstance(x, str) else _some(c, c.find(x)) for x in (a, b))
    if not steps:
        return panels.analysis(f"{c.name}: from {one} to {two}", [f"No way leads from {one} to {two} within eight connections."], [], reference=c.source, tool="connectome")
    rows = [[k, _label(c, i), n if k else None, 100 * share if k else None, SIGNS[int(c.sign[i])]] for k, (i, n, share) in enumerate(steps)]
    names = [c.names(i) for i, _, _ in steps]
    held = [c.names(i) for i, _, _ in steps[:-1] if c.sign[i] < 0]
    said = [" → ".join(names), f"{len(steps) - 1} connection{'s' * (len(steps) != 2)}. The weakest brings its listener {min(s for _, _, s in steps[1:]):.1%} of its input." if len(steps) > 1 else "They are the same neuron.",
            (f"On this way {', '.join(held)} {'holds' if len(held) == 1 else 'hold'} the next neuron back." if held else "Every neuron on this way excites the next one.") if len(steps) > 1 else ""]
    return panels.analysis(f"{c.name}: from {one} to {two}", said, [panels.table("The strongest way", ["Step", "Neuron", c.counted.capitalize(), "Share of its input (%)", "Effect"], rows)],
                           notes=["The strongest way is the one with the largest product of shares. Signals also take all the others at the same time: let it run to see what arrives."], reference=c.source, tool="connectome",
                           data={"way": [int(i) for i, _, _ in steps]})


def _reads(answer: Answer, i: int) -> str:
    return f"{answer.rate[i]:.0f} Hz" if answer.how == SPIKES else f"{answer.rate[i]:+.1f} mV"


def outcome(answer: Answer, intact: Optional[Answer] = None, watch: str = "") -> Recording:
    """A run as a recording, with who answered. ``intact`` is the same run with every neuron working."""
    c, rec = answer.connectome, answer.recording()
    who = answer.responders()
    drive = " and ".join(f"{called(c, name, w)} ({w.size} neuron{'s' * (w.size != 1)}) with {x:g} {'Hz' if answer.how == SPIKES else 'pA'}" for name, w, x in answer.drive) or "nothing"
    spikes = answer.how == SPIKES
    said = [f"Driving {drive} makes {who.size:,} other neuron{'s' * (who.size != 1)} {'fire' if spikes else 'change their voltage'}, of {len(c):,}." if answer.drive else f"With nothing driven, {who.size:,} of {len(c):,} neurons {'fire' if spikes else 'move'}."]
    if who.size:
        said.append("The strongest answers: " + ", ".join(f"{_label(c, i)} {_reads(answer, i)}" for i in who[:3]) + ".")
    if not spikes:
        swing = np.flatnonzero(answer.spread > 1.0)
        said.append(f"{swing.size} neurons keep swinging, up to {answer.spread.max():.0f} mV up and down." if swing.size else "The voltages settle; nothing keeps swinging.")
    seen = c.find(watch) if watch else np.zeros(0, dtype=np.int64)
    if seen.size:
        said.append(f"{watch}: " + ", ".join(f"{c.names(int(i))} {_reads(answer, i)}" + (f" (was {_reads(intact, i)})" if intact is not None else "") for i in seen[:8]) + ("." if seen.size <= 8 else " ..."))
    shown = []
    top = np.unique(np.r_[seen[:8], who[:18 if intact is None else 12]])
    if intact is not None:
        before = intact.responders()
        lost, new = np.setdiff1d(before, who), np.setdiff1d(who, before)
        moved = np.setdiff1d(np.flatnonzero(np.abs(answer.rate - intact.rate) > (2 * (answer.spread + intact.spread) if spikes else 1) + 1e-9), answer.silent)
        moved = moved[np.argsort(-np.abs(answer.rate - intact.rate)[moved], kind="stable")]
        said.append(f"Without {_some(c, answer.silent)}, {before.size:,} neurons become {who.size:,}" + (f": {lost.size:,} fall silent" if lost.size else "") + (f"{' and' if lost.size else ':'} {new.size:,} join in" if new.size else "") + ".")
        top = np.unique(np.r_[seen[:8], moved[:14]])
        if moved.size:
            shown.append(panels.table("What the silenced neurons change", ["Neuron", "All working", "Silenced", "Change"], [[_label(c, i), float(intact.rate[i]), float(answer.rate[i]), float(answer.rate[i] - intact.rate[i])] for i in moved[:60]],
                                      note="Changes larger than twice the spread between trials." if spikes else "Changes of more than 1 mV."))
    if top.size:
        top = top[np.argsort(-np.abs((intact or answer).rate[top]), kind="stable")]
        rows = [answer.rate[top]] if intact is None else [intact.rate[top], answer.rate[top]]
        errors = None if not spikes or answer.trials < 2 else [answer.spread[top]] if intact is None else [intact.spread[top], answer.spread[top]]
        shown.insert(0, panels.bars("Who answers", [c.names(int(i)) for i in top], rows if intact is not None else rows[0], "spikes per second" if spikes else "largest change (mV)", errors=errors, names=[] if intact is None else ["all working", "silenced"],
                                    note=f"Mean and spread of {answer.trials} trials." if errors else ""))
    listed: List[Any] = []
    table = answer.table(most=200)
    if table:
        ids = any(r["id"] != r["name"] for r in table)
        more = [k for k in ("type", "class", "side", "transmitter") if any(r.get(k) for r in table)]
        listed.append(panels.table("Every answer" if who.size <= 200 else f"The strongest 200 of {who.size:,}", ["Neuron", *[k.capitalize() for k in more], "Spikes per second" if spikes else "Largest change (mV)", "Spread" if spikes else "Swing (mV)", *(["Id"] if ids else [])],
                                   [[r["name"], *[r[k] for k in more], round(r["rate"], 2), round(r["spread"], 2), *([r["id"]] if ids else [])] for r in table]))
    if c.groups != "name" and who.size:
        words = c.labels[c.groups]
        took = sorted(((words.words[k] or "not named", int(n)) for k, n in enumerate(np.bincount(words.codes[who], minlength=len(words.words))) if n), key=lambda r: -r[1])[:14]
        shown.append(panels.bars(f"Answering neurons of each {c.groups}", [w for w, _ in took], [n for _, n in took], "neurons"))
    rec.meta["extra_panels"], rec.meta["summary"], rec.meta["watch"] = [*shown, *listed], said, watch
    rec.meta["compared"] = intact is not None
    rec.meta["key"] = [["Neurons that answer", int(who.size), ""], *[[c.names(int(i)), float(answer.rate[i]), answer.unit] for i in seen[:6]]]
    rec.meta["notes"] = [SAME, *(["Silenced neurons can still be reached and may answer themselves, but nobody hears them."] if answer.silent.size else []),
                         *(["This model has no upper limit for the voltage, so strong currents give values that no neuron reaches. Who answers, and how it swings, is what counts here."] if not spikes else [])]
    rec.meta["reference"] = ("Shiu et al. 2024, Nature 634:210-219, doi:10.1038/s41586-024-07763-9" if spikes else "Kunert, Shlizerman & Kutz 2014, Phys. Rev. E 89:052805, doi:10.1103/PhysRevE.89.052805") + (f"; wiring: {c.source}" if c.source else "")
    return rec


def needed(c: Connectome, drive: Any, watch: str, *, among: Who = "", most: int = 20, ms: float = 1000.0, trials: int = 5, seed: int = 1, how: str = "", progress: Optional[Callable[[float], None]] = None) -> Recording:
    """Silence one neuron after another and see how much the watched ones still answer."""
    goal = c.find(watch)
    full = let_run(c, drive, ms=ms, trials=trials, seed=seed, how=how, progress=progress and (lambda p: progress(p / (most + 1))))
    if isinstance(among, str) and not among.strip():
        # Those that are awake and stand on a way to the watched ones, the busiest first.
        near = c.reach(goal, 3, "from", 1 if full.how == GRADED else 5)
        size = np.where(near > 0, np.abs(full.rate), 0.0)
        those = np.argsort(-size, kind="stable")[: most + goal.size + full.driven.size]
        those = np.array([i for i in those if size[i] > 0 and i not in goal and i not in full.driven][:most], dtype=np.int64)
    else:
        those = np.setdiff1d(c.find(among), goal)[:max(most, 1)]
    base = float(np.abs(full.rate[goal]).mean())
    if base <= 0:
        raise ValueError(f"{watch} does not answer to this drive, so nothing can be missing. Drive other neurons, or more strongly")
    if not those.size:
        raise ValueError("there is no neuron between them that could be silenced")
    left, spread = np.zeros(those.size), np.zeros(those.size)
    for k, i in enumerate(those):
        one = let_run(c, drive, silent=[int(i)], ms=ms, trials=trials, seed=seed, how=how)
        left[k] = np.abs(one.rate[goal]).mean()
        spread[k] = one.spread[goal].mean() if one.how == SPIKES else 0.0
        if progress:
            progress((k + 2) / (those.size + 1))
    order = np.argsort(left, kind="stable")
    those, left, spread = those[order], left[order], spread[order]
    noise = 2 * float(full.spread[goal].mean()) / np.sqrt(trials) if full.how == SPIKES else 0.02 * base
    strong = [i for i, x in zip(those, left) if x < base - 2 * noise]
    more = [i for i, x in zip(those, left) if x > base + 2 * noise]
    drive_words = " and ".join(called(c, name, w) for name, w, _ in full.drive)
    said = [f"With every neuron working, {watch} answers {drive_words} with {base:.0f} {full.unit}.",
            f"It needs {_label(c, strong[0])} the most: without it, {left[0]:.0f} {full.unit} are left." if strong else f"No single one of these {those.size} neurons matters much: others take over.",
            f"{len(strong)} of {those.size} neurons weaken the answer when they are silent" + (f", and {len(more)} make it stronger." if more else ".")]
    rows = [[_label(c, int(i)), float(full.rate[i]), float(x), 100 * (float(x) / base - 1), SIGNS[int(c.sign[i])]] for i, x in zip(those, left)]
    return panels.analysis(f"{c.name}: whom {watch} needs", said, [
        panels.bars(f"What is left of {watch} when one neuron is silent", [c.names(int(i)) for i in those[:24]], left[:24], full.unit, errors=spread[:24] if full.how == SPIKES and trials > 1 else None, line_at=base, line_label="all working"),
        panels.table("One after another", ["Silent neuron", f"Its own answer ({full.unit})", f"{watch} without it ({full.unit})", "Change (%)", "Effect"], rows)],
        key=[["All working", base, full.unit], ["Neurons tried", int(those.size), ""], ["That matter", len(strong), ""]], notes=[SAME, "In an animal, silencing one neuron rarely does as much as a model says, because the rest of the brain adapts."],
        reference=c.source, tool="connectome", seed=seed, data={"neurons": [int(i) for i in those], "left": left.tolist(), "base": base})


def again(rec: Recording, workspace: Any = None, **changes: Any) -> Recording:
    """Repeat a saved run, if the diagram is still the same."""
    from .shelf import open_connectome

    m = rec.meta
    c = open_connectome(m["connectome"], workspace)
    if m.get("edits"):
        c = change(c, *m["edits"])
    if len(c) != m["neurons"] or c.chemical.size + c.electrical.size != m["connections"] or list(c.notes) != list(m.get("changes") or []):
        raise ValueError(f"The diagram '{m['connectome']}' has changed since this run, so it cannot be repeated")
    own = {k: v for k, v in changes.items() if k in ("seed", "duration") and v is not None}
    numbers = replace(_numbers(m), **({"step": float(changes["dt"])} if changes.get("dt") else {}))
    said: Dict[str, Any] = dict(ms=own.get("duration", rec.duration), trials=m["trials"], seed=int(own.get("seed", m["seed"])), how=m["how"], numbers=numbers, until=m.get("until"))
    drive = [(d["who"], d["at"]) for d in m["drive"]]
    silent = m.get("silent") or ""
    return outcome(let_run(c, drive, silent=silent, **said), let_run(c, drive, **said) if silent and m.get("compared") else None, m.get("watch") or "")


def _numbers(meta: Dict[str, Any]) -> Any:
    from .run import Graded, Spiking

    return (Spiking if meta["how"] == SPIKES else Graded)(**meta["numbers"])


__all__ = ["CHEMICAL", "again", "card", "group_table", "needed", "outcome", "overview", "way"]
