"""The dashboard, driven by its test pilot: real keys, real pages, no terminal."""

import asyncio
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, List, Tuple

import pytest
from textual.widgets import Input, OptionList, Static, TabbedContent

from neurolab.core.actions import Request, run_request
from neurolab.engine.runs import list_runs, save_run
from neurolab.core.toolbox import TOOLS
from neurolab.tui.app import Help, NeuroLabApp
from neurolab.tui.bench import BenchPane
from neurolab.tui.files import FilesPane, NewFile
from neurolab.tui.live import Knob, LivePane
from neurolab.tui.runs import RunsPane


def drive(workspace: Path, play: Callable[[NeuroLabApp, Any], Awaitable[None]], size: Tuple[int, int] = (120, 40)) -> None:
    async def scenario() -> None:
        app = NeuroLabApp(workspace_path=workspace)
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            await play(app, pilot)

    asyncio.run(scenario())


async def until(pilot: Any, ready: Callable[[], bool], seconds: float = 20.0) -> None:
    for _ in range(int(seconds / 0.05)):
        if ready():
            return
        await pilot.pause(0.05)
    raise AssertionError("the dashboard did not get there in time")


@pytest.fixture
def with_run(workspace: Path) -> Path:
    save_run(run_request(Request("lif", "steady", duration=100.0)), workspace / "results")
    return workspace


@pytest.mark.parametrize("size", [(80, 24), (120, 40), (200, 60)])
def test_every_page_opens_with_its_key(with_run: Path, size: Tuple[int, int]) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        for key, page in (("l", "live"), ("w", "bench"), ("r", "runs"), ("f", "files"), ("c", "check"), ("h", "home")):
            await pilot.press(key)
            await pilot.pause(0.1)
            assert app.query_one(TabbedContent).active == page
        # Nothing may stick out of the window.
        for widget in app.query("#home-right, #jobs, Footer"):
            assert widget.region.right <= size[0] and widget.region.bottom <= size[1], widget

    drive(with_run, play, size)


