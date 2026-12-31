"""Tests for the Click CLI surface."""

from pathlib import Path

from click.testing import CliRunner

from neurolab.cli import main


def test_help_lists_commands():
    result = CliRunner().invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("doctor", "list", "find", "new", "run", "tui", "shell"):
        assert command in result.output


def test_version_flag_reports_package_version():
    from neurolab import __version__

    result = CliRunner().invoke(main, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_list_shows_registry(workspace: Path):
    (workspace / "models" / "cortex.py").write_text(
        "from brian2 import *\n", encoding="utf-8"
    )
    result = CliRunner().invoke(main, ["-w", str(workspace), "list"])
    assert result.exit_code == 0
    assert "Brian 2" in result.output
    assert "cortex.py" in result.output


def test_new_scaffolds_template(workspace: Path):
    result = CliRunner().invoke(
        main, ["-w", str(workspace), "new", "brian2", "demo"]
    )
    assert result.exit_code == 0
    assert (workspace / "models" / "demo.py").exists()


def test_new_rejects_unknown_tool(workspace: Path):
    result = CliRunner().invoke(
        main, ["-w", str(workspace), "new", "not-a-tool", "x"]
    )
    assert result.exit_code != 0


def test_doctor_runs():
    result = CliRunner().invoke(main, ["doctor"])
    assert result.exit_code == 0
    assert "Toolchain Diagnostics" in result.output


def test_run_missing_dependency_exits_nonzero(workspace: Path):
    (workspace / "models" / "needs_missing.py").write_text(
        "import definitely_not_a_real_module_xyz\n", encoding="utf-8"
    )
    result = CliRunner().invoke(main, ["-w", str(workspace), "run", "needs_missing.py"])
    assert result.exit_code != 0
    assert "not installed" in result.output
    # A guess could install a stranger's look-alike package.
    assert "pip install" not in result.output


def test_run_unknown_file_exits_nonzero(workspace: Path):
    result = CliRunner().invoke(main, ["-w", str(workspace), "run", "ghost.py"])
    assert result.exit_code != 0
    assert "File not found" in result.output


def test_find_uses_query_argument(workspace: Path):
    (workspace / "models" / "cortex.py").write_text("import math\n", encoding="utf-8")
    (workspace / "models" / "purkinje.py").write_text("import math\n", encoding="utf-8")
    result = CliRunner().invoke(
        main, ["-w", str(workspace), "find", "cortex"], input="b\n"
    )
    assert result.exit_code == 0
    assert "cortex.py" in result.output
    assert "purkinje.py" not in result.output


def test_run_executes_script_with_deps_present(workspace: Path):
    (workspace / "models" / "ok.py").write_text(
        "import math\nprint('ran ok', math.floor(1.5))\n", encoding="utf-8"
    )
    result = CliRunner().invoke(main, ["-w", str(workspace), "run", "ok.py"])
    assert result.exit_code == 0
    # The child's stdout streams to the real terminal, so assert on the wrapper.
    assert "Running ok.py" in result.output
    assert "Finished in" in result.output


def test_find_non_interactive_lists_and_exits(workspace: Path):
    (workspace / "models" / "cortex.py").write_text("import math\n", encoding="utf-8")
    result = CliRunner().invoke(main, ["-w", str(workspace), "find", "cortex"])
    assert result.exit_code == 0
    assert "cortex.py" in result.output


def test_projects_command_lists_workspaces(workspace: Path):
    result = CliRunner().invoke(main, ["-w", str(workspace), "projects"])
    assert result.exit_code == 0
    assert workspace.name in result.output



def lab(workspace: Path, *args: str):
    return CliRunner().invoke(main, ["-w", str(workspace), *args])


def test_simulate_look_repeat_compare_export(workspace: Path):
    """The whole path a person takes, through the real commands."""
    first = lab(workspace, "sim", "izhikevich", "chattering", "--time", "200")
    assert first.exit_code == 0, first.output
    assert "repeating bursts" in first.output and "Saved in" in first.output
    assert lab(workspace, "sim", "izhikevich", "chattering", "-p", "I=14", "--time", "0.2s").exit_code == 0
    assert "chatteri" in lab(workspace, "results").output
    assert "lab sim izhikevich chattering" in lab(workspace, "show", "2").output
    assert "last digit" in lab(workspace, "repeat", "last").output
    assert "Firing rate" in lab(workspace, "compare", "1", "2").output
    spikes = workspace / "spikes.csv"
    assert lab(workspace, "export", "last", str(spikes)).exit_code == 0 and spikes.is_file()
    again = lab(workspace, "export", "last", str(spikes))
    assert again.exit_code != 0 and "already exists" in again.output
    opened = lab(workspace, "open", str(spikes))
    assert opened.exit_code == 0 and "spikes" in opened.output


def test_the_answer_of_a_check_stays_with_the_run(workspace: Path):
    lab(workspace, "sim", "hh", "--time", "40")
    assert "Finer time step" not in lab(workspace, "show", "last").output
    assert lab(workspace, "check", "last").exit_code == 0
    assert "Finer time step" in lab(workspace, "show", "last").output


def test_json_is_only_json(workspace: Path):
    import json

    result = CliRunner().invoke(main, ["-w", str(workspace), "sim", "lif", "--time", "100", "--json"])
    said = json.loads(result.stdout)
    assert said["numbers"]["neurons"][0]["spikes"] > 0
    assert {c["result"] for c in said["checks"]} == {"pass"}
    assert json.loads(lab(workspace, "models", "--json").stdout)[0]["presets"]


def test_mistakes_are_explained_without_a_traceback(workspace: Path):
    for args, words in (
        (("sim", "purkinje"), "Choose one of"), (("sim", "lif", "nope"), "It has: "), (("sim", "lif", "-p", "volts=3"), "volts"),
        (("sim", "lif", "--time", "-3"), ""), (("sim", "brain", "--sweep", "drive=1:2:3"), "single neurons"),
        (("open", "ghost.csv"), "no file"), (("show", "last"), "No saved runs yet"), (("fit", "ghost.abf"), ""),
        (("export", "last", "x.docx"), ".csv"),
    ):
        result = lab(workspace, *args)
        assert result.exit_code != 0 and words in result.output, (args, result.output)
        assert result.exception is None or isinstance(result.exception, SystemExit), (args, result.exception)


def test_working_elsewhere_is_said_out_loud(workspace: Path, tmp_path_factory, monkeypatch):
    import os

    home, empty = tmp_path_factory.mktemp("home"), tmp_path_factory.mktemp("empty")
    (home / "neuro-lab" / "models").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(empty)
    assert "Workspace: " in CliRunner().invoke(main, ["list"]).stderr
    monkeypatch.setenv("NEUROLAB_WORKSPACE", str(workspace))
    assert "Workspace: " not in CliRunner().invoke(main, ["list"]).stderr
    assert os.listdir(empty) == []


def test_the_living_brain_is_one_file_without_the_internet(workspace: Path, pages):
    result = lab(workspace, "brain")
    assert result.exit_code == 0 and pages
    page = (workspace / "results" / "living-brain.html").read_text(encoding="utf-8")
    assert "BrainEngine" in page and "__DATA__" not in page
    assert 'src="http' not in page and "@import" not in page


def test_the_example_opens_and_is_not_overwritten(workspace: Path):
    run = lambda *args: CliRunner().invoke(main, ["-w", str(workspace), *args])  # noqa: E731
    assert run("example").exit_code == 0
    file = workspace / "data" / "example-cell.csv"
    looked = run("open", str(file))
    assert looked.exit_code == 0 and "spikes" in looked.output
    file.write_text("mine")
    assert run("example").exit_code == 0 and file.read_text() == "mine"
