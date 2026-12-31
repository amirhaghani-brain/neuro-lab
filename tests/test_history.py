"""How a result was made: what is kept about it, what is said when something is not known, and what is never looked at."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from click.testing import CliRunner

from neurolab.cli import main
from neurolab.engine import history
from neurolab.engine.files.example import write_example
from neurolab.engine.files.importer import CannotRead, open_recording
from neurolab.engine.runs import list_runs
from neurolab.studio import history as page
from neurolab.studio.recordings import Recordings
from test_studio import Window


def lab(workspace, *words):
    done = CliRunner().invoke(main, ["-w", str(workspace), *map(str, words)])
    assert done.exit_code == 0, done.output
    return done.output


def newest(workspace):
    return list_runs(workspace / "results")[0]


def sha(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


@pytest.fixture
def cell(workspace):
    """A recording of the person, and one answer about it."""
    file = workspace / "data" / "my cell.csv"
    file.parent.mkdir(exist_ok=True)
    write_example(file)
    lab(workspace, "analyze", "trains", "data/my cell.csv")
    return file


@pytest.fixture
def window(workspace):
    it = Window(workspace)
    yield it
    it.close()


# -- what is kept --------------------------------------------------------------------------------------------------


def test_a_result_names_what_it_was_made_from(workspace, cell):
    kept = newest(workspace).info["inputs"]
    assert kept == [{"path": "data/my cell.csv", "kind": "file", "sha256": sha(cell), "bytes": cell.stat().st_size}]


def test_a_file_from_elsewhere_is_known_by_its_name_only(workspace, tmp_path_factory):
    away = tmp_path_factory.mktemp("somebody") / "cell.csv"
    write_example(away)
    lab(workspace, "analyze", "trains", away)
    row = newest(workspace).info["inputs"][0]
    assert row["path"] == "cell.csv" and row["sha256"] == sha(away)
    assert history.state_of(row, workspace)["state"] == "unknown"                # nobody knows whether it is still there


def test_a_link_to_another_disk_is_a_file_of_the_project(workspace, tmp_path_factory):
    disk = tmp_path_factory.mktemp("disk") / "raw.csv"
    write_example(disk)
    (workspace / "data").mkdir(exist_ok=True)
    (workspace / "data" / "raw.csv").symlink_to(disk)
    lab(workspace, "analyze", "trains", "data/raw.csv")
    row = newest(workspace).info["inputs"][0]
    assert row["path"] == "data/raw.csv" and history.state_of(row, workspace)["state"] == "same"


def test_a_file_is_read_once_for_its_fingerprint(workspace, cell, monkeypatch):
    first = history.fingerprint(cell)
    monkeypatch.setattr(history.hashlib, "sha256", lambda *_: pytest.fail("it was read again"))
    assert history.fingerprint(cell) == first


def test_practice_recordings_have_a_name_and_no_fingerprint(workspace):
    lab(workspace, "analyze", "pairs", "practice/links:4")
    assert newest(workspace).info["inputs"] == [{"path": "practice/links:4", "kind": "practice", "sha256": "", "bytes": 0}]


def test_the_command_that_is_kept_makes_the_same_result(workspace, cell):
    """Settings that a command does not write down itself are added, and names with spaces stay whole."""
    lab(workspace, "analyze", "trains", "data/my cell.csv", "--threshold", "-10")
    first = newest(workspace)
    assert first.info["command"] == "lab analyze trains 'data/my cell.csv' --threshold -10"
    import shlex

    lab(workspace, *shlex.split(first.info["command"])[1:])
    assert newest(workspace).folder != first.folder and newest(workspace).info["numbers"] == first.info["numbers"]


# -- what is said about it later --------------------------------------------------------------------------------------


def state(workspace):
    return page.told(workspace, run=newest(workspace).folder.name)["steps"][-1]["inputs"][0]["state"]


def test_a_recording_that_changed(workspace, cell):
    assert state(workspace) == "same"
    text = cell.read_text()
    cell.write_text(text.replace("0", "1", 1))                                   # the same size, other content
    assert state(workspace) == "changed"
    cell.write_text(text)                                                        # and back again
    assert state(workspace) == "same"
    cell.write_text(text + text.splitlines()[-1] + "\n")
    assert state(workspace) == "changed"


def test_a_recording_that_is_gone(workspace, cell):
    cell.unlink()
    told = page.told(workspace, run=newest(workspace).folder.name)
    assert told["start"]["here"] is False and told["steps"][0]["inputs"][0]["state"] == "gone"


def test_an_old_result_is_told_from_its_command(workspace, cell):
    run = newest(workspace)
    info = {k: v for k, v in run.info.items() if k != "inputs"}
    (run.folder / "run.json").write_text(json.dumps(info))
    step = page.told(workspace, file="data/my cell.csv")["steps"][0]
    assert not step["kept_inputs"] and step["inputs"][0]["path"] == "data/my cell.csv" and step["inputs"][0]["state"] == "unknown"
    assert "fingerprint was not kept (made before 0.5.1)" in page.script(workspace, run=run.folder.name)["text"]
    # "last" could have been any result, so nothing is made up.
    info["command"] = "lab analyze trains last"
    (run.folder / "run.json").write_text(json.dumps(info))
    told = page.told(workspace, run=run.folder.name)
    assert told["start"]["kind"] == "run" and told["steps"][0]["inputs"] == []


def chain(workspace):
    lab(workspace, "sort", "practice/tetrode:3:2")
    first = newest(workspace)
    lab(workspace, "analyze", "trains", "last")
    return first, newest(workspace)


def test_a_result_made_from_another_result(workspace):
    first, second = chain(workspace)
    assert second.info["command"] == f"lab analyze trains {first.folder.name}"
    assert second.info["inputs"][0]["sha256"] == sha(first.folder / "recording.npz")
    told = page.told(workspace, run=second.folder.name)
    assert told["start"]["path"] == "practice/tetrode:3:2" and [s["id"] for s in told["steps"]] == [first.folder.name, second.folder.name]
    assert told["steps"][1]["up"] == told["steps"][0]["key"]


def test_a_removed_step_leaves_no_hole(workspace):
    first, second = chain(workspace)
    aside = workspace / "results" / ".removed"
    aside.mkdir()
    first.folder.rename(aside / first.folder.name)
    told = page.told(workspace, run=second.folder.name)
    assert told["start"]["path"] == "practice/tetrode:3:2" and [s["removed"] for s in told["steps"]] == [True, False]
    assert told["steps"][1]["inputs"][0]["state"] == "same"


def test_settings_are_those_that_differ_from_the_usual(workspace, cell):
    from neurolab.studio.forms import settings

    lab(workspace, "fit", "data/my cell.csv", "--model", "lif", "--effort", "0.2", "--seed", "1")
    step = page.told(workspace, run=newest(workspace).folder.name)["steps"][-1]
    assert {s["name"]: (s["value"], s["usual"]) for s in step["settings"]} == {"model": (["lif"], "adex"), "effort": (["0.2"], 1.0)}
    assert step["seed"] == 1 and step["question"] == "Which model neuron behaves like mine?"
    assert settings("lab no-such-command x --y 1") == [] and settings("") == [] and settings('lab fit "open') == []


# -- the steps as a text ------------------------------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a shell")
def test_the_script_makes_the_same_again(workspace, cell, tmp_path_factory):
    lab(workspace, "sort", "practice/tetrode:3:2")
    lab(workspace, "analyze", "trains", "last")
    lab(workspace, "export", "last", workspace / "table.csv")
    before = [r.info["numbers"] for r in list_runs(workspace / "results")]
    text = page.script(workspace, run=newest(workspace).folder.name)["text"]
    assert "neurolab " in text and "numpy " in text and "SHA-256" in text
    mine = page.script(workspace, file="data/my cell.csv")["text"]
    assert sha(cell) in mine
    # Somewhere else, with only the recording: the same numbers come out.
    new = tmp_path_factory.mktemp("again")
    (new / "data").mkdir()
    shutil.copy(cell, new / "data")
    programs = tmp_path_factory.mktemp("bin")
    (programs / "lab").write_text(f'#!/bin/sh\nexec "{sys.executable}" -m neurolab -w "{new}" "$@"\n')
    (programs / "lab").chmod(0o755)
    env = {**os.environ, "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}", "NEUROLAB_WORKSPACE": str(new)}
    for script in (mine, text):
        done = subprocess.run(["sh", "-s"], input=script, cwd=new, env=env, text=True, capture_output=True)
        assert done.returncode == 0, done.stdout + done.stderr
    assert [r.info["numbers"] for r in list_runs(new / "results")] == before
    # It stops where the recording is another one.
    (new / "data" / "my cell.csv").write_text("time (ms),spikes\n1,1\n")
    assert subprocess.run(["sh", "-s"], input=mine, cwd=new, env=env, text=True, capture_output=True).returncode != 0


def test_a_file_in_exports_is_not_overwritten(workspace, cell):
    run = newest(workspace).folder.name
    first = page.keep(workspace, run=run)["path"]
    assert page.keep(workspace, run=run)["path"] == first
    (workspace / first).write_text("mine")
    assert page.keep(workspace, run=run)["path"] != first and (workspace / first).read_text() == "mine"


# -- who may ask for what ---------------------------------------------------------------------------------------------------


OUT = ["../secret.csv", "/etc/passwd", "~/x.csv", "data/../../x.csv"]


@pytest.mark.parametrize("path", OUT)
def test_nothing_outside_the_workspace_is_looked_at(workspace, window, path):
    from urllib.parse import quote

    (workspace.parent / "secret.csv").write_text("1,2\n")
    assert window.json(f"/api/history?file={quote(path)}")[0] == 403
    assert window.json(f"/api/recording?path={quote(path)}")[0] == 403
    assert window.json("/api/history/keep", {"file": path})[0] == 403


def test_a_result_of_a_stranger_cannot_point_outside(workspace, cell):
    """A packed project may say anything in its run.json."""
    run = newest(workspace)
    secret = workspace.parent / "secret.csv"
    secret.write_text("1,2\n")
    for path in ("../secret.csv", str(secret)):
        run.info["inputs"] = [{"path": path, "kind": "file", "sha256": sha(secret), "bytes": 4}]
        (run.folder / "run.json").write_text(json.dumps(run.info))
        assert state(workspace) == "unknown"
    run.info["inputs"] = [{"path": "results/../../secret", "kind": "run", "sha256": sha(secret), "bytes": 4}]
    (run.folder / "run.json").write_text(json.dumps(run.info))
    assert state(workspace) == "unknown"


@pytest.mark.parametrize("command", ["lab open x; touch bad", "touch bad", "lab open $(touch bad)", "lab open x\ntouch bad", "lab open `touch bad` > bad", "lab open 'x"])
def test_a_script_calls_nothing_but_neurolab(workspace, cell, command, tmp_path_factory):
    """Its words come from run.json, and a result can come from a stranger."""
    run = newest(workspace)
    line = "x\ntouch bad"
    run.info.update(command=command, title=line, summary=[line], notes=[line], inputs=[{"path": line, "kind": "file", "sha256": "", "bytes": 0, "why": line}],
                    exports=[{"path": line, "command": command, "when": line}])
    (run.folder / "run.json").write_text(json.dumps(run.info))
    new, programs = tmp_path_factory.mktemp("stranger"), tmp_path_factory.mktemp("bin")
    (programs / "lab").write_text("#!/bin/sh\nexit 0\n")
    (programs / "lab").chmod(0o755)
    text = page.script(workspace, run=run.folder.name)["text"]
    subprocess.run(["sh", "-s"], input=text, cwd=new, env={**os.environ, "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}"}, text=True, capture_output=True)
    assert not (new / "bad").exists(), text


def test_the_window_asks_for_a_history(workspace, cell, window):
    status, told = window.json("/api/history")
    assert status == 200 and told["starts"][0]["path"] == "data/my cell.csv" and told["starts"][0]["steps"] == 1
    status, told = window.json(f"/api/history?run={newest(workspace).folder.name}")
    assert status == 200 and told["chosen"] == told["steps"][0]["key"]
    assert window.json("/api/history?run=no-such-thing")[0] == 404
    status, kept = window.json("/api/history/keep", {"run": newest(workspace).folder.name})
    assert status == 200 and (workspace / kept["path"]).read_text().startswith("#!/bin/sh")


# -- a recording for the desk ---------------------------------------------------------------------------------------------------


def test_every_channel_and_no_lost_peak(workspace, window):
    t = np.arange(200_000) / 20_000
    rows = np.random.default_rng(1).normal(0, 0.02, (12, t.size))
    rows[7, 123_457] = 0.9
    file = workspace / "data" / "probe.csv"
    file.parent.mkdir(exist_ok=True)
    np.savetxt(file, np.column_stack([t, *rows[:, :]])[:, :], delimiter=",", header="time (s)," + ",".join(f"wire {k} (mV)" for k in range(12)), comments="", fmt="%.6f")
    status, got = window.json("/api/recording?path=data/probe.csv")
    lane, signal = got["lanes"][0], got["signals"][0]
    assert status == 200 and signal["channels"] == len(lane["y"]) == 12 and signal["unit"] == "µV" and signal["labels"][7] == "wire 7"
    assert max(lane["y"][7]) == pytest.approx(900, abs=0.1) and len(lane["y"][7]) <= 1602
    # Close by, every sample is there, at its place.
    status, near = window.json("/api/recording?path=data/probe.csv&from=6.17&till=6.18")
    lane = near["lanes"][0]
    at = lane["from"] + lane["step"] * int(np.argmax(lane["y"][7]))
    assert at == pytest.approx(123_457 / 20_000, abs=1e-6) and lane["step"] == pytest.approx(5e-5) and "signals" not in near


def test_a_recording_is_read_once_until_it_changes(workspace, cell, monkeypatch):
    from neurolab.engine.files import importer

    count, real = [], importer.open_recording
    monkeypatch.setattr(importer, "open_recording", lambda *a, **k: count.append(1) or real(*a, **k))
    desk = Recordings(workspace)
    desk.piece("data/my cell.csv")
    desk.piece("data/my cell.csv", 0.1, 0.2)
    assert len(count) == 1
    os.utime(cell, (1, 1))
    desk.piece("data/my cell.csv")
    assert len(count) == 2


def test_open_data_is_offered_and_not_fetched(workspace, window, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path_factory.mktemp("shared")))
    rows = {d["path"]: d for d in window.json("/api/files")[1]["data"]}
    assert {"human-neuron", "eeg-rest"} <= set(rows) and not any(d["here"] for d in rows.values())
    assert rows["human-neuron"]["parts"][0] == "human-neuron/steps" and rows["eeg-rest"]["parts"] == ["eeg-rest/eyes-closed", "eeg-rest/eyes-open"]
    status, said = window.json("/api/recording?path=eeg-rest")
    assert status == 400 and "lab data get eeg-rest" in said["error"]


def test_the_neurons_of_a_result_are_a_recording(workspace):
    lab(workspace, "sort", "practice/tetrode:3:2")
    got = Recordings(workspace).piece(f"results/{newest(workspace).folder.name}")
    assert got["neurons"] == len(got["trains"]) >= 2 and got["overview"]["unit"] == "Hz"


# -- units ------------------------------------------------------------------------------------------------------------------------


def test_a_column_in_microvolts_does_not_keep_that_unit_in_its_name(workspace):
    t = np.arange(2500) / 250
    file = workspace / "rest.csv"
    np.savetxt(file, np.column_stack([t, 20 * np.sin(2 * np.pi * 10 * t), 5 * np.sin(2 * np.pi * 10 * t)]), delimiter=",", header="time (s),Oz (µV),Fz_uV", comments="", encoding="utf-8")
    rec = open_recording(file)
    trace = rec.traces[0]
    assert trace.unit == "mV" and trace.labels == ["Oz", "Fz"] and trace.data[0].max() == pytest.approx(0.02, abs=1e-4)
    lab(workspace, "analyze", "rhythm", "rest.csv", "-c", "Oz (µV)")             # the name in the file still finds it
    assert "Oz has a rhythm at 10" in str(newest(workspace).info["summary"])
    got = Recordings(workspace).piece("rest.csv")
    assert got["signals"][0]["unit"] == "µV" and got["neurons"] == 0 and max(got["lanes"][0]["y"][0]) == pytest.approx(20, abs=0.1)


# -- tables as people really save them -----------------------------------------------------------------------------


def table(path, times, columns, names):
    lines = [",".join(["time (s)", *names])]
    lines += [",".join([t, *("" if np.isnan(c[i]) else f"{c[i]:.5g}" for c in columns)]) for i, t in enumerate(times)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_times_that_were_rounded_do_not_turn_a_signal_into_spikes(tmp_path):
    t = np.arange(12_000) / 500.0
    wave = 20 * np.sin(2 * np.pi * 10 * t)
    rec = open_recording(table(tmp_path / "round.csv", [f"{x:.4g}" for x in t], [wave, wave], ["E1 (uV)", "E2 (uV)"]))
    assert rec.spike_times.size == 0 and rec.traces[0].data.shape == (2, 12_000)
    assert 1000.0 / rec.traces[0].dt == pytest.approx(500.0)
    assert any("rounded" in n for n in rec.meta["notes"])


def test_a_hole_in_one_channel_does_not_move_the_others(tmp_path):
    t = np.arange(4_000) / 500.0
    first, second = np.sin(2 * np.pi * 3 * t), np.cos(2 * np.pi * 3 * t)
    second[1000:1500] = np.nan
    empty = np.full(t.size, np.nan)
    rec = open_recording(table(tmp_path / "hole.csv", [f"{x:.6f}" for x in t], [first, second, empty], ["A (mV)", "B (mV)", "C (mV)"]))
    volts = rec.traces[0]
    assert volts.labels == ["A", "B"] and volts.data.shape == (2, 4_000)
    assert np.allclose(volts.data[0], first, atol=1e-4) and np.allclose(volts.data[1, 1500:], second[1500:], atol=1e-4)
    assert np.allclose(volts.data[1, 1000:1500], np.linspace(volts.data[1, 999], volts.data[1, 1500], 502)[1:-1], atol=1e-4)
    said = " ".join(rec.meta["notes"])
    assert "500 in B" in said and "straight line" in said and "no values in it: C" in said


def test_a_column_that_ends_early_shortens_the_recording_and_says_so(tmp_path):
    t = np.arange(1_000) / 500.0
    short = np.ones(t.size)
    short[900:] = np.nan
    rec = open_recording(table(tmp_path / "short.csv", [f"{x:.6f}" for x in t], [np.sin(t), short], ["A (mV)", "B (mV)"]))
    assert rec.traces[0].data.shape == (2, 900) and any("100 rows" in n for n in rec.meta["notes"])


def test_a_clock_with_a_break_is_refused(tmp_path):
    t = np.arange(2_000) / 500.0
    t[1200:] += 30.0
    with pytest.raises(CannotRead, match="jumps from 2.398 to 32.4"):
        open_recording(table(tmp_path / "break.csv", [f"{x:.6f}" for x in t], [np.sin(t)], ["V (mV)"]))
    trials = np.arange(2_000) / 500.0 + np.arange(2_000) // 200 * 0.5
    with pytest.raises(CannotRead, match="jumps from"):
        open_recording(table(tmp_path / "trials.csv", [f"{x:.6f}" for x in trials], [np.sin(t)], ["V (mV)"]))


def test_spike_times_beside_their_size_stay_spike_times(tmp_path):
    t = np.cumsum(np.random.default_rng(1).exponential(0.05, 800))
    rec = open_recording(table(tmp_path / "spikes.csv", [f"{x:.3f}" for x in t], [np.full(t.size, 60.0)], ["size (uV)"]))
    assert rec.spike_times.size == 800 and not rec.traces


def test_a_gap_is_drawn_as_a_gap():
    from neurolab.engine.recording import Trace
    from neurolab.studio.recordings import _drawn

    values = np.sin(np.arange(10_000) / 50.0)[None]
    values[0, 4_000:6_000] = np.nan
    values[0, 100] = np.nan
    y = _drawn(Trace("voltage", values, 1.0, "mV"), 0, 10_000, 400, 1.0)["y"][0]
    assert y[len(y) // 2] is None and y[4] is not None and all(v is None or np.isfinite(v) for v in y)
