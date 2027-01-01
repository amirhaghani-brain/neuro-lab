"""Analyses, held against recordings whose answer is known."""

import io
import json
import math
import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from click.testing import CliRunner
from rich.console import Console

from neurolab.core import actions
from neurolab.cli import main
from neurolab.engine.analysis import analyze, decode, panels, sorting
from neurolab.engine.networks import circuit, loop
from neurolab.engine.neurons import electrode
from neurolab.engine import runs
from neurolab.engine.files import example
from neurolab.engine.files.importer import open_recording
from neurolab.engine.files.practice import arm, links, practice, tetrode
from neurolab.engine.recording import Recording, Trace
from neurolab.engine.neurons.simulate import Stimulus, simulate
from neurolab.views.figure import draw_panel, write_svg


def key(rec: Recording, name: str) -> float:
    return next(k[1] for k in rec.meta["key"] if k[0].startswith(name))


def drawn(rec: Recording) -> None:
    """The answer has words, and every panel can be drawn on paper, in the terminal and in the report."""
    assert rec.meta["summary"] and rec.meta["panels"]
    ET.fromstring(write_svg(rec.meta["panels"]))
    console = Console(width=90, file=io.StringIO())
    for panel in rec.meta["panels"]:
        for part in draw_panel(panel, 90):
            console.print(part)
    assert "NaN" not in json.dumps(rec.meta["panels"]) and "Infinity" not in json.dumps(rec.meta["panels"])


# -- one neuron --------------------------------------------------------------------------------------------


def test_the_properties_of_a_known_neuron_are_found() -> None:
    known = {"R": 0.15, "tau_m": 20.0, "v_rest": -70.0}
    sweeps = simulate("lif", 1000, params={**known, "I": np.linspace(-100, 300, 9)}, stimulus=Stimulus("step", start=200, stop=800))
    found = analyze.cell(sweeps)
    assert key(found, "Rest") == pytest.approx(-70, abs=0.2)
    assert key(found, "Input res") == pytest.approx(150, rel=0.03)
    assert key(found, "Time con") == pytest.approx(20, rel=0.05)
    # It fires above 20 mV / 0.15 GOhm = 133 pA, so the first step that makes it fire is 150 pA.
    assert key(found, "Current needed") == pytest.approx(150, abs=1)
    drawn(found)


@pytest.mark.parametrize("noise", [0, 30])
def test_steps_are_found_under_noise(noise: float) -> None:
    sweeps = simulate("lif", 1000, params={"I": np.linspace(-100, 300, 9)}, stimulus=Stimulus("step", start=200, stop=800, noise=noise))
    assert key(analyze.cell(sweeps), "Rest") == pytest.approx(-70, abs=0.3)
    assert "lab analyze cell x" in actions.what_next(sweeps, "x")


def test_a_current_without_steps_is_refused(tmp_path: Path) -> None:
    # The example cell rests at -68 mV. Its current never rests, so the voltage before "the step" says nothing about that.
    restless = open_recording(example.write_example(tmp_path / "cell.csv"))
    others = [simulate("lif", 1000, params={"I": [100.0, 300.0]}, stimulus=Stimulus(shape, start=200, stop=800)) for shape in ("ramp", "sine", "pulses")]
    for rec in (restless, *others):
        with pytest.raises(ValueError, match="needs steps of current"):
            analyze.cell(rec)
        assert "lab analyze cell x" not in actions.what_next(rec, "x")


def test_a_current_from_the_start_hides_the_resting_voltage() -> None:
    with pytest.raises(ValueError, match="flows from the start"):
        analyze.cell(simulate("lif", 500, params={"I": 200.0}))
    assert actions.what_next(simulate("lif", 500), "x") == ["lab fit x"]
    assert key(analyze.cell(simulate("lif", 500, params={"I": [0.0, 200.0]})), "Rest") == pytest.approx(-70, abs=0.2)


def test_the_width_of_a_spike_is_measured_at_half_its_height() -> None:
    dt = 0.02
    t = np.arange(0, 100, dt)
    v = -65 + 100 * np.exp(-0.5 * ((t - 50) / 0.5) ** 2)
    shape = analyze.spike_shape(v, dt, 50.0)
    assert shape is not None
    assert shape["width"] == pytest.approx(0.5 * 2 * math.sqrt(2 * math.log(2)), rel=0.1)


