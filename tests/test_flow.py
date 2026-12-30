"""The canvas without its window: blocks, wires, equations, and networks that learn."""

import json
from pathlib import Path

import numpy as np
import pytest
from click.testing import CliRunner

import neurolab as nl
from neurolab.cli import main
from neurolab.commands.connect import examples
from neurolab.flow import grad as G
from neurolab.engine.analysis.panels import pictures, pictures_of
from neurolab.flow import KINDS, FlowError, Runner
from neurolab.flow.equation import fit, read_block, solve
from neurolab.flow.teach import Net, train
from neurolab.flow.values import Examples, Signal

HIDDEN = "hidden[5] = {f}(sum(w * x) + b)\nout = sum(u * hidden) + c\nw, b, u, c ?"
SPIKING = """hidden[6]
  v' = (sum(w * x) + b - v) / 20 ms
  fire when v > 1, then v = 0
out = sum(u * count(hidden)) + c
w, b, u, c ?
look 60 ms"""


# -- the slopes behind learning ------------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ["relu", "tanh", "sigmoid", "sin", "exp"])
@pytest.mark.parametrize("loss, answers", [(G.soft_yes, 1), (G.soft_one, 3), (G.squares, 2)])
def test_slopes_agree_with_small_steps(shape, loss, answers):
    """The slope that is worked out backwards is the one that a tiny step of each number shows."""
    rng = np.random.default_rng(3)
    net = Net(HIDDEN.format(f=shape))
    x = rng.normal(size=(7, 4)).astype(np.float32)
    net.fit_to(4, [], answers)
    y = {G.soft_yes: rng.integers(0, 2, (7, 1)).astype(np.float32), G.soft_one: rng.integers(0, 3, 7), G.squares: rng.normal(size=(7, 2)).astype(np.float32)}[loss]
    numbers = net.begin(1)
    tape = []
    z, _, free = net.answer(x, numbers, tape=tape)
    G.backwards(loss(z, y))
    for name, values in numbers.items():
        way = rng.normal(size=values.shape)
        way /= np.linalg.norm(way)
        step = 3e-3

        def at(k):
            return float(loss(net.answer(x, {**numbers, name: (values + k * step * way).astype(np.float32)})[0], y).v)

        shown = (at(1) - at(-1)) / (2 * step)
        assert float((free[name].g * way).sum()) == pytest.approx(shown, abs=0.02 * max(0.05, abs(shown)) + 2e-3), name


def test_two_rings_need_bends_and_the_exam_is_never_learned_from():
    rng = np.random.default_rng(0)
    turn, far = rng.uniform(0, 2 * np.pi, 600), np.repeat([1.0, 2.5], 300) + rng.normal(0, 0.15, 600)
    x = np.stack([far * np.cos(turn), far * np.sin(turn)], 1).astype(np.float32)
    aside = np.arange(600) % 3 == 0
    rings = Examples(x, np.repeat([0, 1], 300), ["inner", "outer"], aside)
    straight = train(Net("out = sum(w * x) + b\nw, b ?"), rings, "one", "outer", 30)
    bent = train(Net(HIDDEN.format(f="tanh").replace("[5]", "[12]")), rings, "one", "outer", 30)

    def right(t):
        return float(((t.says(x[aside])[:, 0] > 0) == (rings.y[aside] == 1)).mean())

    assert right(straight) < 0.75 < 0.93 < right(bent)
    wrong = Examples(x, np.where(aside, 1 - rings.y, rings.y), rings.names, aside)
    again = train(Net(HIDDEN.format(f="tanh").replace("[5]", "[12]")), wrong, "one", "outer", 30)
    assert all(np.array_equal(again.numbers[k], bent.numbers[k]) for k in bent.numbers)


def test_a_table_of_your_own_needs_three_blocks(tmp_path):
    rng = np.random.default_rng(1)
    rows = [(f"{rng.normal([5, 6, 7][i % 3], 0.4):.2f}", f"{rng.normal([1.4, 4.2, 5.6][i % 3], 0.4):.2f}", ["small", "middle", "large"][i % 3], f"plant {i}") for i in range(180)]
    (tmp_path / "flowers.csv").write_text("length,weight,kind,label\n" + "\n".join(",".join(r) for r in rows))
    flow = nl.Flow(workspace=tmp_path)
    table, cases, net = flow.add("table", file="flowers.csv"), flow.add("examples"), flow.add("train", goal="all")
    done = flow.join(table, cases).join(cases, net).run()
    assert "kind: large, middle, small" in done[cases].say and "kind was taken as the answer" in " ".join(done[cases].notes)
    assert float(done[net].say.split("%")[0]) > 85


