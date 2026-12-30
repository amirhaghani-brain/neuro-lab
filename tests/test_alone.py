"""Pages that stand alone: a part of the Studio in one file, with everything it needs inside."""

import base64
import gzip
import json
import re
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pytest

import neurolab as nl
from neurolab.engine import stage
from neurolab.engine.brains import brain
from neurolab.views import alone, docs

PROGRAM = """
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = rest
cell A[3]
push A with 20
"""


def inside(page: str) -> Dict[str, Any]:
    """What the page carries, after checking that it asks nobody for anything."""
    assert "default-src 'none'" in page and not re.search(r"""(src|href)=["']?(https?:)?//|@import""", page)
    assert not re.search(r"__[A-Z]{3,}__", page)
    return json.loads(re.search(r'<script type="application/json" id="given">(.*?)</script>', page, re.S)[1])


def read(given: Dict[str, Any], name: str) -> bytes:
    return gzip.decompress(base64.b64decode(given["files"][name]))


def test_a_brain_of_its_own_brings_its_wiring_and_its_story() -> None:
    wiring = np.zeros((76, 76))
    wiring[3, 5] = 2.0
    story = {"title": "Mine </script>", "state": "rest", "params": {**brain.resolve("rest"), "coupling": 33.0}, "facts": [], "notes": ["Measured."], "cite": []}
    page = alone.render_brain(wiring, story)
    given = inside(page)
    head, model = json.loads(read(given, "/brain/head.json")), json.loads(read(given, "/brain/model.json"))
    assert "Mine &lt;/script&gt;" in page and head["story"]["notes"] == ["Measured."] and head["own"]
    assert head["wires"] == [[5, 3, 2.0]] and np.count_nonzero(model["wiring"]) == 1
    assert model["presets"][0]["params"]["coupling"] == 33.0 and len(model["presets"]) == len(brain.PRESETS)
    assert read(given, "/brain/mesh") == brain.mesh_bytes()


def test_results_and_charts_of_a_script_fit_in_one_page(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda link: opened.append(link))
    monkeypatch.chdir(workspace)
    monkeypatch.setattr(stage, "PANELS", [])
    result = nl.neuro(PROGRAM, 50)
    nl.plot([1, 4, 2])
    path = nl.show(result, title="A test")
    given = inside(path.read_text(encoding="utf-8"))
    assert opened == [path.as_uri()] and [t[1] for t in given["tracks"]] == ["/shown/1"] and len(given["charts"]) == 1
    head = json.loads(read(given, "/shown/1.json"))
    assert head["kind"] == "network" and head["duration"] == 50 and "spikes" in json.loads(read(given, "/shown/1.end"))
    assert "/shape/small%20pyramidal/3" in given["files"]


def test_an_empty_page_says_what_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="nothing to show"):
        alone.render_shown([])


PROGRAMS = [found for page in ("maths", "python") for found in re.findall(r"^```python ([^\n]*)\n(.*?)^```", (Path(docs.__file__).parents[1] / "docs" / f"{page}.md").read_text(encoding="utf-8"), re.M | re.S)]


@pytest.mark.parametrize("name, code", PROGRAMS)
def test_every_program_of_the_guide_runs(name: str, code: str, workspace: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.chdir(workspace)
    monkeypatch.setattr("webbrowser.open", lambda link: None)
    exec(compile(code, name, "exec"), {"__name__": "__main__"})
    assert capsys.readouterr().out.strip()
