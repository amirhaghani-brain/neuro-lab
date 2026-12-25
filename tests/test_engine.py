"""The engine: does it agree with theory, and does it do what it says?"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from neurolab.engine.brains import brain
from neurolab.engine.neurons.cells import MODELS, get_model
from neurolab.engine.analysis.measure import describe, find_bursts, measure, measure_train
from neurolab.engine.networks.network import simulate_network
from neurolab.engine.recording import Recording, Trace
from neurolab.engine.neurons.simulate import LiveCell, Stimulus, simulate
from neurolab.engine.analysis.trust import ENGINE_CHECKS, check_data, check_run, identical
from neurolab.engine.runs import rerun

SCENE = Path(brain.__file__).parents[2] / "studio" / "static" / "scene"


@pytest.mark.parametrize("check", ENGINE_CHECKS, ids=lambda c: c.__name__.strip("_"))
def test_engine_agrees_with_theory(check) -> None:
    result = check()
    assert result.ok, result.detail


def test_the_original_example_still_fires_seven_times() -> None:
    # The LIF neuron that `sim.py` and the notebook use: 250 pA for 100 ms.
    rec = simulate("lif", 100, params={"I": 250, "t_ref": 0, "tau_m": 10, "R": 0.1, "v_rest": -70, "v_th": -50, "v_reset": -70})
    assert rec.spike_times.size in (6, 7)


@pytest.mark.parametrize("model", list(MODELS))
def test_same_seed_same_result_and_another_seed_another_one(model: str) -> None:
    noisy = Stimulus(noise=0.3 * get_model(model).param("I").high)
    a, b, c = (simulate(model, 100, stimulus=noisy, seed=s) for s in (3, 3, 4))
    assert identical(a, b) and not identical(a, c)


@pytest.mark.parametrize("model", list(MODELS))
def test_a_sweep_equals_single_runs(model: str) -> None:
    values = np.linspace(*[getattr(get_model(model).param("I"), k) for k in ("low", "high")], 4)
    together = simulate(model, 80, params={"I": values})
    for i, value in enumerate(values):
        np.testing.assert_allclose(together.train(i), simulate(model, 80, params={"I": value}).train(0), atol=1e-9)


@pytest.mark.parametrize("model", list(MODELS))
def test_every_preset_runs_in_the_live_page_too(model: str) -> None:
    for preset in get_model(model).presets:
        cell = LiveCell(model, preset.name)
        volts, _ = cell.run(60.0)
        assert volts.size == 120 and np.isfinite(volts).all()
        cell.poke()
        cell.run(5.0)


def test_what_cannot_be_simulated_is_refused_with_advice() -> None:
    with pytest.raises(KeyError, match="It has: "):
        simulate("lif", 100, params={"current": 3})
    with pytest.raises(ValueError, match="duration"):
        simulate("lif", -5)
    with pytest.raises(ValueError, match="dt"):
        simulate("lif", 100, dt=2.0)
    with pytest.raises(ValueError, match="finite"):
        simulate("lif", 100, params={"I": float("nan")})
    with pytest.raises(ValueError, match="different lengths"):
        simulate("lif", 100, params={"I": [1, 2], "tau_m": [1, 2, 3]})


def test_noise_does_not_depend_on_the_time_step() -> None:
    rates = [simulate("lif", 20_000, params={"I": 190}, stimulus=Stimulus(noise=120), dt=dt, traces=False).spike_times.size
             for dt in (0.1, 0.05)]
    assert abs(rates[0] - rates[1]) < 5 * np.sqrt(rates[0])


# -- measurements -----------------------------------------------------------------


def test_regular_and_random_trains_are_told_apart() -> None:
    regular = np.arange(10, 1000, 20.0)
    random = np.sort(np.random.default_rng(1).uniform(0, 5000, 250))
    assert measure_train(regular, 1000)["pattern"] == "tonic"
    assert measure_train(regular, 1000)["isi_cv"] == pytest.approx(0, abs=1e-9)
    assert measure_train(random, 5000)["pattern"] == "irregular"
    assert measure_train(random, 5000)["isi_cv"] == pytest.approx(1, abs=0.15)


def test_bursts_are_found() -> None:
    train = np.concatenate([start + np.arange(5) * 3.0 for start in range(0, 1000, 100)])
    assert [b.size for b in find_bursts(train)] == [5] * 10
    assert measure_train(train, 1000)["pattern"] == "bursting"


def test_silence_and_a_single_spike_have_words_too() -> None:
    assert describe(Recording.from_spikes([], duration=100)) == ["The recording is empty."]
    assert "never fires" in describe(simulate("lif", 100, preset="silent"))[0]
    assert measure(Recording.from_spikes([5.0], duration=100))["neurons"][0]["spikes"] == 1


# -- trust ------------------------------------------------------------------------


def test_a_coarse_time_step_is_caught() -> None:
    rough = simulate("izhikevich", 400, preset="chattering", dt=1.0)
    assert any(c.mark != "pass" for c in check_run(rough, rerun))


def test_a_healthy_run_passes() -> None:
    assert {c.mark for c in check_run(simulate("adex", 200, preset="adapting"), rerun)} == {"pass"}


def test_spoiled_recordings_are_caught() -> None:
    t = np.arange(0, 1000, 0.1)
    volts = np.clip(-60 + 30 * np.sin(t / 8), None, -40)
    assert "Clipping" in {c.name for c in check_data(Recording("x", 1000, traces=[Trace("voltage", volts, 0.1, "mV")])) if not c.ok}
    mixed = Recording.from_spikes(np.sort(np.concatenate([np.arange(5, 1000, 10.0), np.arange(5.4, 1000, 10.0)])), duration=1000)
    assert "One neuron per unit" in {c.name for c in check_data(mixed) if not c.ok}
    drifting = Recording.from_spikes(np.concatenate([np.arange(1, 500, 5.0), np.arange(500, 1000, 50.0)]), duration=1000)
    assert "Steady over time" in {c.name for c in check_data(drifting) if not c.ok}


# -- network and brain --------------------------------------------------------------


def test_network_repeats_and_reports_both_groups() -> None:
    a, b = (simulate_network(100, params={"neurons": 500}, seed=2) for _ in range(2))
    assert identical(a, b)
    assert [name for name, *_ in a.groups] and measure(a)["population"]["rate_hz"] > 0


def test_brain_regions_match_the_anatomy() -> None:
    assert len(brain.regions()) == 76
    left = {r.name for r in brain.regions() if r.side == "L"}
    assert left == {r.name for r in brain.regions() if r.side == "R"} == set(brain.roles())
    # The left half has negative x in this space.
    assert all((r.center[0] < 0) == (r.side == "L") for r in brain.regions())


def test_brain_names_can_be_typed_loosely() -> None:
    assert brain.find_region("left precentral").side == "L"
    with pytest.raises(KeyError, match="[Rr]egion"):
        brain.find_region("left nonsense")
    with pytest.raises(KeyError, match="Did you mean left thalamus"):
        brain.find_region("left tahlamus")


def test_silenced_region_stays_silent() -> None:
    index = brain.find_region("left precentral").index
    rec = brain.simulate_brain(500, lesions=["left precentral"])
    assert np.ptp(rec.trace("activity").data[index]) == 0
    assert np.ptp(rec.trace("activity").data[index + 1]) > 0


def test_a_wiring_file_of_the_wrong_size_is_refused(tmp_path: Path) -> None:
    np.save(tmp_path / "w.npy", np.eye(5))
    with pytest.raises(ValueError, match="76"):
        brain.read_connectome(tmp_path / "w.npy")


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_browser_brain_equals_the_python_one(tmp_path: Path) -> None:
    """Started alike and without noise, the page and the engine must take the same path."""
    from neurolab.views.alone import brain_model

    data, n = brain_model(), len(brain.regions())
    params = brain.resolve("rest", {"noise": 0.0})
    data["presets"][0]["params"] = params
    data["wiring"] = brain.balance(brain.sketch_connectome()).ravel().tolist()
    rng = np.random.default_rng(1)
    start = [(18.0 + rng.uniform(-3, 3, n)).tolist(), (12.0 + rng.uniform(-3, 3, n)).tolist()]
    settle = int(round(min(2000.0 / params["tempo"], 8000.0)))
    (tmp_path / "in.json").write_text(json.dumps({"model": data, "start": start, "steps": settle + 1000, "settle": settle}))
    script = f"""
      const {{BrainEngine}} = require({json.dumps(str(SCENE / 'brain_engine.js'))});
      const I = JSON.parse(require('fs').readFileSync({json.dumps(str(tmp_path / 'in.json'))})), e = new BrainEngine(I.model, 1), out = [];
      I.start.forEach((row, k) => row.forEach((v, i) => e.y[k + 1][i] = v)); e.fill();
      for (let s = 0; s < I.steps; s++) {{ if (s >= I.settle && (s - I.settle) % 4 === 0) out.push(Array.from({{length: e.n}}, (_, r) => e.read(r))); e.advance(); }}
      console.log(JSON.stringify(out));"""
    page = np.array(json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)).T
    engine = brain.simulate_brain(1000, params={"noise": 0.0}).trace("activity").data
    np.testing.assert_allclose(page, engine, atol=1e-6)