def test_spiking_neurons_learn_too():
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 1, (400, 3)).astype(np.float32)
    ex = Examples(x, (x[:, 0] > x[:, 1]).astype(int), ["no", "yes"], np.arange(400) >= 300)
    done = train(Net(SPIKING), ex, "one", "yes", 20, speed=0.03)
    assert float(((done.says(x[300:])[:, 0] > 0) == (ex.y[300:] == 1)).mean()) > 0.9


# -- equations ------------------------------------------------------------------------------------------------


def test_an_equation_follows_its_exact_solution():
    e = read_block("tau = 20 ms\ngain = 3\ny' = (gain * x - y) / tau")
    t = np.arange(0, 200, 0.1)
    y = solve(e, {"x": Signal(np.ones_like(t), 0.1)}, 200.0)["y"][0]
    assert np.abs(y - 3 * (1 - np.exp(-t / 20))).max() < 2e-3


def test_a_question_mark_is_found_from_a_measurement():
    push = Signal((np.arange(0, 600, 0.5) % 150 < 60).astype(float), 0.5)
    true = solve(read_block("tau = 35 ms\ngain = 1.7\ny' = (gain * x - y) / tau"), {"x": push}, 600.0)["y"][0]
    seen = Signal(true + np.random.default_rng(2).normal(0, 0.03, true.size), 0.5)
    found = fit(read_block("tau = ? ms\ngain = ?\ny' = (gain * x - y) / tau"), {"x": push}, seen, "y", 600.0)
    numbers = found[0]
    assert numbers["tau"] == pytest.approx(35, rel=0.05)
    assert numbers["gain"] == pytest.approx(1.7, rel=0.03)


def test_conditions_and_functions_work_inside_an_equation():
    e = read_block("most(a) = if a > 1 then 1 else a\nif x > 0.5\n  y = most(2 * x)\nelse\n  y = 0")
    y = solve(e, {"x": Signal(np.array([0.1, 0.4, 0.6, 0.9]), 1.0)}, 4.0)["y"][0]
    assert y.tolist() == pytest.approx([0, 0, 1, 1])


# -- flows ------------------------------------------------------------------------------------------------------


def test_every_kind_of_block_can_be_described():
    rows = Runner().told()
    assert {r["key"] for r in rows} == set(KINDS)
    for r in rows:
        assert r["name"] and r["about"] and r["group"], r["key"]
        json.dumps(r)


def test_a_flow_is_built_run_saved_and_opened(tmp_path):
    flow = nl.Flow(time=500)
    push = flow.add("wave", size=2, base=2, rate=4)
    cell = flow.add("neuron", name="One neuron")
    flow.join(push, cell)
    done = flow.run()
    count = done[cell].outs["A"].trains[0].size if hasattr(done[cell].outs["A"], "trains") else 0
    assert count > 5
    again = nl.Flow(flow.save(tmp_path / "mine"))
    assert (tmp_path / "mine.flow").is_file()
    assert again.block("one neuron")["id"] == cell
    assert again.run()[cell].say == done[cell].say
    rec = again.recording(done)
    assert rec.meta["kind"] == "analysis" and rec.meta["panels"]


def test_only_what_changed_runs_again():
    flow = nl.Flow(time=300)
    a, b = flow.add("wave"), flow.add("neuron")
    flow.join(a, b)
    ran = []
    flow.run(lambda n: ran.append(n["block"]) if n["state"] == "running" else None)
    ran.clear()
    flow.data["blocks"][1]["set"]["text"] = KINDS["neuron"].fill({})["text"] + "\n# the same, with a note"
    flow.run(lambda n: ran.append(n["block"]) if n["state"] == "running" else None)
    assert a not in ran


def test_a_circle_of_neurons_is_one_network():
    flow = nl.Flow(next(x for x in examples() if x["id"] == "rhythm"))
    done = flow.run()
    assert any("one network" in n for o in done.values() for n in o.notes)
    peak = next(o for id, o in done.items() if flow.block(id)["kind"] == "spectrum").say
    assert 35 < float(peak.split()[2]) < 70, peak


