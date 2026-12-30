"""Neurons from equations, networks from files, and what phase planes and bifurcations say about them."""

from pathlib import Path

import numpy as np
import pytest
from conftest import write

from neurolab.core import actions
from neurolab.engine.networks import circuit, maps
from neurolab.engine.analysis import dynamics
from neurolab.engine.language import library
from neurolab.engine.neurons.cells import MODELS
from neurolab.engine.language.custom import from_text
from neurolab.engine.language.formula import FormulaError
from neurolab.engine.neurons.simulate import simulate

LEAKY = """
equations = \"\"\"
dv/dt = (E - v + R*I) / tau
\"\"\"
threshold = "v > -50"
reset = "v = -65"
refractory = 2
[start]
v = "E"
[parameters]
I = 250
E = -70
R = 0.1
tau = 10
"""


def network(text: str, name: str = "test", folder: Path | None = None) -> dict:
    return circuit.complete(circuit.read_toml(text, name) if hasattr(circuit, "read_toml") else {}, name, folder)


# -- equations -----------------------------------------------------------------------------------------


def test_a_neuron_written_as_equations_agrees_with_the_exact_solution() -> None:
    rec = simulate(from_text(LEAKY, "mine"), 200)
    # Time from E to the threshold of 20 mV with a drive of 25 mV, then the same from the reset at 5 mV.
    first, later = 10 * np.log(25 / 5), 2 + 10 * np.log(20 / 5)
    assert rec.spike_times[0] == pytest.approx(first, abs=0.02)
    np.testing.assert_allclose(np.diff(rec.spike_times), later, atol=0.03)


@pytest.mark.parametrize("name", list(MODELS))
def test_the_equations_shown_for_a_built_in_model_are_the_ones_it_runs(name: str) -> None:
    ours, theirs = simulate(name, 150, dt=0.005), simulate(library.as_equations(name), 150, dt=0.005)
    assert abs(ours.spike_times.size - theirs.spike_times.size) <= 1
    n = min(ours.spike_times.size, theirs.spike_times.size, 4)
    assert n > 0
    np.testing.assert_allclose(ours.spike_times[:n], theirs.spike_times[:n], atol=0.5)


@pytest.mark.parametrize("name", [n for n in library.names() if n not in MODELS])
def test_every_neuron_of_the_library_runs_with_each_preset(name: str) -> None:
    model = library.find_model(name)
    for preset in ["", *[p.name for p in model.presets]]:
        rec = simulate(model, 200, preset=preset)
        assert np.isfinite(rec.traces[0].data).all()


@pytest.mark.parametrize("change, words", [
    (("E - v", "E - w"), "w"),
    (("dv/dt", "dx/dt"), "dv/dt"),
    (("(E - v + R*I) / tau", "__import__('os').system('ls')"), ""),
    (("(E - v + R*I) / tau", "v.real"), ""),
    (("(E - v + R*I) / tau", "[v for v in (1,)]"), ""),
    (("(E - v + R*I) / tau", "open"), "open"),
    (("(E - v + R*I) / tau", "expp(v)"), "exp"),
    (("I = 250", "J = 250"), "I"),
    (("threshold", "treshold"), "threshold"),
    (("R = 0.1", "R = \"big\""), "number"),
])
def test_what_is_wrong_in_a_model_file_is_said_and_nothing_else_is_run(change: tuple, words: str) -> None:
    with pytest.raises((ValueError, FormulaError)) as error:
        simulate(from_text(LEAKY.replace(*change), "mine"), 10)
    assert words in str(error.value)


def test_a_power_tower_is_not_calculated() -> None:
    with pytest.raises(ValueError):
        simulate(from_text(LEAKY.replace("(E - v + R*I) / tau", "9**9**9**9"), "mine"), 10)


# -- networks ------------------------------------------------------------------------------------------

ONE_SYNAPSE = """
time = 60
dt = 0.01
[groups.A]
neuron = "lif"
count = 1
scatter = 0
params = { v_th = 1000 }
[inputs.S]
times = [10]
[synapses.x]
from = "S"
to = "A"
kind = "current"
decay = 5
weight = 20
delay = 3
each = 1
[record]
voltage = 1
"""


def test_one_synapse_gives_the_voltage_that_theory_gives() -> None:
    rec = circuit.simulate_circuit(network(ONE_SYNAPSE))
    trace = rec.trace("voltage") or rec.traces[0]
    v, t = trace.data[0], trace.times
    tau, decay, peak = 10.0, 5.0, 20.0 * 0.1  # R = 0.1 GOhm
    s = np.maximum(t - 13.0, 0)
    want = -70 + peak * decay / (tau - decay) * (np.exp(-s / tau) - np.exp(-s / decay))
    assert v[t < 12.9].std() < 1e-9 and v[t < 12.9].mean() == pytest.approx(-70)
    np.testing.assert_allclose(v, want, atol=0.03)


def test_the_same_seed_gives_the_same_network_and_a_weight_changes_nothing_but_itself() -> None:
    spec = actions.examples()["starter"]
    spec = circuit.read_circuit(spec)
    a, b, c = (circuit.simulate_circuit(spec, duration=200, seed=s) for s in (1, 1, 2))
    np.testing.assert_array_equal(a.spike_times, b.spike_times)
    assert a.spike_times.size > 50 and a.spike_times.size != c.spike_times.size
    assert circuit.change(spec, {"EE.weight": 2})["synapses"]["EE"]["weight"] == 2
    assert spec["synapses"]["EE"]["weight"] == 1.0


