"""Recordings: reading files, fitting, saving, comparing, exporting."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from neurolab.core.actions import Request, checks_for, fit_as_run, read_number, read_sweep, read_time, run_request
from neurolab.engine.files.example import TRUTH, write_example
from neurolab.engine.files.export import brian2_script, write_signals, write_spikes
from neurolab.engine.analysis.fit import CannotFit, _read_spike_shape, _solve_membrane, coincidence, fit
from neurolab.engine.files.importer import CannotRead, list_recordings, open_recording
from neurolab.engine.recording import Recording, Trace
from neurolab.engine.runs import compare, find_run, list_runs, rerun, save_run
from neurolab.engine.neurons.simulate import Stimulus, simulate
from neurolab.engine.analysis.trust import identical

TRAIN = np.array([12.5, 40.0, 71.25, 99.0, 140.5, 180.0])


def table(path: Path, head: str, *columns: np.ndarray) -> Path:
    np.savetxt(path, np.column_stack(columns), delimiter=",", header=head, comments="", fmt="%.8g")
    return path


def test_spike_times_in_seconds_become_milliseconds(tmp_path: Path) -> None:
    rec = open_recording(table(tmp_path / "s.csv", "time (s),neuron", TRAIN / 1000, np.array([0, 1, 0, 1, 0, 1])))
    assert rec.units == 2
    np.testing.assert_allclose(rec.spike_times, TRAIN)


def test_voltage_in_volts_with_a_current(tmp_path: Path) -> None:
    made = simulate("adex", 300, preset="tonic")
    volts, amps = made.trace("voltage"), made.trace("current")
    file = table(tmp_path / "v.csv", "t [ms],Vm [V],I [nA]", volts.times, volts.data[0] / 1000, amps.data[0] / 1000)
    rec = open_recording(file)
    assert rec.trace("current").data.max() == pytest.approx(amps.data.max(), rel=1e-4)
    assert rec.trace("voltage").data.min() == pytest.approx(volts.data.min(), rel=1e-4)
    assert abs(rec.spike_times.size - made.spike_times.size) <= 1


@pytest.mark.parametrize("ending", [".npy", ".npz", ".txt", ".tsv", ".mat"])
def test_other_file_kinds(tmp_path: Path, ending: str) -> None:
    path = tmp_path / f"spikes{ending}"
    if ending == ".npy":
        np.save(path, TRAIN)
    elif ending == ".npz":
        np.savez(path, spikes=TRAIN)
    elif ending == ".mat":
        pytest.importorskip("scipy.io").savemat(path, {"spikes": TRAIN})
    else:
        np.savetxt(path, TRAIN, delimiter="\t")
    np.testing.assert_allclose(open_recording(path, kind="spikes", time_unit="ms").spike_times, TRAIN)


@pytest.mark.parametrize("content", ["", "hello\n", "a,b\nx,y\n", "\x00\x01\x02"])
def test_files_without_numbers_are_explained(tmp_path: Path, content: str) -> None:
    (tmp_path / "bad.csv").write_text(content)
    with pytest.raises(CannotRead):
        open_recording(tmp_path / "bad.csv")


def test_a_saved_array_cannot_run_code(tmp_path: Path) -> None:
    np.save(tmp_path / "trap.npy", np.array([{"a": 1}], dtype=object), allow_pickle=True)
    with pytest.raises(ValueError):
        open_recording(tmp_path / "trap.npy")


def test_recordings_are_found_and_other_files_are_not(workspace: Path) -> None:
    for name in ("data/a.abf", "data/deep/b.csv", "data/README.txt", "c.npy", "requirements.txt", "models/d.csv"):
        (workspace / name).parent.mkdir(exist_ok=True, parents=True)
        (workspace / name).write_text("1")
    assert [p.name for p in list_recordings(workspace)] == ["c.npy", "a.abf", "b.csv"]


# -- fits ---------------------------------------------------------------------------


def test_coincidence_measures_what_it_should() -> None:
    assert coincidence(TRAIN, TRAIN, 200) == pytest.approx(1)
    assert coincidence(TRAIN + 3, TRAIN, 200) == pytest.approx(1)
    assert coincidence(TRAIN + 10, TRAIN, 200) < 0.3
    assert coincidence(np.array([]), TRAIN, 200) <= 0


def test_a_known_neuron_is_found_again() -> None:
    rng = np.random.default_rng(0)
    drive = Trace("current", 260 + 90 * np.convolve(rng.standard_normal(15_000), np.ones(60) / np.sqrt(60), "same"), 0.1, "pA")
    truth = simulate("lif", 1500, params={"tau_m": 14.0, "R": 0.12}, waveform=drive)
    found = fit(truth, "lif", effort=0.5)
    assert found.scores["exam"] > 0.8
    saved, extra = fit_as_run(found, "cell.csv")
    assert saved.units == 2 and extra["split"] == found.split


def test_the_membrane_of_an_adapting_neuron_is_measured_well(tmp_path: Path) -> None:
    """Fatigue is the hard part: it once came out up to three times too strong."""
    rec = open_recording(write_example(tmp_path / "cell.csv"))
    v, i = rec.trace("voltage"), rec.trace("current").data[0]
    shape = _read_spike_shape(v.data[0], v.dt, rec.spike_times)
    found = _solve_membrane(v.data[0], i, v.dt, rec.spike_times, *shape, True)
    for name, within in {"C": 0.03, "g_L": 0.05, "a": 0.15, "tau_w": 0.1, "b": 0.05}.items():
        assert found[name] == pytest.approx(TRUTH[name], rel=within), name
    for name in ("E_L", "V_T"):
        assert found[name] == pytest.approx(TRUTH[name], abs=1.0), name


def test_a_perfect_fit_to_a_dull_recording_is_not_trusted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Under a constant current the spikes are easy to copy, and say little about the neuron."""
    monkeypatch.setattr("neurolab.engine.analysis.trust.COPIES", 1)
    dull = simulate("adex", 700, params={**TRUTH, "I": 600.0})
    saved, _ = fit_as_run(fit(dull, "adex", effort=0.4), "dull.csv")
    marks = {c.name: c for c in checks_for(saved)}
    assert marks["Spikes on time"].ok
    assert not marks["Values not pinned down"].ok


