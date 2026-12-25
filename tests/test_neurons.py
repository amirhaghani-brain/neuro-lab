"""Whole neurons with their branches, and the language in which equations become neurons."""

import numpy as np
import pytest

import neurolab as nl
from neurolab.engine.language import neuro
from neurolab.engine.neurons.cable import Cell
from neurolab.engine.language.grammar import NeuroError
from neurolab.engine.neurons.morph import APICAL, BASAL, SOMA, Shape, cut, grow

# -- the tree and its equations ------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["granule", "basket", "pyramidal"])
def test_the_tree_solver_gives_what_a_full_solution_gives(name) -> None:
    cell = Cell(name)
    tree, n = cell.links(), len(cell)
    rng = np.random.default_rng(1)
    own, y = rng.uniform(0.5, 80, n), rng.normal(size=n)
    full = np.zeros((n, n))
    full[tree.a, tree.b] = full[tree.b, tree.a] = -tree.g
    full[np.diag_indices(n)] = own - full.sum(axis=1)
    solve = tree.solver(own)
    assert solve(y) == pytest.approx(np.linalg.solve(full, y), abs=1e-12)
    assert solve.diagonal() == pytest.approx(np.diag(np.linalg.inv(full)), abs=1e-12)
    assert tree.flow(y) == pytest.approx(full @ y - own * y, abs=1e-8)
    assert tree.height < 4 * np.log2(n)          # thin: the work grows with the size, not with its square


def test_a_passive_branch_follows_cable_theory() -> None:
    # A sealed cylinder: V(x) / V(0) = cosh((L - x) / lambda) / cosh(L / lambda), lambda = sqrt(a Rm / 2 Ri)  (Rall 1959)
    radius, long, steps = 1.0, 800.0, 400
    x = np.linspace(0, long, steps + 1)
    shape = Shape("line", np.column_stack([np.zeros_like(x), np.zeros_like(x), x]), np.full(len(x), radius), np.arange(-1, steps), np.array([SOMA] + [BASAL] * steps))
    cell = Cell(shape, channels="passive", longest=4.0)
    v = cell.links().solver(cell.density["leak"] * cell.area * 10).columns(np.array([0]))[:, 0]
    reach = np.sqrt(radius * 1e-4 / 2 / (cell.density["leak"][5] * cell.inside)) * 1e4
    at = cell.pieces.path[1:] + 0.0
    assert v[1:] / v[0] == pytest.approx(np.cosh((long - at) / reach) / np.cosh(long / reach), rel=0.01)


def test_grown_cells_are_as_large_as_real_ones() -> None:
    # Published totals for all dendrites, in mm: rat layer 5 (Hay 2011), mouse layer 2/3 (Mohan 2015), guinea pig Purkinje,
    # cat motor neuron and rat granule cell (Fiala & Harris 1999), rat stellate (Luebke 2000), rat basket (Kubota 2011).
    known = {"pyramidal": (12.5, 17.4), "small pyramidal": (4.3, 6.3), "purkinje": (8.0, 10.5), "motor": (42, 62), "granule": (2.6, 3.8), "stellate": (1.5, 2.2), "basket": (2.7, 4.3)}
    for name, (low, high) in known.items():
        for seed in (1, 2):
            shape = grow(name, seed)
            total = shape.lengths[np.isin(shape.part, (BASAL, APICAL))].sum() / 1000
            assert low < total < high, (name, seed, total)
            assert (shape.parent[1:] < np.arange(1, len(shape))).all()
            assert len(cut(shape)) < 3000


def test_a_spike_starts_in_the_axon_and_blocking_sodium_stops_it() -> None:
    cell = Cell("stellate").inject(0.3, start=5, stop=40).watch("axon start")
    rec = cell.run(45)
    assert 1 <= len(rec.spike_times) <= 12
    body, start = rec.traces[0].data
    assert np.argmax(start > -10) < np.argmax(body > -10)
    assert body.max() < 50 and body.min() > -95
    assert not len(Cell("stellate").inject(0.3, start=5, stop=40).block("sodium").run(45).spike_times)


def test_the_steps_are_small_enough() -> None:
    def spikes(dt: float) -> np.ndarray:
        return Cell("granule").inject(0.2, start=2, stop=30).run(32, dt=dt).spike_times

    coarse, fine = spikes(0.025), spikes(0.005)
    assert len(coarse) == len(fine) and np.abs(coarse - fine).max() < 0.6


# -- Neuro ---------------------------------------------------------------------------------------------------

LEAKY = """
neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 20 ms
  fire when v > -50, then v = rest
"""


def test_a_program_fires_when_its_equation_says() -> None:
    # From rest to threshold: tau ln(RI / (RI - 15))
    rec = nl.neuro(LEAKY + "cell A\npush A with 2\nrun 300 ms\nstep 0.01 ms\n")
    gaps = np.diff(rec.spike_times)
    assert gaps == pytest.approx(np.full(len(gaps), 20 * np.log(20 / 5)), abs=0.05)


def test_units_loops_choices_and_functions_are_understood() -> None:
    text = """
size = 3
twice(x) = 2 * x
neuron one
  v' = (rest - v + gain*I) / tau
  rest = -65 mV, tau = 0.02 s
  if v > -55
    gain = twice(7)
  else
    gain = 8
  fire when v > -50, then v = rest
for k in 1 to 2
  cell one layer{k}[size]
layer1 -> layer2  strength 20 mV  one to one  delay 2 ms
push layer1 with 3
run 200 ms
"""
    program = neuro.compile_text(text)
    assert set(program.spec["groups"]) == {"layer1", "layer2"}
    rec = program.run()
    first, second = (rec.spike_times[rec.spike_ids == k] for k in (0, 3))
    assert len(first) > 3 and len(second) > 3
    assert second[0] == pytest.approx(first[0] + 2, abs=0.2)


@pytest.mark.parametrize("text, line, word", [
    (LEAKY + "cel A\n", 5, "mean cell"),
    (LEAKY + "cell A\nA -> C strength 2 mV\n", 6, "C"),
    ("neuron a\n  v' = (rest - v + I) / tau\n  tau = 5 ms\n  fire when v > 1, then v = 0\ncell a A\n", 2, "rest"),
    ("neuron a\n  v' = __import__('os')\n  fire when v > 1, then v = 0\ncell a A\n", 2, ""),
])
def test_a_mistake_names_its_line_and_what_was_meant(text, line, word) -> None:
    with pytest.raises(NeuroError) as told:
        nl.neuro(text)
    assert told.value.line == line and word in str(told.value)