@pytest.mark.parametrize("name", list(actions.examples()))
def test_every_example_network_runs_and_fires(name: str) -> None:
    rec = circuit.simulate_circuit(circuit.read_circuit(actions.examples()[name]), duration=300)
    assert rec.spike_times.size > 10


@pytest.mark.parametrize("before, after, words", [
    ('receptor = "ampa"', 'receptor = "amba"', "ampa"),
    ("chance", "chanse", "chance"),
    ('from = "E"', 'from = "X"', "X"),
    ("count = 400", "count = -5", "count"),
    ("weight = 1.0", "weight = \"strong\"", "weight"),
])
def test_what_is_wrong_in_a_network_file_is_said(before: str, after: str, words: str, tmp_path: Path) -> None:
    text = actions.examples()["starter"].read_text().replace(before, after)
    with pytest.raises((ValueError, KeyError)) as error:
        circuit.simulate_circuit(circuit.read_circuit(write(tmp_path / "models" / "bad.toml", text)), duration=20)
    assert words in str(error.value)


def test_a_synapse_grows_when_it_speaks_first_and_shrinks_when_it_speaks_last() -> None:
    text = """
time = 1000
[groups.A]
neuron = "lif"
count = 1
scatter = 0
[inputs.S]
times = [{times}]
[inputs.push]
times = [{push}]
[synapses.learns]
from = "S"
to = "A"
kind = "kick"
weight = 1
each = 1
delay = 0.1
learn = {{ rule = "stdp", max = 5 }}
[synapses.drive]
from = "push"
to = "A"
kind = "kick"
weight = 40
each = 1
delay = 0.1
[record]
weights = true
"""
    push = np.arange(50, 950, 100)

    def grown(lag: float) -> float:
        spec = network(text.format(times=", ".join(f"{t - lag:g}" for t in push), push=", ".join(f"{t:g}" for t in push)))
        rec = circuit.simulate_circuit(spec)
        weights = next(t for t in rec.traces if "weight" in t.name.lower())
        return float(weights.data[0, -1] - weights.data[0, 0])

    assert grown(5) > 0.001 and grown(-5) < -0.001


# -- phase planes and bifurcations -----------------------------------------------------------------------


def test_the_bifurcations_of_morris_and_lecar_are_where_the_textbook_puts_them() -> None:
    # Rinzel & Ermentrout 1998: a Hopf point near 94 in the first set, and a saddle-node near 40 in the second.
    _, hopf = dynamics.follow(dynamics.setting("morris-lecar"), "I", 0, 250)
    assert [t.kind for t in hopf] == ["Hopf", "Hopf"]
    assert hopf[0].at == pytest.approx(93.86, abs=0.1) and hopf[1].at == pytest.approx(212.0, abs=0.5)
    _, fold = dynamics.follow(dynamics.setting("morris-lecar", "class-1"), "I", 0, 100)
    assert min(t.at for t in fold if t.kind == "saddle-node" and t.at > 0) == pytest.approx(39.96, abs=0.1)


def test_equilibria_stand_still_and_hodgkin_huxley_loses_its_rest_at_the_known_current() -> None:
    s = dynamics.setting("hh", params={"I": 5})
    (rest,) = dynamics.equilibria(s)
    assert "stable" in rest["kind"] and "unstable" not in rest["kind"]
    _, turns = dynamics.follow(dynamics.setting("hh"), "I", 0, 180)
    assert turns[0].kind == "Hopf" and turns[0].at == pytest.approx(9.78, abs=0.05)
    assert max(t.at for t in turns) == pytest.approx(154.5, abs=1.0)


def test_a_phase_plane_and_a_bifurcation_diagram_can_be_drawn_and_told() -> None:
    plane = dynamics.phase(dynamics.setting("fitzhugh-nagumo"))
    assert plane.meta["kind"] == "analysis" and plane.meta["panels"]
    shown = dynamics.bifurcation(dynamics.setting("morris-lecar", "class-1"), "I", 30, 60, count=9, duration=300)
    assert "saddle-node" in " ".join(shown.meta["summary"])


def test_a_map_agrees_with_single_runs() -> None:
    rec = dynamics.neuron_map("lif", ("I", [100, 250, 400]), ("tau_m", [10, 20]), measure="rate", duration=400)
    grid = np.array(rec.meta["data"]["grid"], dtype=float)
    assert grid.shape == (2, 3)
    assert grid[0, 0] == 0
    one = simulate("lif", 400, params={"I": 400, "tau_m": 20})
    assert grid[1, 2] == pytest.approx(one.spike_times.size / 0.4, abs=6)


def test_sensitivity_finds_what_matters() -> None:
    rec = dynamics.sensitivity("lif", duration=400)
    assert rec.meta["panels"] and rec.meta["summary"]


def test_a_wide_map_of_a_network(workspace: Path) -> None:
    kind = actions.find_kind("starter")
    rec = maps.wide_map(kind, ("IE.weight", [1, 8]), ("noise.rate", [1000, 3000]), duration=150)
    assert rec.meta["kind"] == "analysis"
