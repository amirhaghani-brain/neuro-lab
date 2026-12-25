"""Tests for pre-flight dependency detection used by ``neurolab run``."""

from pathlib import Path

from neurolab.core import launcher
from neurolab.engine.language.custom import tomllib
from neurolab.core.deps import (
    format_missing_report,
    install_hint,
    missing_imports,
    script_imports,
)


def test_script_imports_collects_top_level_modules(tmp_path: Path):
    script = tmp_path / "model.py"
    script.write_text(
        "import math\n"
        "import numpy as np\n"
        "from brian2 import *\n"
        "from neuron import h, gui\n"
        "from .relative import thing\n",
        encoding="utf-8",
    )
    assert script_imports(script) == ["brian2", "math", "neuron", "numpy"]


def test_script_imports_handles_syntax_error(tmp_path: Path):
    script = tmp_path / "broken.py"
    script.write_text("this is not (valid python\n", encoding="utf-8")
    assert script_imports(script) == []


def test_script_imports_handles_missing_file(tmp_path: Path):
    assert script_imports(tmp_path / "nope.py") == []


def test_missing_imports_flags_unknown_module(tmp_path: Path):
    script = tmp_path / "model.py"
    script.write_text("import math\nimport definitely_not_a_real_module_xyz\n", encoding="utf-8")
    assert missing_imports(script) == ["definitely_not_a_real_module_xyz"]


def test_missing_imports_ignores_stdlib(tmp_path: Path):
    script = tmp_path / "model.py"
    script.write_text("import math\nimport json\nfrom pathlib import Path\n", encoding="utf-8")
    assert missing_imports(script) == []


def test_install_hint_maps_known_packages():
    assert install_hint("brian2") == "pip install brian2"
    assert install_hint("torch") == "pip install torch"
    assert install_hint("neuron") == "pip install neuron"


def test_install_hint_never_guesses_a_package():
    # A module's name is not always its package's name, and a guess can install a stranger's code.
    assert "pip install" not in install_hint("some_unknown_pkg")


def test_optional_and_neighbouring_imports_are_not_missing(tmp_path: Path):
    (tmp_path / "helper_abc.py").write_text("", encoding="utf-8")
    script = tmp_path / "model.py"
    script.write_text(
        "import helper_abc\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    import only_for_types_xyz\n"
        "try:\n    import nice_to_have_xyz\nexcept ImportError:\n    nice_to_have_xyz = None\n",
        encoding="utf-8",
    )
    assert missing_imports(script) == []


def test_format_missing_report_lists_hints_and_extra(tmp_path: Path):
    report = format_missing_report(tmp_path / "model.py", ["brian2", "numpy"])
    assert "model.py" in report
    assert "pip install brian2" in report
    assert 'pip install "neurolab-cli[all]"' in report


def test_format_missing_report_omits_extra_for_non_framework(tmp_path: Path):
    report = format_missing_report(tmp_path / "model.py", ["some_unknown_pkg"])
    assert "some_unknown_pkg" in report
    assert "neurolab-cli[all]" not in report


def test_run_script_skips_when_dependencies_missing(tmp_path: Path, monkeypatch, capsys):
    """A missing framework should abort with a hint, not a child traceback."""
    marker = tmp_path / "ran.txt"
    script = tmp_path / "model.py"
    script.write_text(
        "import definitely_not_a_real_module_xyz\n"
        f"open({str(marker)!r}, 'w').write('ran')\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: False)
    exit_code = launcher.run_script_interactive(script)

    out = capsys.readouterr().out
    assert exit_code == 1
    assert "not installed" in out
    assert "definitely_not_a_real_module_xyz" in out
    assert not marker.exists()


def test_run_script_proceeds_when_dependencies_present(tmp_path: Path, monkeypatch):
    marker = tmp_path / "ran.txt"
    script = tmp_path / "model.py"
    script.write_text(
        "import math\n"
        f"open({str(marker)!r}, 'w').write('ran')\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: False)
    exit_code = launcher.run_script_interactive(script)

    assert exit_code == 0
    assert marker.read_text() == "ran"


def test_every_file_of_the_package_is_packed() -> None:
    """A page, a font or a model that pyproject.toml forgets would be missing on every other computer."""
    root = Path(__file__).parent.parent
    patterns = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["neurolab"]
    home = root / "src" / "neurolab"
    packed = {p for pattern in patterns for p in home.glob(pattern)}
    left = [p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc", ".pyi") and p not in packed]
    assert left == []