def test_spike_times_alone_never_pin_down_a_neuron() -> None:
    saved, _ = fit_as_run(fit(Recording.from_spikes(TRAIN, duration=200), "lif", effort=0.2), "spikes.csv")
    assert [c.name for c in checks_for(saved)] == ["Values not pinned down"]


def test_too_few_spikes_are_refused() -> None:
    with pytest.raises(CannotFit, match="at least 4"):
        fit(Recording.from_spikes([1.0, 2.0], duration=100), "lif")


# -- runs ---------------------------------------------------------------------------


@pytest.mark.parametrize("ask", [
    Request("izhikevich", "chattering", duration=100), Request("adex", sweep=("I", [200.0, 500.0]), duration=100),
    Request("hh", duration=40, stimulus=Stimulus("ramp")), Request("network", params={"neurons": 200}, duration=50),
    Request("brain", duration=200, silence=["left precentral"], split=True),
    Request("lif", duration=100, stimulus=Stimulus("noise", noise=50), seed=7)], ids=lambda a: a.model)
def test_a_saved_run_can_be_repeated_exactly(ask: Request, tmp_path: Path) -> None:
    run = save_run(run_request(ask), tmp_path)
    assert identical(rerun(run.load()), run.load())
    assert run.info["command"].startswith(f"lab sim {ask.model}")
    assert run.report.read_text(encoding="utf-8").startswith("<!doctype html>")


def test_a_run_that_a_script_changed_on_the_way_says_so() -> None:
    from neurolab.engine.brains.program import Brain

    b = Brain(seed=1)

    @b.at(50)
    def stop(ms: float) -> None:
        b["left precentral"].silence()

    out = b.run(100)
    with pytest.raises(ValueError, match="run the script again"):
        rerun(out)


def test_runs_are_found_by_number_name_and_last(tmp_path: Path) -> None:
    from datetime import datetime

    for k, name in enumerate(("first", "second"), 1):
        save_run(Recording.from_spikes(TRAIN, duration=200, name=name), tmp_path, now=datetime(2026, 1, k))
    (tmp_path / "junk").mkdir()
    (tmp_path / "junk" / "run.json").write_text("{broken")
    assert [r.title for r in list_runs(tmp_path)] == ["second", "first"]
    assert find_run(tmp_path, "2").title == find_run(tmp_path, "fir").title == "first"
    assert find_run(tmp_path, "last").title == "second"
    with pytest.raises(LookupError, match="1 to 2"):
        find_run(tmp_path, "9")


def test_two_runs_in_the_same_second_are_both_kept(tmp_path: Path) -> None:
    from datetime import datetime

    rec = Recording.from_spikes(TRAIN, duration=200)
    folders = {save_run(rec, tmp_path, now=datetime(2026, 1, 1)).folder for _ in range(3)}
    assert len(folders) == 3


def test_names_from_a_file_cannot_break_out_of_the_report(tmp_path: Path) -> None:
    nasty = "</script><script>alert(1)</script>"
    page = save_run(Recording.from_spikes(TRAIN, duration=200, name=nasty), tmp_path).report.read_text(encoding="utf-8")
    assert nasty not in page and "<script>alert" not in page


def test_nothing_personal_is_written_down(tmp_path: Path) -> None:
    run = save_run(simulate("lif", 50), tmp_path)
    known = json.loads((run.folder / "run.json").read_text())
    assert set(known["made_with"]) == {"neurolab", "python", "numpy", "system"}
    assert str(tmp_path) not in run.report.read_text(encoding="utf-8") + json.dumps(known)