# -- many spikes ---------------------------------------------------------------------------------------------


def chance(rate: float, seconds: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.sort(rng.uniform(0, seconds * 1000, rng.poisson(rate * seconds)))


def test_regular_and_random_firing_are_told_apart() -> None:
    clock, dice = np.arange(10, 60_000, 50.0), chance(20, 60, 1)
    assert analyze.local_variation(np.diff(clock)) == pytest.approx(0, abs=1e-9)
    assert analyze.local_variation(np.diff(dice)) == pytest.approx(1, abs=0.12)
    assert analyze.fano(dice, 60_000, 200) == pytest.approx(1, abs=0.25)
    assert analyze.fano(clock, 60_000, 200) < 0.1
    rec = Recording("two", 60_000, np.concatenate([clock, dice]), np.repeat([0, 1], [clock.size, dice.size]), 2)
    drawn(analyze.trains(rec))


def test_the_two_true_links_are_found_and_no_others() -> None:
    found = analyze.pairs(links())
    drawn(found)
    assert {(q["from"], q["to"], q["sign"] > 0) for q in found.meta["data"]["links"]} == {(0, 1, True), (2, 3, False)}


def test_unlinked_neurons_give_no_links() -> None:
    trains = [chance(8, 200, 10 + k) for k in range(8)]
    rec = Recording("none", 200_000, np.concatenate(trains), np.repeat(np.arange(8), [t.size for t in trains]), 8)
    data = analyze.pairs(rec).meta["data"]
    assert len(data["links"]) <= 1


def test_patterns_of_a_population_are_counted_against_chance() -> None:
    rec = analyze.crowd(arm(30, 60))
    drawn(rec)
    assert "2" in " ".join(rec.meta["summary"])


# -- rhythms ---------------------------------------------------------------------------------------------------


def noise_like_a_brain(seconds: float, dt: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * 1000 / dt)
    f = np.fft.rfftfreq(n, dt / 1000)
    shape = 1 / np.maximum(f, 0.5) ** 0.75
    x = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * shape, n)
    return x / x.std() * 10


def test_a_rhythm_is_found_in_noise_and_noise_alone_has_none() -> None:
    dt, t = 4.0, np.arange(0, 60_000, 4.0)
    plain = np.stack([noise_like_a_brain(60, dt, s) for s in (1, 2)])
    with_alpha = plain + 8 * np.sin(2 * np.pi * 10.5 * t / 1000)
    found = analyze.rhythm(Recording("alpha", 60_000, traces=[Trace("eeg", with_alpha, dt, "uV", ["O1", "O2"])]))
    assert key(found, "Main rhythm") == pytest.approx(10.5, abs=0.5)
    drawn(found)
    nothing = analyze.rhythm(Recording("noise", 60_000, traces=[Trace("eeg", plain, dt, "uV", ["O1", "O2"])]))
    assert not [k for k in nothing.meta["key"] if k[0] == "Main rhythm"]


def test_what_follows_an_event_is_averaged() -> None:
    t = np.arange(0, 60_000, 4.0)
    x = noise_like_a_brain(60, 4.0, 3)[None] * 0.3
    marks = np.arange(1000, 58_000, 1500.0)
    for m in marks:
        x[0] += 20 * np.exp(-0.5 * ((t - m - 300) / 30) ** 2)
    rec = Recording("evoked", 60_000, traces=[Trace("eeg", x, 4.0, "uV", ["Cz"])], meta={"events": [[m, 0, "flash"] for m in marks]})
    found = analyze.trigger(rec)
    drawn(found)
    curve = next(p for p in found.meta["panels"] if p["type"] == "xy")["series"][0]
    assert curve["x"][int(np.nanargmax(np.array(curve["y"], dtype=float)))] == pytest.approx(300, abs=25)


# -- sorting and decoding ------------------------------------------------------------------------------------------


def test_spikes_on_four_wires_are_given_back_to_their_neurons() -> None:
    rec = tetrode(4, 30.0, seed=2)
    rows = sorting.against_truth(sorting.sort(rec).trains(), rec.meta["truth"])
    assert sum(row[-1] > 0.85 for row in rows) >= 3, rows