def test_opening_it_leaves_the_folder_alone(tmp_path: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("r", "f", "c")
        await pilot.pause(0.2)

    drive(tmp_path, play)
    assert list(tmp_path.iterdir()) == []


def test_q_closes_a_dialog_first_and_then_the_dashboard(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("question_mark")
        assert isinstance(app.screen, Help)
        await pilot.press("q")
        await pilot.pause()
        assert not isinstance(app.screen, Help) and not app._exit
        await pilot.press("q")
        await pilot.pause()
        assert app._exit

    drive(workspace, play)


def test_letters_typed_into_a_name_stay_letters(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("2")
        await until(pilot, lambda: isinstance(app.screen, NewFile))
        app.screen.query_one(Input).value = ""
        await pilot.press(*"quick", "enter")
        await until(pilot, lambda: not isinstance(app.screen, NewFile))
        assert (workspace / "models" / "quick.py").is_file()
        assert app.query_one(FilesPane).current == ("brian2", workspace / "models" / "quick.py")

    drive(workspace, play)


def test_a_bad_name_is_explained_in_the_dialog(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("3")
        await until(pilot, lambda: isinstance(app.screen, NewFile))
        app.screen.query_one(Input).value = "../../elsewhere"
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert isinstance(app.screen, NewFile)
        assert "outside" in str(app.screen.query_one("#where").render())

    drive(workspace, play)
    assert not list(workspace.parent.glob("elsewhere.*"))


def test_the_neuron_lives_and_answers_its_knobs(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("l")
        live = app.query_one(LivePane)
        await until(pilot, lambda: live.cell.time > 200)
        assert live.spikes
        before = live.cell.values["I"]
        await pilot.press("right")
        assert live.cell.values["I"] > before
        await pilot.press("m")
        assert live.cell.cell.id == "adex"
        await pilot.pause()
        assert [k.spec.name for k in live.query(Knob)] == [p.name for p in live.cell.cell.params]
        await pilot.press("n")
        assert live.cell.noise > 0

    drive(workspace, play)


def test_what_you_see_in_the_live_page_can_be_kept(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("l", "right", "s")
        await until(pilot, lambda: bool(list_runs(workspace / "results")))
        await until(pilot, lambda: app.query_one(TabbedContent).active == "runs")

    drive(workspace, play)
    run = list_runs(workspace / "results")[0]
    assert run.info["command"].startswith("lab sim izhikevich chattering -p I=")
    assert run.info["checks"] and "fail" not in {c["result"] for c in run.info["checks"]}


def test_runs_can_be_opened_repeated_checked_and_exported(with_run: Path, pages: List[str]) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        said: List[str] = []
        app.say = lambda text, bad=False: said.append(text)  # type: ignore[method-assign]
        await pilot.press("r", "enter")
        assert pages and pages[0].endswith("report.html")
        await pilot.press("a")
        await until(pilot, lambda: any("last digit" in s for s in said))
        await pilot.press("t")
        await until(pilot, lambda: bool(list_runs(with_run / "results")[0].info["checks"]))
        await pilot.press("x")
        await until(pilot, lambda: bool(list((with_run / "models").glob("*_brian2.py"))))

    drive(with_run, play)


def test_two_runs_side_by_side(with_run: Path) -> None:
    save_run(run_request(Request("lif", "steady", {"I": 400.0}, duration=100.0)), with_run / "results")

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("r", "m", "down")
        runs = app.query_one(RunsPane)
        assert runs.marked and runs.current and runs.marked.folder != runs.current.folder
        view = app.query_one("#runs-view")
        await until(pilot, lambda: "change" in "\n".join(str(view.render_line(y).text) for y in range(view.size.height)))

    drive(with_run, play)


def test_a_damaged_run_does_not_close_the_dashboard(with_run: Path) -> None:
    (list_runs(with_run / "results")[0].folder / "recording.npz").write_bytes(b"not a file")

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("r")
        await until(pilot, lambda: "cannot be read" in str(app.query_one("#runs-view").render()))

    drive(with_run, play)


def test_scripts_run_and_recordings_open(workspace: Path, monkeypatch: pytest.MonkeyPatch, pages: List[str]) -> None:
    script = workspace / "models" / "cortex.py"
    script.write_text("from brian2 import *\n", encoding="utf-8")
    (workspace / "data" / "cell.csv").write_text("time (ms),neuron\n" + "".join(f"{t},0\n" for t in range(10, 500, 25)), encoding="utf-8")
    ran: List[Path] = []
    monkeypatch.setattr("neurolab.tui.files.run_script_interactive", lambda file, **_: ran.append(file))
    monkeypatch.setattr(NeuroLabApp, "outside", lambda self, job: job())

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("2", "enter")
        await until(pilot, lambda: ran == [script])
        listing = app.query_one("#files-list", OptionList)
        listing.highlighted = 1
        await pilot.press("enter")
        await until(pilot, lambda: bool(pages))

    drive(workspace, play)
    assert list_runs(workspace / "results")[0].info["checks"]


def test_markup_in_a_file_name_is_shown_as_it_is(workspace: Path) -> None:
    (workspace / "models" / "[red]x[].py").write_text("import nengo\n", encoding="utf-8")

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("4")
        await until(pilot, lambda: "[red]x[].py" in str(app.query_one("#files-view").render_line(0).text))

    drive(workspace, play)


def test_a_pattern_can_be_simulated_from_the_command_palette(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        names = {c.title for c in app.get_system_commands(app.screen)}
        assert "Simulate: chattering (izhikevich)" in names
        app.simulate(Request("lif", "steady", duration=100.0))
        await until(pilot, lambda: app.query_one(TabbedContent).active == "runs")

    drive(workspace, play)


def test_the_pictures_rest_when_nobody_is_there(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("l")
        live = app.query_one(LivePane)
        await until(pilot, lambda: live.cell.time > 0)
        app.touched_at -= 3600
        await pilot.pause(0.2)
        before = live.cell.time
        await pilot.pause(0.3)
        assert live.cell.time == before
        await pilot.press("up")
        await until(pilot, lambda: live.cell.time > before)

    drive(workspace, play)


def test_leaving_does_not_wait_for_slow_work(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        app.simulate(Request("brain", "rest", duration=600_000.0))
        await until(pilot, lambda: len(app.workers) > 0)
        await pilot.pause(0.3)

    started = time.monotonic()
    drive(workspace, play)
    assert time.monotonic() - started < 15
    assert not list_runs(workspace / "results")


def test_an_example_is_offered_when_there_is_nothing_to_open(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("f")
        files = app.query_one(FilesPane)
        assert files.current and files.current[0] == "example"
        assert not files.current[1].exists(), "nothing is made before it is asked for"
        await pilot.press("enter")
        await until(pilot, lambda: bool(files.current and files.current[0] == "recordings"))
        assert files.current[1].is_file()

    drive(workspace, play)


# -- the workbench ------------------------------------------------------------------------------------


def shown(app: NeuroLabApp, name: str) -> str:
    return str(app.query_one(name, Static).content)


@pytest.mark.parametrize("size", [(80, 24), (140, 45)])
def test_every_tool_can_be_chosen_and_fits(workspace: Path, size: Tuple[int, int]) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("w")
        listing = app.query_one("#bench-list", OptionList)
        for tool in TOOLS:
            listing.highlighted = next(i for i in range(listing.option_count) if listing.get_option_at_index(i).id == tool.id)
            await pilot.pause()
            assert tool.question in shown(app, "#bench-about")
            assert app.query_one("#bench-command", Input).value == tool.commands[0]
        for name in ("#bench-command", "#bench-state", "#bench-scroll"):
            region = app.query_one(name).region
            assert region.right <= size[0] and region.bottom <= size[1] and region.height > 0, name

    drive(workspace, play, size)


def test_a_command_runs_and_its_answer_appears(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("w")
        app.query_one("#bench-command", Input).value = "lab sim lif steady -t 100"
        await pilot.press("enter")
        await until(pilot, lambda: "Done in" in shown(app, "#bench-state"), 60)
        assert "spikes" in shown(app, "#bench-view")
        assert len(list_runs(workspace / "results")) == 1

    drive(workspace, play)


def test_a_long_command_can_be_stopped(workspace: Path) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("w")
        app.query_one("#bench-command", Input).value = "lab sim balance -t 60s"
        await pilot.press("enter")
        pane = app.query_one(BenchPane)
        await until(pilot, lambda: pane.process is not None)
        await pilot.press("enter")  # a second one has to wait
        await pilot.press("escape")
        await until(pilot, lambda: "Stopped" in shown(app, "#bench-state"))

    drive(workspace, play)


@pytest.mark.parametrize("typed, words", [
    ("lab sort YOUR-FILE", "name of your file"), ("rm -rf /", "did not work"), ("lab tui", "You are in it"), ("lab sim 'lif", "quotation mark"), ("lab", "Type a command"),
])
def test_what_does_not_run_in_the_workbench_is_explained(workspace: Path, typed: str, words: str) -> None:
    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("w")
        app.query_one("#bench-command", Input).value = typed
        await pilot.press("enter")
        await until(pilot, lambda: words in shown(app, "#bench-state"), 30)

    drive(workspace, play)


def test_missing_data_is_offered_and_help_is_one_key_away(workspace: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pages: List[str]) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path / "data"))

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("w")
        listing = app.query_one("#bench-list", OptionList)
        listing.highlighted = next(i for i in range(listing.option_count) if listing.get_option_at_index(i).id == "decode")
        await pilot.pause()
        assert "Press g" in shown(app, "#bench-about") and "eeg-imagine" in shown(app, "#bench-about")
        await pilot.press("d")
        await until(pilot, lambda: bool(pages))
        assert 'data-start="tools-decode"' in (tmp_path / "docs.html").read_text(encoding="utf-8")

    drive(workspace, play)


def test_o_opens_the_studio_and_leaving_stops_it(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from http.cookiejar import CookieJar
    from urllib.request import HTTPCookieProcessor, build_opener

    browser = build_opener(HTTPCookieProcessor(CookieJar()))
    opened: List[str] = []
    monkeypatch.setattr("webbrowser.open", lambda link: opened.append(link))

    async def play(app: NeuroLabApp, pilot: Any) -> None:
        await pilot.press("o")
        await until(pilot, lambda: bool(opened))
        assert b"NeuroLab Studio" in browser.open(opened[0], timeout=5).read()

    drive(workspace, play)
    with pytest.raises(OSError):
        browser.open(opened[0], timeout=2)