def test_comparing_says_what_changed() -> None:
    rows = {r["name"]: r for r in compare(simulate("lif", 300, params={"I": 300}), simulate("lif", 300, params={"I": 400}))}
    assert rows["Spikes"]["change"] > 0
    assert rows["Spike timing match (1 is identical)"]["b"] < 1


def test_tables_can_be_read_back(tmp_path: Path) -> None:
    rec = simulate("adex", 300, params={"I": [400, 600]})
    write_spikes(rec, tmp_path / "s.csv")
    back = open_recording(tmp_path / "s.csv")
    assert back.units == 2 and back.unit_labels == ["neuron 0", "neuron 1"]
    np.testing.assert_allclose(back.spike_times, rec.spike_times, atol=1e-3)
    write_signals(rec, tmp_path / "v.csv")
    assert open_recording(tmp_path / "v.csv").trace("voltage").data.shape[0] == 2


def test_a_label_cannot_become_a_spreadsheet_formula(tmp_path: Path) -> None:
    rec = Recording.from_spikes(TRAIN, duration=200)
    rec.unit_labels = ["=1+1"]
    write_spikes(rec, tmp_path / "s.csv")
    assert ",=1+1" not in (tmp_path / "s.csv").read_text()


@pytest.mark.parametrize("model, preset", [("lif", "steady"), ("izhikevich", "regular"), ("adex", "adapting"), ("hh", "warm")])
def test_the_brian2_script_gives_the_same_spikes(model: str, preset: str, workspace: Path) -> None:
    pytest.importorskip("brian2")
    rec = simulate(model, 150, preset=preset)
    script = workspace / "models" / "same.py"
    script.write_text(brian2_script(rec), encoding="utf-8")
    subprocess.run([sys.executable, str(script)], check=True, capture_output=True, cwd=workspace, timeout=120,
                   env={**os.environ, "NEUROLAB_WORKSPACE": str(workspace), "PYTHONPATH": os.pathsep.join(sys.path)})
    theirs = list_runs(workspace / "results")[0].load()
    assert theirs.spike_times.size == rec.spike_times.size
    np.testing.assert_allclose(theirs.spike_times, rec.spike_times, atol=1.0)


# -- values typed by people -----------------------------------------------------------


def test_times_and_sweeps() -> None:
    assert [read_time(t) for t in ("500", "500ms", "2s", "1.5 s")] == [500, 500, 2000, 1500]
    assert read_sweep("I=0:500:6") == ("I", [0, 100, 200, 300, 400, 500])
    assert read_sweep("I=1,2,4") == ("I", [1, 2, 4])
    for bad in ("I", "I=", "I=a:b:3", "I=0:1:0", "I=nan"):
        with pytest.raises(ValueError):
            read_sweep(bad)
    with pytest.raises(ValueError):
        read_number("inf")


# -- results from other simulators -------------------------------------------------------


def test_arrays_from_any_script(workspace: Path) -> None:
    import neurolab

    neurolab.save(TRAIN, title="spikes", workspace=workspace)
    volts = simulate("adex", 200, preset="tonic").trace("voltage")
    neurolab.save(volts.times, volts.data[0], title="voltage", workspace=workspace)
    neurolab.save(np.eye(10), dt=2.0, title="raster", workspace=workspace)
    runs = {r.title: r.load() for r in list_runs(workspace / "results")}
    assert runs["spikes"].spike_times.size == TRAIN.size
    assert runs["voltage"].trace("voltage") is not None and runs["voltage"].spike_times.size > 5
    assert runs["raster"].units == 10
    with pytest.raises(TypeError, match="do not know"):
        neurolab.save(object(), workspace=workspace)
    json.loads((list_runs(workspace / "results")[0].folder / "run.json").read_text())


def test_brian2_monitors() -> None:
    b2 = pytest.importorskip("brian2")
    import neurolab

    b2.prefs.codegen.target = "numpy"
    group = b2.NeuronGroup(2, "dv/dt = (1.2 - v) / (10*ms) : 1", threshold="v > 1", reset="v = 0", method="exact")
    spikes, volts = b2.SpikeMonitor(group), b2.StateMonitor(group, "v", record=True)
    b2.Network(group, spikes, volts).run(100 * b2.ms)
    rec = neurolab.recording(spikes, volts)
    assert rec.units == 2 and rec.spike_times.size == spikes.num_spikes
    assert rec.duration == pytest.approx(100)


def test_neo_segments() -> None:
    neo = pytest.importorskip("neo")
    import quantities as pq

    import neurolab

    segment = neo.Segment()
    segment.spiketrains.append(neo.SpikeTrain(TRAIN / 1000 * pq.s, t_stop=0.2 * pq.s))
    np.testing.assert_allclose(neurolab.recording(segment).spike_times, TRAIN)


def test_snntorch_rasters() -> None:
    torch = pytest.importorskip("torch")
    import neurolab

    raster = torch.zeros(20, 3)
    raster[4, 1] = raster[9, 1] = 1
    rec = neurolab.recording(raster, dt=1.0)
    assert rec.units == 3 and rec.train(1).size == 2
