"""Blocks that learn from examples: a network written in Neuro, and the one that lets the strongest answer win."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

from ..engine.analysis import panels as P
from . import teach as T
from .blocks import Arrived, Outcome, Port, World, block, choice, number, show_examples
from .pictures import set_aside
from .values import Answers, Examples, FlowError, Spikes, Table, stamp

HIDDEN = """# A small network. A ? marks what training finds.
hidden[24] = relu(sum(w * x) + b)
out = sum(u * hidden) + c
w, b, u, c ?
"""
LINE = """# Every point has a weight. Add them all up.
out = sum(w * x) + b
w, b ?
"""
SPIKING = """# Spiking neurons that learn. Each adds up what it sees, and fires.
hidden[24]
  v' = (sum(w * x) + b - v) / 20 ms
  fire when v > 1, then v = 0
out = sum(u * count(hidden)) + c
w, b, u, c ?
look 100 ms
"""
CURVES = """# Its bends are learned too: a is one number for all, and it starts at 1.
hidden[24] = tanh(a * (sum(w * x) + b))
out = sum(u * hidden) + c
w, b, u, c ?
a = 1 ?
"""


@block("examples", "Examples from a table", "Turn into", "One row is one example, and one column is the answer",
       {"type": "text", "key": "answer", "label": "The answer is in column (empty: NeuroLab guesses)", "value": "", "hint": "columns"},
       {"type": "text", "key": "use", "label": "Learn from the columns (empty: all with numbers)", "value": "", "hint": "columns"},
       number("part", "Set aside for the exam", 25, 10, 50, "%", least=5, most=80), choice("how", "Chosen", "chance", (("chance", "By chance"), ("last", "The last rows"))),
       takes=[("in", "table", ("table",), False, True)], gives=[("examples", "examples", ("examples",))],
       more="What is set aside is never learned from. If your rows come one after the other in time, take the last ones for the exam: neighbours are alike, and the network would have seen the answer next door.")
def from_table(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = got["in"][0].value
    assert isinstance(x, Table)
    answer = s["answer"].strip() or x.likely_answer()
    y = x[answer]
    use = [c.strip() for c in s["use"].split(",") if c.strip()] or [c for c in x.numbers() if c != answer]
    for c in use:
        if x[c].dtype.kind not in "fiub":
            raise FlowError(f"The column {c} holds words. Take columns with numbers.")
    if not use:
        raise FlowError("There is no column with numbers to learn from.")
    grid = np.column_stack([x[c].astype(float) for c in use])
    words = y.dtype.kind not in "fiub" or (len(np.unique(y)) <= 12 and np.allclose(y[np.isfinite(y.astype(float))] % 1, 0))
    good = np.isfinite(grid).all(axis=1) & (np.array([bool(str(v).strip()) for v in y]) if y.dtype.kind not in "fiub" else np.isfinite(y.astype(float)))
    if good.sum() < 8:
        raise FlowError("Fewer than 8 rows are complete. That is too few to learn from.")
    grid, y = grid[good], y[good]
    names: List[str] = []
    if words:
        kinds = list(dict.fromkeys(sorted(y.tolist())))
        names = [f"{k:g}" if isinstance(k, float) else str(k) for k in kinds]
        if len(names) > 200:
            raise FlowError(f"{answer} has {len(names)} different names. That is more a list than kinds.")
        y = np.array([kinds.index(v) for v in y.tolist()])
        if len(names) < 2:
            raise FlowError(f"{answer} is always {names[0]}, so there is nothing to learn.")
    n = len(y)
    aside = np.arange(n) >= n - max(1, int(round(n * s["part"] / 100))) if s["how"] == "last" else set_aside(y, s["part"] / 100, world.seed)
    out = Examples(grid, y, names, aside, None, use, answer)
    notes = [f"{int((~good).sum())} rows with gaps were left out."] if (~good).any() else []
    if not s["answer"].strip():
        notes.append(f"No column was named, so {answer} was taken as the answer.")
    return Outcome({"examples": out}, f"{out.said()}, {answer + ': ' + ', '.join(names[:4]) + (' …' if len(names) > 4 else '') if names else answer + ' is a number'}", [show_examples(out, "Some of them", 30)], notes)


# -- a network that learns -----------------------------------------------------------------------------------------------------------

def _train_ports(s: Mapping[str, Any]) -> Tuple[List[Port], List[Port]]:
    net = T.Net(s["text"])
    outs = [Port("answer", "answer", ("answers",))]
    outs += [Port(g.name, f"{g.name} spikes", ("spikes",)) for g in net.groups if g.level is not None]
    return [Port("in", "examples", ("examples", "answers"), True, True)], outs


def as_examples(arrived: Sequence[Arrived]) -> Examples:
    """Examples as they are, or what other networks said about them, which can be learned from as well."""
    first = arrived[0].value
    if isinstance(first, Examples):
        if len(arrived) > 1:
            raise FlowError("Examples come through one wire. Several wires can bring the answers of other networks.")
        return first
    values = [a.value for a in arrived]
    if not all(isinstance(v, Answers) for v in values):
        raise FlowError("Bring either examples, or the answers of other networks, not both.")
    about = values[0].about                                                                                   # type: ignore[union-attr]
    if any(v.about.mark != about.mark for v in values):                                                       # type: ignore[union-attr]
        raise FlowError("These answers are about different examples.")
    names = [f"{a.name} {n}" if len(a.value.names) > 1 else a.name for a in arrived for n in a.value.names]            # type: ignore[union-attr]
    asked = [v.asked for v in values]                                                                          # type: ignore[union-attr]
    x = np.concatenate([v.values for v in values], axis=1)                                                    # type: ignore[union-attr]
    mark = stamp(about.mark, [stamp(v.values.tobytes()) for v in values], names)                               # type: ignore[union-attr]
    return Examples(x, about.y, about.names, about.aside, None, names, about.title, np.concatenate(asked, axis=1) if all(a is not None for a in asked) else None, mark)      # type: ignore[arg-type]


def chance(z: np.ndarray, goal: str) -> np.ndarray:
    """Answers as chances from 0 to 1."""
    if goal == "one":
        return 1 / (1 + np.exp(-np.clip(z, -60, 60)))
    p = np.exp(z - z.max(axis=1, keepdims=True))
    return p / p.sum(axis=1, keepdims=True)


@block("train", "Network that learns", "Learn", "It finds its own weights from examples",
       choice("goal", "It should", "one", (("one", "Find one kind"), ("all", "Tell all kinds apart"), ("number", "Predict a number"))),
       {"type": "text", "key": "one", "label": "The kind it looks for", "value": "3", "hint": "kinds", "when": {"goal": ["one"]}},
       {"type": "code", "key": "text", "label": "The network", "lang": "learn", "value": HIDDEN},
       number("turns", "Goes through the examples", 20, 1, 60, "times", step=1, least=1, most=500), number("speed", "Size of its steps", 0.01, 0.0005, 0.1, least=1e-6, most=10, log=True),
       number("calm", "Pull on its weights", 0.0001, 0.00001, 0.1, least=0, most=10, log=True),
       takes=_train_ports, presets=(("With a hidden layer", {"text": HIDDEN}), ("Only weights", {"text": LINE}), ("Spiking neurons", {"text": SPIKING, "turns": 8}), ("Learned bends", {"text": CURVES})),
       more="It makes a guess for every example, looks how wrong it was, and changes each weight a little in the direction that would have helped (gradient descent, with the Adam rule). "
            "It never learns from what is set aside: that is the exam, and only the exam counts. The answers of other networks can come in as well, so one network can learn to judge what others say.")
def trained(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    x = as_examples(got["in"])
    goal = s["goal"]
    net = T.Net(s["text"])
    mark = stamp("train", x.mark, goal, s["one"].strip().lower() if goal == "one" else "", s["text"], s["turns"], s["speed"], s["calm"], world.seed)
    done = world.memo.pop(mark, None)
    if done is None:
        done = T.train(net, x, goal, s["one"], int(s["turns"]), s["speed"], calm=s["calm"], seed=world.seed, tell=world.tell)
        done.values = done.says(x.x)                                                                # type: ignore[attr-defined]
        done.panels, done.told, done.notes = _report(done, x)                                       # type: ignore[attr-defined]
    world.memo[mark] = done                                                                          # last in line, so that it is forgotten last
    see: Dict[str, Any] = {}
    look = x.asked if x.asked is not None else x.x[np.flatnonzero(x.aside)[:1]] if x.aside.any() else x.x[:1]       # type: ignore[union-attr]
    asked = done.says(look, see=see)
    outs: Dict[str, Any] = {"answer": Answers(done.values, done.names, x, asked if x.asked is not None else None, goal)}
    shown = list(done.panels)
    for g in done.net.groups:
        if g.level is None:
            continue
        spikes = see[f"spikes {g.name}"][:, 0, :]
        outs[g.name] = Spikes([(np.flatnonzero(spikes[:, i]) + 1) * done.net.dt for i in range(spikes.shape[1])], done.net.look, [f"{g.name} {i + 1}" for i in range(spikes.shape[1])])
        shown.insert(1, P.raster(f"Spikes of {g.name}, looking at {'your drawing' if x.asked is not None else 'one of the exam'}", outs[g.name].trains, names=outs[g.name].names, span=(0, done.net.look)))
    say, big, glow = done.told, "", None
    if x.asked is not None:
        if goal == "number":
            big = f"{float(asked[0, 0]):.3g}"
        else:
            p = chance(asked, goal)[0]
            best = int(p.argmax())
            if goal == "one":
                glow = float(p[0])
                big = f"{'Yes' if glow > 0.5 else 'No'}, {_percent(glow if glow > 0.5 else 1 - glow)}"
            else:
                big = f"{done.names[best]}, {_percent(float(p[best]))}"
                shown.insert(0, P.bars("What it says about your drawing", done.names, p * 100, "%"))
    return Outcome(outs, say, shown, done.notes, big=big, glow=glow)


def _percent(p: float) -> str:
    return "over 99%" if p > 0.995 else f"{p * 100:.0f}%"


def _between(k: int, n: int) -> str:
    """The range in which the real share lies, 95 times out of 100 (Wilson 1927)."""
    if not n:
        return ""
    z, p = 1.96, k / n
    middle, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{(middle - half) * 100:.1f} to {(middle + half) * 100:.1f}%"


def _report(done: T.Trained, x: Examples) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    exam = np.flatnonzero(x.aside) if x.aside.any() else np.arange(len(x.x))                                   # type: ignore[union-attr]
    learned = np.flatnonzero(~x.aside)                                                                          # type: ignore[operator]
    z = done.values[exam]                                                                                       # type: ignore[attr-defined]
    shown: List[Dict[str, Any]] = []
    notes = [f"It learned {done.net.count:,} numbers from {len(learned):,} examples."]
    if not x.aside.any():                                                                                       # type: ignore[union-attr]
        notes.append("Nothing was set aside, so these numbers come from examples it has learned from. They flatter it.")
    if done.goal == "one":
        k = x.names.index(done.names[0])
        true, said = x.y[exam] == k, z[:, 0] > 0
        hit, false = int((true & said).sum()), int((~true & said).sum())
        told = f"Finds {hit} of {int(true.sum())}, {false} false alarm{'s' if false != 1 else ''} in {int((~true).sum()):,}"
        notes.append(f"It finds {hit / max(true.sum(), 1) * 100:.1f}% of them in the exam (the real share lies at {_between(hit, int(true.sum()))}).")
        yes = learned[x.y[learned] == k]
        shown.append(_wanted(done, x, yes, 0, f"What makes it say {done.names[0]}"))
        edges = np.linspace(min(float(np.percentile(z, 0.5)), -1.0), max(float(np.percentile(z, 99.8)), 1.0), 41)
        mid = (edges[1:] + edges[:-1]) / 2
        shown.append(P.xy("Its answers in the exam", [P.line(done.names[0], mid, np.histogram(z[true, 0], edges)[0] / max(true.sum(), 1) * 100, style="steps"),
                                                      P.line("all others", mid, np.histogram(z[~true, 0], edges)[0] / max((~true).sum(), 1) * 100, style="steps")],
                          "answer (above 0 means yes)", "% of the pictures" if x.shape else "%", marks=[{"x": 0, "label": "yes from here"}]))
        wrong = exam[true != said]
        captions = [f"{x.names[int(x.y[i])]}, {'missed' if x.y[i] == k else 'false alarm'}" for i in wrong[:24]]
    elif done.goal == "all":
        guess = z.argmax(axis=1)
        right = int((guess == x.y[exam]).sum())
        told = f"{right / len(exam) * 100:.1f}% right in the exam"
        notes.append(f"{right:,} of {len(exam):,}. The real share lies at {_between(right, len(exam))}. Always saying the most common kind gives {np.bincount(x.y[exam]).max() / len(exam) * 100:.0f}%.")
        shown.append(confusion(x.y[exam], guess, x.names))
        if x.shape:
            grids = [_slope(done, x, learned[x.y[learned] == k][:400], k) for k in range(min(len(x.names), 24))]
            shown.append(P.pictures("What makes it say each one", np.array(grids).reshape(-1, *x.shape), x.names[:24], signed=True, note="Blue points speak for it, red ones against it."))
        wrong = exam[guess != x.y[exam]]
        captions = [f"{x.names[int(x.y[i])]}, said {x.names[int(done.values[i].argmax())]}" for i in wrong[:24]]          # type: ignore[attr-defined]
    else:
        y = x.y[exam].astype(float)
        miss = z[:, 0] - y
        share = 1 - float((miss ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-300))
        told = f"Explains {max(share, 0) * 100:.0f}% in the exam"
        notes.append(f"It is off by {np.abs(miss).mean():.3g} on average.")
        low, high = float(min(y.min(), z.min())), float(max(y.max(), z.max()))
        shown.append(P.xy("Predicted and true", [P.line("", y, z[:, 0], style="dots"), P.line("perfect", [low, high], [low, high], style="dash")], f"true {x.title}", "predicted"))
        shown.append(_wanted(done, x, learned[:400], 0, "What raises the number"))
        wrong, captions = np.empty(0, int), []
    turns = np.arange(len(done.path))
    shown.append(P.xy("While it learned", [P.line("examples it learns from", turns, [p[0] for p in done.path]), *([P.line("exam", turns, [p[1] for p in done.path])] if x.aside.any() else [])],      # type: ignore[union-attr]
                      "times through the examples", "how wrong", log_y=True, note="The exam is only watched here. It changes nothing."))
    last = [p for p in done.path if p[1] == p[1]]
    if len(last) > 3 and last[-1][1] > 1.15 * min(p[1] for p in last) and last[-1][0] < 0.5 * last[-1][1]:
        notes.append("Towards the end the exam got worse while the learning got better: it began to learn the examples by heart. Fewer turns, fewer neurons or more examples help.")
    shown += _cells(done, x)
    if len(wrong) and x.shape:
        shown.append(P.pictures("Where it was wrong", x.x[wrong[:24]].reshape(-1, *x.shape), captions, note=f"{min(24, len(wrong))} of {len(wrong)}."))
    return shown, told, notes


def _slope(done: T.Trained, x: Examples, which: np.ndarray, k: int) -> np.ndarray:
    pick = which if len(which) <= 400 else which[np.linspace(0, len(which) - 1, 400).astype(int)]
    return done.looks_for(x.x[pick], k)


def _wanted(done: T.Trained, x: Examples, which: np.ndarray, k: int, title: str) -> Dict[str, Any]:
    grid = _slope(done, x, which, k)
    if x.shape:
        return P.pictures(title, grid.reshape(1, *x.shape), signed=True, note="How its answer changes when a point gets brighter, on average over the examples. Blue raises it, red lowers it.")
    size = grid * x.x.std(axis=0)
    order = np.argsort(-np.abs(size))[:16]
    names = x.columns or [str(i + 1) for i in range(len(grid))]
    return P.bars(title, [names[i] for i in order], size[order], "change of its answer", note="For a usual step of each (one standard deviation).")


def _cells(done: T.Trained, x: Examples) -> List[Dict[str, Any]]:
    """What the first neurons look at: their weights, as pictures."""
    if not x.shape:
        return []
    for name, w in done.numbers.items():
        if w.ndim == 2 and w.shape[0] == x.x.shape[1] and w.shape[1] > 1:
            order = np.argsort(-np.linalg.norm(w, axis=0))[:40]
            return [P.pictures(f"The weights “{name}” of its neurons", w.T[order].reshape(-1, *x.shape), [str(i + 1) for i in order], signed=True, note=f"{len(order)} of {w.shape[1]}." if w.shape[1] > 40 else "")]
    return []


def confusion(true: np.ndarray, guess: np.ndarray, names: Sequence[str]) -> Dict[str, Any]:
    n = len(names)
    grid = np.zeros((n, n))
    np.add.at(grid, (true.astype(int), guess.astype(int)), 1)
    share = grid / np.maximum(grid.sum(axis=1, keepdims=True), 1) * 100
    return P.heat("What it said for each true one", share, "said", "true", "%", x_names=list(names), y_names=list(names), limits=(0, 100))


@block("decide", "The strongest wins", "Learn", "Asks several networks and takes the surest answer",
       number("least", "Unsure below", 0, 0, 90, "%", least=0, most=99),
       takes=[("in", "answers", ("answers",), True, True)], gives=[("table", "table", ("table",))],
       more="Each network says how sure it is of its own kind. The surest one wins. If they all say no, the answer is “none of them”. The table holds every exam question with the true answer and what they said together.")
def decide(s: Mapping[str, Any], got: Dict[str, List[Arrived]], world: World) -> Outcome:
    values = [a.value for a in got["in"]]
    assert all(isinstance(v, Answers) for v in values)
    about: Examples = values[0].about                                                                       # type: ignore[union-attr]
    if any(v.goal == "number" for v in values):                                                              # type: ignore[union-attr]
        raise FlowError("A predicted number cannot win against kinds. Bring networks that find kinds.")
    if any(not np.array_equal(v.about.y, about.y) or v.about.names != about.names for v in values):          # type: ignore[union-attr]
        raise FlowError("These networks answered about different examples.")
    names = [n for v in values for n in v.names]                                                             # type: ignore[union-attr]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise FlowError(f"Two networks look for {twice[0]}. Give each its own kind.")
    sure = np.concatenate([chance(v.values, v.goal) for v in values], axis=1)                                # type: ignore[union-attr]
    everything = len(names) == len(about.names)
    exam = np.flatnonzero(about.aside) if about.aside.any() else np.arange(len(about.x))                      # type: ignore[union-attr]
    place = np.array([about.names.index(n) for n in names])

    def judge(p: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        best = p.argmax(axis=1)
        top = p.max(axis=1)
        out = place[best]
        none = top < (0.5 if not everything else 0.0)                          # with some kinds missing, all of them may say no
        none |= top < s["least"] / 100
        return np.where(none, len(about.names), out), top

    guess, top = judge(sure[exam])
    known = np.isin(about.y[exam], place)
    truth = np.where(known, about.y[exam], len(about.names)) if not everything else about.y[exam]
    right = int((guess == truth).sum())
    labels = [*about.names, "none of them"]
    told = f"{right / len(exam) * 100:.1f}% of {len(exam):,} right in the exam"
    notes = [f"The real share lies at {_between(right, len(exam))}."]
    if not everything:
        notes.append(f"Nobody looks for {', '.join(n for n in about.names if n not in names)}. There, “none of them” is the right answer.")
    unsure = int((guess == len(about.names)).sum())
    if s["least"] and everything:
        said = guess != len(about.names)
        notes.append(f"{unsure:,} were left open. Of the others, {(guess[said] == truth[said]).mean() * 100:.1f}% are right." if said.any() else "All were left open.")
    used = [i for i in range(len(labels)) if (truth == i).any() or (guess == i).any()]
    small = {k: i for i, k in enumerate(used)}
    shown = [confusion(np.array([small[t] for t in truth]), np.array([small[g] for g in guess]), [labels[i] for i in used])]
    wrong = np.flatnonzero(guess != truth)
    wrong = wrong[np.argsort(-top[wrong])]
    if len(wrong) and about.shape:
        shown.append(P.pictures("Where they were wrong", about.x[exam[wrong[:40]]].reshape(-1, *about.shape), [f"{labels[int(about.y[exam[i]])]}, said {labels[int(guess[i])]}" for i in wrong[:40]],
                                note=f"{min(40, len(wrong))} of {len(wrong)}, the surest mistakes first."))
    out = Table({"true": np.array([labels[int(t)] for t in about.y[exam]]), "said": np.array([labels[int(g)] for g in guess]), "sure": np.round(top, 4)})
    big, glow = "", None
    if all(v.asked is not None for v in values):                                                              # type: ignore[union-attr]
        p = np.concatenate([chance(v.asked, v.goal) for v in values], axis=1)                                 # type: ignore[union-attr]
        g, _ = judge(p)
        big, glow = labels[int(g[0])], float(p.max())
        order = np.argsort(place)
        shown.insert(0, P.bars("How sure each one is", [names[i] for i in order], p[0][order] * 100, "%", line_at=50, line_label="yes from here"))
        if glow < 0.5:
            notes.insert(0, f"None of them is sure about this drawing. {names[int(p.argmax())]} comes nearest, with {_percent(glow)}.")
    return Outcome({"table": out}, told, shown, notes, big=big, glow=glow)