def test_noise_without_spikes_gives_no_neurons() -> None:
    rng = np.random.default_rng(1)
    rec = Recording("hiss", 20_000, traces=[Trace("extracellular", rng.normal(0, 10, (2, 480_000)), 1 / 24, "uV")])
    with pytest.raises(ValueError):
        sorting.sort(rec)


def test_a_movement_is_followed_and_a_shuffled_one_is_not() -> None:
    rec = arm(40, 60)
    good = decode.movement(rec)
    assert key(good, "Explained") > 50
    drawn(good)
    rng = np.random.default_rng(0)
    rec.spike_ids = rng.permutation(rec.spike_ids)
    rec.spike_times = np.sort(rng.uniform(0, rec.duration, rec.spike_times.size))
    assert key(decode.movement(rec), "Explained") < 10


def two_kinds(strength: float, seed: int = 5) -> Recording:
    """Two electrodes: a 12 Hz rhythm that is stronger on one side before one kind of event."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, 60 * 5000, 8.0)
    x = np.stack([noise_like_a_brain(300, 8.0, seed + k) for k in range(4)])
    events = []
    for k in range(59):
        kind = int(rng.integers(2))
        at = 2000 + 5000 * k
        events.append([float(at), 4000.0, ("left", "right")[kind]])
        inside = (t >= at) & (t < at + 4000)
        x[kind, inside] += strength * np.sin(2 * np.pi * 12 * t[inside] / 1000 + rng.uniform(0, 6))
    return Recording("two kinds", 300_000, traces=[Trace("eeg", x, 8.0, "uV", ["C3", "C4", "Cz", "Pz"])], meta={"events": events})


def test_a_decoder_beats_luck_only_when_there_is_something_to_read() -> None:
    sure = decode.choices(two_kinds(15.0), shuffles=50)
    assert sure.meta["data"]["right"] > 0.9 and sure.meta["data"]["chance"] < 0.05
    drawn(sure)
    unsure = decode.choices(two_kinds(0.0), shuffles=50)
    assert unsure.meta["data"]["right"] < 0.75 and unsure.meta["data"]["chance"] > 0.02
    assert "luck" in " ".join(unsure.meta["summary"])


def test_information_is_counted_as_it_should_be() -> None:
    assert decode.bits(1.0, 2) == pytest.approx(1)
    assert decode.bits(0.5, 2) == pytest.approx(0, abs=1e-9)
    assert decode.bits(1.0, 8) == pytest.approx(3)


# -- stimulation ------------------------------------------------------------------------------------------------------


def test_a_nerve_answers_electrodes_as_nerves_do() -> None:
    fibre, pulse = electrode.Fibre(), electrode.Pulse()
    base = electrode.threshold(fibre, pulse)
    assert 0.05 < base < 1.0  # mA, at 1 mm
    assert electrode.threshold(fibre, electrode.Pulse("anodic")) > 3 * base
    assert electrode.threshold(electrode.Fibre(distance=2), pulse) > 2.5 * base
    assert electrode.threshold(electrode.Fibre(diameter=5), pulse) > 1.3 * base
    assert electrode.threshold(fibre, electrode.Pulse(width=0.02)) > 1.5 * base
    assert electrode.velocity(fibre) == pytest.approx(57, abs=10)  # m/s: about 6 for each um


def test_rheobase_and_chronaxie_follow_their_definition() -> None:
    widths = np.geomspace(0.01, 100, 60)
    base, half = electrode.rheobase(widths, 3.0 * (1 + 0.5 / widths))
    assert base == pytest.approx(3.0, rel=0.02) and half == pytest.approx(0.5, rel=0.05)
    assert electrode.weiss(widths, 3.0 * (1 + 0.5 / widths)) == pytest.approx((3.0, 0.5))
    assert math.isnan(electrode.rheobase(np.array([1.0, 2.0]), np.array([1.0, 1.0]))[1])


def test_the_limits_for_charge_are_shannons() -> None:
    ok = electrode.safety(0.1, 0.1, 6.0)  # 10 nC on 6 mm2
    assert ok["safe"] and ok["charge"] == pytest.approx(0.01)
    edge = electrode.safety(ok["most"], 0.1, 6.0)
    assert edge["k"] == pytest.approx(electrode.SHANNON)
    assert not electrode.safety(2 * ok["most"], 0.1, 6.0)["safe"]
    assert not electrode.safety(0.1, 0.1, 0.001)["safe"]  # 10 nC is too much for a microelectrode


def test_a_silent_neuron_and_a_pulse_that_is_too_short_do_not_break_the_report() -> None:
    drawn(electrode.nerve(electrode.Fibre(distance=0.1), electrode.Pulse(), area=0.001))


def test_the_device_finds_the_phase_from_the_past_alone() -> None:
    dt, t = 0.5, np.arange(0, 4000, 0.5)
    heard = np.sin(2 * np.pi * 20 * t / 1000)
    device = loop.PhaseStimulator(["E"], ["E"], 20.0, phase=0.0)
    device.begin(dt, t.size)
    for k in range(t.size):
        device.step(k, float(heard[k]))
    late = np.array([p for p in device.pulses if p > 1000])
    assert late.size == pytest.approx(60, abs=2)  # one in each wave
    phase = np.degrees(np.angle(np.exp(1j * (2 * np.pi * 20 * late / 1000 - np.pi / 2))))
    assert np.abs(phase).max() < 25


def test_stimulation_is_compared_with_random_moments() -> None:
    rec = loop.closed_loop(circuit.read_circuit(actions.examples()["beta"]), phases=4, duration=1000, repeats=1)
    drawn(rec)
    assert "random" in json.dumps(rec.meta["panels"])


def test_practice_recordings_are_the_same_every_time() -> None:
    a, b, c = practice("practice/arm:10"), practice("practice/arm:10"), practice("practice/arm:10:2")
    np.testing.assert_array_equal(a.spike_times, b.spike_times)
    assert a.units == 10 and a.spike_times.size != c.spike_times.size
    with pytest.raises((ValueError, KeyError, LookupError)):
        practice("practice/nothing")
    assert all(np.diff(t).min() > 1.9 for t in a.trains() if t.size > 1)


def test_an_answer_survives_being_saved(tmp_path: Path) -> None:
    rec = analyze.trains(arm(6, 16))
    again = Recording.load(rec.save(tmp_path / "a.npz"))
    assert again.meta["summary"] == rec.meta["summary"] and len(again.meta["panels"]) == len(rec.meta["panels"])
    head, rows = panels.as_columns(again.meta["panels"])
    assert head and rows


def test_an_axis_of_powers_has_marks_you_can_read() -> None:
    from neurolab.views.figure import ticks_for

    def marks(low: float, high: float) -> list:
        return [text for _, text in ticks_for(np.log10(low), np.log10(high), 5, True)]

    assert marks(2, 65) == ["2", "5", "10", "20", "50"]
    assert marks(0.1, 100) == ["0.1", "1", "10", "100"]
    assert len(marks(3, 4)) >= 3


def test_one_analysis_can_follow_another(workspace: Path) -> None:
    def lab(*words: str) -> str:
        done = CliRunner().invoke(main, ["-w", str(workspace), *words])
        assert done.exit_code == 0, done.output
        return done.output

    lab("sort", "practice/tetrode")
    lab("analyze", "trains", "last")
    said = lab("analyze", "pairs", "last", "--neuron", "0", "--neuron", "1")
    assert "practice/tetrode: sorted" in said  # not the analysis that came in between
    newest = runs.list_runs(workspace / "results")[0]
    assert " last" not in newest.info["command"] and newest.info["command"].endswith("--neuron 0 --neuron 1")
    lab(*shlex.split(newest.info["command"])[1:])  # so it can be done again at any time
    sheet = workspace / "units.csv"
    lab("export", "4", str(sheet))
    assert open_recording(sheet).units == 7


def test_the_next_step_fits_what_is_in_the_file() -> None:
    def next_for(name: str) -> list:
        return [c.split(" practice")[0] for c in actions.what_next(practice(name), name)]

    assert next_for("practice/tetrode") == ["lab sort"]
    assert next_for("practice/links") == ["lab analyze trains", "lab analyze pairs"]
    assert "lab decode" in next_for("practice/arm")
    waves = Recording("eeg", 1000.0, traces=[Trace("signal", np.zeros((4, 160)), 6.25, "uV")])
    assert actions.what_next(waves, "a.edf") == ["lab analyze rhythm a.edf"]
    assert actions.what_next(simulate("lif", 200), "x")[0] == "lab fit x"
