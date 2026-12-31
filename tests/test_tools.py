"""Starting other programs, choosing the workspace, the prompt, and pictures made of text."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from neurolab.core import launcher
from neurolab.core.workspace import create_file_from_template, find_workspace, remember_workspace
from neurolab.engine.recording import Recording, Trace
from neurolab.engine.neurons.simulate import simulate
from neurolab.views import braincast, term
from neurolab.views.present import picture, readable


def test_a_script_gets_its_arguments_and_its_folder(tmp_path: Path) -> None:
    script = tmp_path / "models" / "echo.py"
    script.parent.mkdir()
    script.write_text("import os, sys\nopen('out.txt', 'w').write(' '.join(sys.argv[1:]) + '|' + os.path.basename(os.getcwd()))\n")
    assert launcher.run_script_interactive(script, ["a", "b c"]) == 0
    assert (script.parent / "out.txt").read_text() == "a b c|models"


def test_the_exit_code_of_a_script_is_kept(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("raise SystemExit(3)\n")
    assert launcher.run_script_interactive(tmp_path / "bad.py") == 3


@pytest.mark.parametrize("name", ["cell.mod", "notes.txt"])
def test_what_is_not_a_program_is_not_run(tmp_path: Path, name: str, capsys) -> None:
    (tmp_path / name).write_text("x")
    assert launcher.run_script_interactive(tmp_path / name) == 1
    assert name.split(".")[1] in capsys.readouterr().out


def test_the_projects_own_python_is_used(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("NEUROLAB_PYTHON", raising=False)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    script = tmp_path / "models" / "a.py"
    script.parent.mkdir()
    script.write_text("")
    assert launcher.python_for(script, tmp_path) == sys.executable
    own = tmp_path / ".venv" / "bin" / "python"
    own.parent.mkdir(parents=True)
    own.write_text("#!/bin/sh\n")
    own.chmod(0o755)
    assert Path(launcher.python_for(script, tmp_path)) == own


def test_a_program_that_dies_at_once_is_not_called_started(tmp_path: Path, monkeypatch, capsys) -> None:
    fake = tmp_path / "jupyter"
    fake.write_text("#!/bin/sh\necho 'no such option' >&2\nexit 2\n")
    fake.chmod(0o755)
    monkeypatch.setattr(launcher, "_beside", lambda python, command: [str(fake)])
    monkeypatch.setattr(launcher.shutil, "which", lambda name: str(fake))
    (tmp_path / "a.ipynb").write_text("{}")
    assert launcher.launch_jupyter(tmp_path / "a.ipynb", settle=1.0) is None


# -- workspace ----------------------------------------------------------------------


def test_the_workspace_is_never_chosen_silently(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    project, inside, outside = tmp_path / "p", tmp_path / "p" / "data" / "x", tmp_path / "elsewhere"
    for folder in (project / "models", inside, outside):
        folder.mkdir(parents=True)
    assert find_workspace(project) == (project, "here")
    assert find_workspace(inside) == (project, "parent")
    assert find_workspace(outside) == (outside, "none")
    (tmp_path / "home" / "neuro-lab").mkdir(parents=True)
    assert find_workspace(outside).reason == "home"
    remember_workspace(project)
    assert find_workspace(outside) == (project, "remembered")


@pytest.mark.parametrize("name, made", [("cell", "cell.py"), ("model.v2", "model.v2.py"), ("exp/cell.hoc", "exp/cell.py")])
def test_names_become_the_files_people_mean(workspace: Path, name: str, made: str) -> None:
    assert create_file_from_template("neuron", name, workspace) == workspace / "models" / made


@pytest.mark.parametrize("name", ["../x", "a/../../x", ".", "..", "", "  "])
def test_names_cannot_leave_the_folder(workspace: Path, name: str) -> None:
    with pytest.raises(ValueError):
        create_file_from_template("brian2", name, workspace)


# -- the prompt -----------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="there the prompt needs a console")
def test_the_prompt_runs_lab_commands(workspace: Path) -> None:
    typed = "sim lif --time 50\nnonsense\nresults\nexit\n"
    done = subprocess.run([sys.executable, "-c", "from neurolab.cli import main; main()", "-w", str(workspace), "shell"], input=typed,
                          text=True, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "The neuron" in done.stdout and "nonsense" in done.stdout
    assert len(list((workspace / "results").glob("*/run.json"))) == 1


# -- pictures ---------------------------------------------------------------------------


def test_one_sample_spikes_stay_visible_in_long_signals() -> None:
    signal = np.zeros(100_000)
    signal[54_321] = 1.0
    low, high = term.envelope(signal, 80)
    assert high.max() == 1.0 and np.flatnonzero(high).tolist() == [54_321 * 80 // 100_000]


@pytest.mark.parametrize("width", [30, 80, 160])
def test_plots_fit_the_width_they_are_given(width: int) -> None:
    for rec in (simulate("adex", 300, preset="bursting"), simulate("lif", 100, params={"I": [200, 300, 400, 500, 600]}),
                Recording.from_spikes(np.arange(5000) / 5, np.arange(5000) % 100, duration=1000)):
        for part in picture(rec, width):
            assert max(len(line) for line in str(part).splitlines() or [""]) <= width


def test_plots_survive_empty_flat_and_broken_signals() -> None:
    for data in (np.zeros(10), np.full(10, np.nan), np.array([1.0]), np.array([np.inf, 1.0, 2.0])):
        term.plot_trace(Trace("voltage", data, 1.0, "mV"), 40, 5)


def test_dense_recordings_are_shown_in_part_and_fits_from_their_exam() -> None:
    rec = simulate("lif", 5000, params={"I": 500})
    start, stop = readable(rec, 80)
    assert start == 0 and stop < 1000
    rec.meta["split"] = 3500.0
    assert readable(rec, 80)[0] == 3500.0


def test_the_brain_in_the_terminal_looks_like_a_brain() -> None:
    grid = braincast.cast(60, 26, -1.35)
    assert grid.shape == (52, 60)
    filled = grid >= 0
    assert 0.3 < filled.mean() < 0.8 and not filled[0, 0]
    rows = filled.any(axis=1)
    # One solid piece: every row between the top and the bottom has something in it.
    assert rows[np.flatnonzero(rows)[0]:np.flatnonzero(rows)[-1] + 1].all()
    glowing = braincast.cast(60, 26, -1.35, activity=np.ones(76))
    assert (glowing[filled] != grid[filled]).mean() > 0.5
    assert sum(len(text) for text, _ in braincast.row_segments(grid, 10)) == 60
