"""Shared pytest fixtures for the NeuroLab test suite."""

import webbrowser
from pathlib import Path
from typing import List

import pytest

from neurolab.core.calm import one_thread
from neurolab.core.workspace import ensure_workspace_dirs

one_thread()


@pytest.fixture(autouse=True)
def own_settings(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never touch the settings or the workspace of the person running them."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))
    monkeypatch.delenv("NEUROLAB_WORKSPACE", raising=False)


@pytest.fixture(autouse=True)
def pages(monkeypatch: pytest.MonkeyPatch) -> List[str]:
    """Pages that would have opened in the browser."""
    opened: List[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *_, **__: opened.append(url) or True)
    return opened


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """An empty, correctly structured workspace."""
    ensure_workspace_dirs(tmp_path)
    return tmp_path


def write(path: Path, content: str = "") -> Path:
    """Create a file (and its parents) and return it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