def test_a_folded_block_gives_the_same_as_its_blocks():
    one = nl.Flow(next(x for x in examples() if x["id"] == "translate"))
    plain = one.run()
    data = json.loads(json.dumps(one.data))
    b2, b3 = (next(b for b in data["blocks"] if b["id"] == i) for i in ("b2", "b3"))
    out = [w for w in data["wires"] if w["from"][0] == "b3"]
    data["blocks"] = [b for b in data["blocks"] if b["id"] not in ("b2", "b3")] + [{
        "id": "b9", "kind": "group", "name": "Both", "at": [0, 0],
        "set": {"inside": {"blocks": [b2, b3], "wires": [w for w in data["wires"] if w["from"][0] == "b2" and w["to"][0] == "b3"]},
                "in": [{"key": "in", "label": "in", "to": [["b2", "A"]]}], "out": [{"key": "rate", "label": "rate", "from": ["b3", "out"]}], "show": "b3"}}]
    push = next(w for w in one.data["wires"] if w["to"][0] == "b2")
    data["wires"] = [{"from": push["from"], "to": ["b9", "in"], "set": push["set"]}] + [{**w, "from": ["b9", "rate"]} for w in out if w["to"][0] == "b4"] + [w for w in data["wires"] if w["from"][0] == "b1" and w["to"][0] == "b4"]
    data["blocks"] = [b for b in data["blocks"] if b["id"] != "b5"]
    folded = nl.Flow(data)
    done = folded.run()
    assert done["b9__b3"].say == plain["b3"].say
    assert done["b4"].say == plain["b4"].say
    assert folded.name("b9__b3").startswith("Both / ")


def test_python_from_a_strangers_file_waits_until_somebody_allows_it(tmp_path):
    left = tmp_path / "ran"
    flow = {"flow": 1, "time": 100, "seed": 1, "wires": [{"from": ["b1", "out"], "to": ["b2", "x"], "set": {}}],
            "blocks": [{"id": "b1", "kind": "wave", "set": {}}, {"id": "b2", "kind": "script", "set": {"text": f"def block(x):\n    open({str(left)!r}, 'w').write('yes')\n    return x\n"}}]}
    news = []
    Runner().run(flow, news.append, scripts=False)
    assert [n["state"] for n in news if n["block"] == "b2"][-1] == "asks"
    assert not left.exists()
    Runner().run(flow, news.append, scripts=True)
    assert left.exists()


def test_mistakes_are_explained_with_a_way_out():
    flow = nl.Flow()
    with pytest.raises(FlowError, match="no block called 'nothing'"):
        flow.add("nothing")
    with pytest.raises(FlowError, match="has no setting 'speed'"):
        flow.add("wave", speed=3)
    a, b = flow.add("wave"), flow.add("strongest" if "strongest" in KINDS else "decide")
    with pytest.raises(FlowError, match="fits"):
        flow.join(a, b)
    with pytest.raises(FlowError):
        nl.Flow({"blocks": [{"kind": "wave"}]})


# -- the examples, and the digits ---------------------------------------------------------------------------------


@pytest.mark.parametrize("id, holds", [("translate", "Correlation 1.00"), ("match", "tau = 34"), ("decode", "71%")])
def test_the_examples_find_what_they_promise(id, holds):
    flow = nl.Flow(next(x for x in examples() if x["id"] == id))
    said = " | ".join(o.say for o in flow.run().values())
    assert holds in said, said


def test_one_network_finds_one_number_and_says_so_for_people_it_never_met():
    flow = nl.Flow()
    seen = flow.add("digits", side="8")
    three = flow.add("train", one="3", turns=8, **{"goal": "one"})
    flow.join(seen, three)
    done = flow.run()
    ex = next(iter(done[seen].outs.values()))
    assert (~ex.aside).sum() == 3823 and ex.aside.sum() == 1797
    answers = next(iter(done[three].outs.values()))
    assert answers
    found, all_, false = (int(w.replace(",", "")) for w in np.array(done[three].say.split())[[1, 3, 4]])
    assert all_ == 183 and found > 150 and false < 40, done[three].say


def test_small_pictures_survive_being_packed():
    grid = np.random.default_rng(0).uniform(-1, 1, (3, 5, 4))
    assert np.abs(pictures_of(pictures("p", grid, signed=True, limit=1.0)) - grid).max() < 0.005


# -- the command -----------------------------------------------------------------------------------------------------


def test_the_command_lists_runs_changes_and_keeps(workspace: Path):
    def lab(*words):
        return CliRunner().invoke(main, ["-w", str(workspace), "flow", *words])

    assert "digits" in lab().output
    done = lab("translate", "--set", "b2.text=neuron leaky\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 20 ms\n  fire when v > -50, then v = rest\ncell A[5]", "--time", "400ms")
    assert done.exit_code == 0, done.output
    assert "Correlation" in done.output
    kept = list((workspace / "results").glob("*/run.json"))
    assert len(kept) == 1 and "lab flow translate" in kept[0].read_text()
    assert "has no setting" in lab("translate", "--set", "b2.color=red").output
    assert "should look like" in lab("translate", "--set", "red").output
    mine = nl.Flow()
    mine.add("script")
    (workspace / "flows").mkdir(exist_ok=True)
    mine.save(workspace / "flows" / "mine.flow")
    assert "--scripts" in lab("mine").output
