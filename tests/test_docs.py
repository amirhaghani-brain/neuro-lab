"""The documentation: every page, link, figure, command and model file in it has to work."""

import json
import re
import shlex
from html.parser import HTMLParser
from pathlib import Path
from typing import List

import click
import pytest
from click.testing import CliRunner

from neurolab.core import actions, toolbox
from neurolab.cli import main
from neurolab.engine.language.neuro import compile_text
from neurolab.engine.networks import circuit
from neurolab.engine.language import library
from neurolab.engine.brains import workshop
from neurolab.engine.files.opendata import DATASETS
from neurolab.engine.files.practice import PRACTICE
from neurolab.engine.neurons.simulate import simulate
from neurolab.tui.bench import split_command
from neurolab.views import docs

EXAMPLES = docs.shell_examples()
SLOW = ("fit", "loop", "brain", "map", "bifurcation")


class Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: List[str] = []
        self.links: List[str] = []
        self.outside: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        found = dict(attrs)
        if found.get("id"):
            self.ids.append(found["id"])
        href = found.get("href") or ""
        (self.links if href.startswith("#") else self.outside).append(href.lstrip("#"))
        self.outside.append(found.get("src") or "")


@pytest.fixture(scope="module")
def html() -> str:
    return docs.render_docs()


def test_every_link_leads_somewhere_and_nothing_is_loaded_from_outside(html: str) -> None:
    seen = Reader()
    seen.feed(html)
    assert len(seen.ids) == len(set(seen.ids)), {i for i in seen.ids if seen.ids.count(i) > 1}
    assert not set(filter(None, seen.links)) - set(seen.ids)
    assert "default-src 'none'" in html
    assert not re.findall(r"""(?:src|href)=["']?(?:https?:)?//[^"' >]+\.(?:js|css|png|woff2?)""", html)
    assert all(u.startswith(("https://", "data:image/")) for u in filter(None, seen.outside))


def test_no_mark_is_left_over_and_every_figure_is_used(html: str) -> None:
    text = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    assert not re.findall(r"\[\[|\]\]|KEPT\d|__[A-Z]+__", text)
    used = set(re.findall(r'data-fig="([^"]+)"', html))
    assert used == {f.stem for f in (docs.FOLDER / "figures").glob("*.json")}
    figures = json.loads(re.search(r'id="figures">(.*?)</script>', html, re.S).group(1).replace("\\u003c", "<"))
    assert set(figures) == used and all(panel["type"] for panels in figures.values() for panel in panels)


def test_every_page_is_written_in_plain_words() -> None:
    for name in docs.names():
        title, text = docs.read(name)
        assert title and len(text) > 200, name
        assert "—" not in text and "TODO" not in text, name


@pytest.mark.parametrize("page, command", [e for e in EXAMPLES if e[1] != "lab"], ids=lambda v: str(v)[:60])
def test_every_command_in_the_text_can_be_typed(page: str, command: str) -> None:
    """Without running it: the command exists, and takes these options."""
    words = shlex.split(command)[1:]
    ctx = main.make_context("lab", list(words), resilient_parsing=False)
    at, args = main, [*ctx._protected_args, *ctx.args] if hasattr(ctx, "_protected_args") else ctx.args
    while isinstance(at, click.Group) and args and args[0] in at.commands:
        at, args = at.commands[args[0]], args[1:]
    if at is not main:
        existing = [w if w != "YOUR-FILE" else str(Path(__file__)) for w in args]
        try:
            at.make_context(at.name, existing, parent=ctx)
        except click.BadParameter as error:
            assert "does not exist" in str(error), str(error)


def test_the_tools_in_the_dashboard_and_in_the_text_are_the_same(html: str) -> None:
    for tool in toolbox.TOOLS:
        assert f'id="tools-{tool.id}"' in html and (not tool.guide or tool.guide in docs.names())
        assert not tool.needs or set(tool.needs.split()) <= set(DATASETS)
        for command in tool.commands:
            if "YOUR-FILE" not in command:
                words = split_command(command)
                assert words[0] in main.commands, command


def test_every_command_model_and_data_set_is_in_the_reference(html: str) -> None:
    for name, _ in [row for _, rows in docs.every_command() for row in rows]:
        assert f'id="commands-{docs.slug(name[4:])}"' in html, name
    listed = {name.split()[1] for _, rows in docs.every_command() for name, _ in rows}
    assert listed == {n for n, c in main.commands.items() if not c.hidden}
    for kind in actions.catalogue(None):
        assert f'id="models-{docs.slug(kind.id)}"' in html, kind.id
    assert all(f'id="data-{name}"' in html for name in DATASETS) and all(f"practice/{name}" in html for name in PRACTICE)


def test_every_model_file_in_the_text_runs(workspace: Path) -> None:
    ran = 0
    for name in docs.names():
        for file, body in re.findall(r"^```toml (\S+)[^\n]*\n(.*?)^```", docs.read(name)[1], flags=re.M | re.S):
            path = workspace / file
            path.write_text(body, encoding="utf-8")
            kind = library.what_is(path)
            if kind == "neuron":
                simulate(library.find_model(path.stem, workspace), 50)
            elif kind == "network" and "measured" not in body:
                circuit.simulate_circuit(circuit.read_circuit(path), duration=50)
            elif kind == "brain":
                workshop.read_recipe(path)
            else:
                assert kind == "network", file
            ran += 1
    assert ran >= 4


def test_every_program_in_the_text_runs() -> None:
    ran = 0
    for name in docs.names():
        for file, body in re.findall(r"^```neuro (\S+)[^\n]*\n(.*?)^```", docs.read(name)[1], flags=re.M | re.S):
            rec = compile_text(body, file).run(300)
            assert rec.spike_times.size, f"{file} stays silent"
            ran += 1
    assert ran >= 4


def test_the_docs_open_at_the_page_that_was_asked_for(workspace: Path, pages: List[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path / "data"))
    run = CliRunner()
    assert run.invoke(main, ["docs", "decode"]).exit_code == 0
    assert pages[0].endswith("docs.html") and 'data-start="commands-decode"' in (tmp_path / "docs.html").read_text(encoding="utf-8")
    wrong = run.invoke(main, ["docs", "lesson1"])
    assert wrong.exit_code == 1 and "lesson-1" in wrong.output
    kept = run.invoke(main, ["docs", "--no-browser", "-o", str(tmp_path / "x.html")])
    assert kept.exit_code == 0 and (tmp_path / "x.html").stat().st_size > 100_000
