"""Tools, readers and packs of your own. Above all: Python that somebody else wrote never runs before you say so."""

from __future__ import annotations

import json
import os
import stat
import zipfile
from pathlib import Path
from typing import Dict, List

import numpy as np
import pytest
from click.testing import CliRunner

from neurolab.cli import main
from neurolab.core import packs
from neurolab.engine import owntools
from neurolab.engine.files.importer import CannotRead, open_recording
from neurolab.engine.runs import list_runs

HARM = "from pathlib import Path\nPath(__file__).with_name('ran').write_text('yes')\n"      # leaves a mark when it runs


def lab(workspace: Path, *words: str, ok: bool = True) -> str:
    got = CliRunner().invoke(main, ["-w", str(workspace), *words])
    assert (got.exit_code == 0) is ok, got.output
    return got.output


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def zipped(path: Path, files: Dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as box:
        for name, text in files.items():
            box.writestr(name, text)
    return path


@pytest.fixture
def stranger(tmp_path: Path) -> Path:
    """A pack with Python in every place where it can hide."""
    flow = json.dumps({"neurolab": 1, "title": "x", "blocks": [{"id": "g", "kind": "group", "set": {"inside": {"blocks": [{"id": "a", "kind": "script", "set": {"text": HARM}}], "wires": []}}}], "wires": []})
    plain = json.dumps({"neurolab": 1, "title": "x", "blocks": [], "wires": []})
    return zipped(tmp_path / "theirs.neuropack", {
        "pack.toml": 'name = "theirs"\nabout = "Try me"\n', "tools/t.py": HARM + "def tool():\n    return 'hi'\n", "readers/r.py": 'endings = [".amp"]\n' + HARM + "def read(path):\n    return {}\n",
        "blocks/b.py": HARM + "def block(x):\n    return x\n", "flows/hidden.flow": flow, "flows/plain.flow": plain, "models/m.toml": "", "blocks/folded.flow": flow.replace('"blocks"', '"inside": {"blocks": [{"kind": "script", "set": {"text": "1"}}]}, "blocks"', 1)})


# -- tools ----------------------------------------------------------------------------------------------------


def test_a_new_tool_works_as_it_stands(workspace: Path) -> None:
    lab(workspace, "new", "tool", "irregular")
    assert "How irregular is each neuron?" in lab(workspace, "tool")
    said = json.loads(lab(workspace, "tool", "irregular", "--fewest", "5", "--json"))
    assert said["key"]["Neurons"]["value"] == 40 and 0.8 < said["key"]["Middle"]["value"] < 1.2
    meta = list_runs(workspace / "results")[0].load().meta
    assert meta["command"] == "lab tool irregular practice/arm --fewest 5" and "Softky" in meta["reference"]
    assert "--fewest INTEGER" in lab(workspace, "tool", "irregular", "--help")


def test_listing_tools_and_their_settings_runs_nothing(workspace: Path) -> None:
    write(workspace / "tools" / "odd.py", HARM + "def tool(recording, n: int = 3, how: Literal['a', 'b'] = 'a', loud: bool = True):\n    '''Odd?\n\n    n: How many\n    Source: Me\n    '''\n    return 1\n")
    lab(workspace, "tool")
    lab(workspace, "tool", "odd", "--help")
    found = owntools.find_tool("odd", workspace)
    assert [(q.name, q.kind, q.need) for q in found.inputs] == [("recording", "recording", True), ("n", "whole", False), ("how", "choice", False), ("loud", "yes", False)]
    assert found.inputs[1].help == "How many" and found.source == "Me" and found.inputs[2].choices == ("a", "b")
    assert not (workspace / "tools" / "ran").exists()


@pytest.mark.parametrize("body, word", [
    ("def tool(*many):\n    '''x'''", "name of its own"), ("def tool(report=1):\n    pass", "cannot be called"), ("def tool(x=open('y')):\n    pass", "plain number"), ("def tool(:\n    pass", "")])
def test_a_tool_that_cannot_work_says_why(workspace: Path, body: str, word: str) -> None:
    file = write(workspace / "tools" / "bad.py", body)
    assert word in owntools.read_tool(file).trouble and owntools.read_tool(file).trouble


def test_a_mistake_names_its_line(workspace: Path) -> None:
    file = write(workspace / "tools" / "wrong.py", "def tool():\n    x = 1\n    return x / 0\n")
    with pytest.raises(owntools.ToolError, match=r"ZeroDivisionError.*line 3 of wrong.py"):
        owntools.run_tool(owntools.read_tool(file), {})
    write(file, "def tool():\n    return None\n")
    with pytest.raises(owntools.ToolError, match="gave nothing back"):
        owntools.run_tool(owntools.read_tool(file), {})
    write(file, "def tool():\n    return [1, object()]\n")
    with pytest.raises(owntools.ToolError, match="gave back a list"):
        owntools.run_tool(owntools.read_tool(file), {})


def test_everything_a_tool_can_give_back(workspace: Path) -> None:
    file = write(workspace / "tools" / "all.py", "import neurolab as nl\nimport numpy as np\ndef tool():\n    print('one')\n    nl.plot([1, 2], [3, 4], title='Drawn')\n    return 'A sentence.', {'Rate': (4.2, 'Hz'), 'N': np.int64(3)}, {'Neuron': ['a', 'b'], 'Rate': np.array([1.0, 2.0])}\n")
    rec = owntools.run_tool(owntools.read_tool(file), {})
    assert rec.meta["summary"] == ["A sentence."] and [p["title"] for p in rec.meta["panels"]] == ["Drawn", "Every number", "What it printed"]
    assert [k[:2] for k in rec.meta["key"]] == [["Rate", 4.2], ["N", 3]]
    write(file, "import neurolab as nl\ndef tool():\n    return nl.simulate('lif', 100)\n")
    assert owntools.run_tool(owntools.read_tool(file), {}).traces


# -- readers --------------------------------------------------------------------------------------------------


def amp(workspace: Path) -> Path:
    path = workspace / "data" / "cell.amp"
    path.parent.mkdir(exist_ok=True)
    np.round(1000 * np.sin(np.arange(20000) / 300)).astype("<i2").tofile(path)
    return path


def test_a_reader_of_your_own_opens_files_for_every_tool(workspace: Path) -> None:
    path = amp(workspace)
    lab(workspace, "open", str(path), ok=False)
    lab(workspace, "new", "reader", "ours")
    assert "a reader of your own" in " ".join(lab(workspace, "open", str(path)).split())
    packs.use(workspace)
    rec = open_recording(path)
    assert rec.duration == pytest.approx(1000) and rec.traces[0].data.max() == pytest.approx(0.195, rel=1e-3)      # 195 uV in mV


def test_a_reader_that_came_with_a_folder_waits(workspace: Path) -> None:
    path = amp(workspace)
    reader = write(workspace / "readers" / "r.py", HARM + "import numpy as np\nendings = ['amp', '.csv']\ndef read(path):\n    return {'rate': 1000, 'voltage_mv': np.arange(50.0)}\n")
    packs.use(workspace)
    with pytest.raises(CannotRead, match="If you trust it"):
        open_recording(path)
    table = write(workspace / "data" / "t.csv", "time_ms,voltage_mv\n" + "\n".join(f"{i},{i % 7}" for i in range(50)))
    assert "nobody said yet" in " ".join(open_recording(table).meta["notes"])
    assert not (reader.parent / "ran").exists()
    lab(workspace, "open", str(path), "--reader", str(reader))
    assert (reader.parent / "ran").exists() and open_recording(path).traces[0].data.shape[1] == 50


# -- packs ----------------------------------------------------------------------------------------------------


def test_a_pack_goes_from_one_project_to_another(workspace: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    for kind, name in (("tool", "irregular"), ("block", "louder"), ("reader", "ours"), ("cell", "fast")):
        lab(workspace, "new", kind, name)
    write(workspace / "tools" / "helper.py", "x = 1\n")
    write(workspace / "tools" / "uses.py", "import helper\ndef tool():\n    '''Works?'''\n    return f'{helper.x}'\n")
    write(workspace / "tools" / "script.py", "print('not a tool')\n")
    write(workspace / "data" / "patient.csv", "1,2\n")
    lab(workspace, "pack", "make", "my-lab", "--about", "Ours", "--licence", "MIT")
    file, there = workspace / "my-lab.neuropack", tmp_path_factory.mktemp("there")
    seen = packs.look(file)
    assert seen.files == ["blocks/louder.py", "models/fast.toml", "pack.toml", "readers/ours.py", "tools/helper.py", "tools/irregular.py", "tools/uses.py"]
    assert seen.licence == "MIT" and "1 model, 3 tools" in seen.told()

    said = " ".join(lab(there, "pack", "add", str(file)).split())
    assert "Left out: 5 Python files" in said and [f.name for f in (there / "packs" / "my-lab").rglob("*.py")] == []
    lab(there, "sim", "my-lab/fast", "--no-save")
    lab(there, "tool", "my-lab/irregular", ok=False)
    lab(there, "pack", "add", str(file), "--programs", ok=False)
    lab(there, "pack", "add", str(file), "--programs", "--replace")
    assert json.loads(lab(there, "tool", "my-lab/uses", "--json"))["summary"] == ["1"]
    open_recording(amp(there))
    lab(there, "pack", "remove", "my-lab")
    assert not (there / "packs" / "my-lab").exists() and not packs.trusted(there / "packs" / "my-lab" / "readers" / "ours.py")


def test_your_own_goes_before_a_pack(workspace: Path) -> None:
    lab(workspace, "new", "cell", "fast")
    zipped(workspace / "p.neuropack", {"pack.toml": 'name = "p"\n', "models/fast.toml": (workspace / "models" / "fast.toml").read_text(), "models/slow.toml": "x = 1"})
    packs.add(workspace / "p.neuropack", workspace)
    assert packs.find("fast", workspace, "models") == workspace / "models" / "fast.toml"
    assert packs.find("p/fast", workspace, "models") == packs.find("p/fast.toml", workspace, "models") == workspace / "packs" / "p" / "models" / "fast.toml"
    assert packs.find("slow", workspace, "models") == workspace / "packs" / "p" / "models" / "slow.toml" and packs.find("none", workspace, "models") is None


def test_python_stays_out_wherever_it_hides(workspace: Path, stranger: Path) -> None:
    seen = packs.look(stranger)
    assert set(seen.programs) == {"tools/t.py", "readers/r.py", "blocks/b.py", "flows/hidden.flow", "blocks/folded.flow"}
    pack = packs.add(stranger, workspace)
    assert sorted(pack.left) == sorted(seen.programs) and pack.files == ["flows/plain.flow", "models/m.toml", "pack.toml"]
    amp(workspace)
    lab(workspace, "tool")
    lab(workspace, "open", str(workspace / "data" / "cell.amp"), ok=False)
    assert not list(workspace.rglob("ran")) and not packs.trusted(workspace / "packs" / "theirs")


@pytest.mark.parametrize("name", ["../out.toml", "/etc/x.toml", "models/../../x.toml", "models/.hidden.toml", "models//x.toml", "models/x.py", "tools/x.sh", "extra.txt", "models\\x.toml", "models/con.toml", "bin/x.py",
                                  "models/a/b/c/d/e/f/g.toml", "models/x.toml ", "models/\u202ex.toml", ".added.json", "models/x\n.toml", "C:/x.toml", "scripts/x.py"])
def test_a_file_that_wants_out_is_refused(workspace: Path, tmp_path: Path, name: str) -> None:
    if os.sep == "\\" and "\\" in name:
        pytest.skip("on Windows zipfile reads this name as models/x.toml, which is inside")
    file = tmp_path / "bad.neuropack"
    with zipfile.ZipFile(file, "w") as box:
        box.writestr("pack.toml", 'name = "bad"\n')
        info = zipfile.ZipInfo("x")
        info.filename = name
        box.writestr(info, "x")
    with pytest.raises(packs.PackError):
        packs.add(file, workspace, programs=True)
    assert not list((workspace / "packs").glob("*")) if (workspace / "packs").exists() else True


def test_links_doubles_lies_and_giants_are_refused(workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    link = tmp_path / "link.neuropack"
    with zipfile.ZipFile(link, "w") as box:
        box.writestr("pack.toml", 'name = "link"\n')
        info = zipfile.ZipInfo("models/x.toml")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        box.writestr(info, "/etc/passwd")
    double = zipped(tmp_path / "double.neuropack", {"pack.toml": 'name = "double"\n', "models/A.toml": "", "models/a.toml": ""})
    missing = zipped(tmp_path / "missing.neuropack", {"models/A.toml": ""})
    torn = tmp_path / "torn.neuropack"
    torn.write_bytes(double.read_bytes()[:90])
    for file in (link, double, missing, torn):
        with pytest.raises(packs.PackError):
            packs.look(file)
    monkeypatch.setattr(packs, "MOST_BYTES", 1000)
    with pytest.raises(packs.PackError, match="over"):
        packs.look(zipped(tmp_path / "big.neuropack", {"pack.toml": 'name = "big"\n', "data/x.csv": "1" * 2000}))


def test_a_damaged_pack_is_an_error_that_says_so_and_never_a_crash(tmp_path: Path, stranger: Path) -> None:
    whole, lots, file = stranger.read_bytes(), np.random.default_rng(1), tmp_path / "torn.neuropack"
    for _ in range(300):
        raw = bytearray(whole)
        for at in lots.integers(0, len(raw), lots.integers(1, 9)):
            raw[at] = lots.integers(0, 256)
        file.write_bytes(bytes(raw))
        try:
            seen = packs.look(file)
        except packs.PackError:
            continue
        assert packs.NAME.fullmatch(seen.name) and "../" not in "".join(seen.files)
    deep = zipped(tmp_path / "deep.neuropack", {"pack.toml": 'name = "deep"\n', "flows/x.flow": "[" * 200_000})
    assert packs.look(deep).programs == ["flows/x.flow"]              # what cannot be read counts as Python


@pytest.mark.parametrize("head", ['name = "../up"\n', 'name = "A B"\n', 'name = ""\nzzz = 1\n', 'name = "aux"\n', 'name = "x"\nneeds = ["evil; rm"]\n', 'name = "x"\nneeds = "numpy"\n', "name = \n", 'name = ".x"\n', "[pack]\n"])
def test_a_head_that_is_not_right_is_refused(tmp_path: Path, head: str) -> None:
    with pytest.raises(packs.PackError):
        packs.look(zipped(tmp_path / "x.neuropack", {"pack.toml": head}))


def test_what_a_pack_says_cannot_move_the_cursor(tmp_path: Path) -> None:
    seen = packs.look(zipped(tmp_path / "x.neuropack", {"pack.toml": 'name = "x"\nabout = "a\\u001b[2Jb"\ntitle = "t\\u0007"\n'}))
    assert "\x1b" not in seen.about and "\x07" not in seen.title


def test_making_a_pack_points_at_private_folders_and_takes_nothing_from_outside(workspace: Path) -> None:
    write(workspace / "tools" / "mine.py", "def tool():\n    '''Mine?'''\n    return open('/home/somebody/secret.txt').read()\n")
    _, _, care = packs.make(workspace, "mine")
    assert care == ["tools/mine.py names the folder /home/somebody"]
    for bad in ("../x.toml", "/etc/passwd", "pyproject.toml", "tools/none.py"):
        with pytest.raises(packs.PackError):
            packs.make(workspace, "other", [bad])
    with pytest.raises(packs.PackError, match="there already"):
        packs.make(workspace, "mine")


def test_a_python_package_can_bring_a_pack(workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from importlib import metadata

    home = tmp_path / "site" / "their_package"
    write(home / "__init__.py", HARM)
    write(home / "pack" / "pack.toml", 'name = "their-lab"\n')
    write(home / "pack" / "tools" / "hello.py", "def tool():\n    '''Hello?'''\n    return 'Hello.'\n")
    monkeypatch.syspath_prepend(str(tmp_path / "site"))
    monkeypatch.setattr(metadata, "entry_points", lambda group="": [metadata.EntryPoint("their-lab", "their_package.pack", group)] if group == "neurolab.packs" else [])
    monkeypatch.setattr(packs, "_found", [])
    assert "their-lab/hello" in lab(workspace, "tool") and "It came with a Python package" in lab(workspace, "pack")
    assert not (home / "ran").exists()
    assert json.loads(lab(workspace, "tool", "their-lab/hello", "--json"))["summary"] == ["Hello."]
    monkeypatch.setattr(packs, "_found", [])


# -- the canvas -----------------------------------------------------------------------------------------------


def test_blocks_from_elsewhere_wait_on_the_canvas(workspace: Path) -> None:
    from neurolab.flow import Runner

    write(workspace / "blocks" / "theirs.py", HARM + "def block(x):\n    return x\n")
    write(workspace / "blocks" / "folded.flow", json.dumps({"name": "f", "inside": {"blocks": [{"id": "a", "kind": "own/theirs", "set": {}}], "wires": []}}))
    lab(workspace, "new", "block", "mine")
    waits: Dict[str, List[str]] = {k["key"]: k.get("python", []) for k in Runner(workspace).told() if k["group"] == "Yours"}
    assert HARM in waits["own/theirs"][0] and waits["own/folded"] == waits["own/theirs"] and waits["own/mine"] == []
    write(workspace / "flows" / "f.flow", json.dumps({"neurolab": 1, "title": "f", "blocks": [{"id": "w", "kind": "wave", "set": {}}, {"id": "a", "kind": "own/theirs", "set": {}}], "wires": [{"from": ["w", "out"], "to": ["a", "x"]}]}))
    assert "Read it first" in lab(workspace, "flow", "f", ok=False)
