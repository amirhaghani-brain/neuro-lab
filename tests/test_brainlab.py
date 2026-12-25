"""The brain workshop and open data, with small made-up data sets instead of downloads."""

import io
import json
from pathlib import Path

import numpy as np
import pytest
from click.testing import CliRunner

from neurolab.cli import main
from neurolab.engine.files import opendata
from neurolab.engine.brains import workshop
from neurolab.engine.brains.brain import regions
from neurolab.engine.files.edf import read_edf
from neurolab.engine.files.importer import open_recording


@pytest.fixture
def shelf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder of open data with invented wiring, fMRI and cells."""
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path / "data"))
    rng = np.random.default_rng(1)
    rs = regions()
    names = [r.side + opendata.DEEP[r.name] if r.lobe == "Deep" else f"{r.side}_{r.name.lower().replace(' ', '')}" for r in rs]
    where = np.array([r.center for r in rs], dtype=float)
    far = np.linalg.norm(where[:, None] - where[None], axis=-1)
    fibres = np.where(far < 70, 9 * np.exp(-far / 30), 0.0)
    np.fill_diagonal(fibres, 0)
    alike = np.exp(-far / 40)
    order = rng.permutation(len(names))
    box = tmp_path / "data" / "hcp"
    box.mkdir(parents=True)
    (box / "regions.csv").write_text(",".join(names[k] for k in order) + "\n")
    for file, m in (("wiring.csv", fibres), ("function.csv", alike)):
        np.savetxt(box / file, m[np.ix_(order, order)], delimiter=",")
    cells = [{"ef__ri": 150 + k % 7, "ef__tau": 20.0, "ef__vrest": -70.0, "ef__threshold_i_long_square": 90.0, "ef__f_i_curve_slope": 0.2,
              "ef__adaptation": 0.02, "tag__dendrite_type": "spiny" if k % 4 else "aspiny", "structure__acronym": "\"MTG\"", "specimen__id": k} for k in range(160)]
    (tmp_path / "data" / "human-cells").mkdir()
    (tmp_path / "data" / "human-cells" / "cells.json").write_text(json.dumps({"msg": cells}))
    opendata.hcp.cache_clear()
    yield tmp_path / "data"
    opendata.hcp.cache_clear()


def recipe(**more: object) -> workshop.Recipe:
    return workshop.Recipe("test", **{**{"rhythm": ""}, **more})  # type: ignore[arg-type]


def edf(path: Path, signals: np.ndarray, labels: list, rate: int = 100) -> Path:
    """A minimal EDF file: whole seconds, whole microvolts."""
    count, seconds = signals.shape[0], signals.shape[1] // rate
    fields = [[f"{n:<16}" for n in labels], [" " * 80] * count, [f"{'uV':<8}"] * count, [f"{-1000:<8}"] * count, [f"{1000:<8}"] * count,
              [f"{-32768:<8}"] * count, [f"{32767:<8}"] * count, [" " * 80] * count, [f"{rate:<8}"] * count, [" " * 32] * count]
    head = f"{'0':<8}{'X':<80}{'X':<80}{'01.01.26'}{'00.00.00'}{256 * (count + 1):<8}{' ' * 44}{seconds:<8}{1:<8}{count:<4}" + "".join("".join(f) for f in fields)
    numbers = np.round((signals + 1000) / 2000 * 65535 - 32768).astype("<i2").reshape(count, seconds, rate)
    path.write_bytes(head.encode("ascii") + numbers.transpose(1, 0, 2).tobytes())
    return path


# -- data ------------------------------------------------------------------------------------------------


def test_a_download_that_is_not_the_right_file_is_thrown_away(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path))
    with pytest.raises(ValueError, match="not the file"):
        opendata.fetch("eeg-rest", opener=lambda url: io.BytesIO(b"something else"))
    assert not list((tmp_path / "eeg-rest").glob("*.edf*"))
    assert not opendata.find("eeg-rest").here


def test_only_https_is_used_and_nothing_personal_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []
    monkeypatch.setattr(opendata.urllib.request, "urlopen", lambda request, timeout: asked.append(request))
    opendata._open("https://example.org/x")
    assert asked[0].header_items() == [("User-agent", "neurolab")]
    with pytest.raises(ValueError):
        opendata._open("http://example.org/x")
    assert all(f.url.startswith("https://") for d in opendata.DATASETS.values() for f in d.files)


def test_missing_data_is_named_with_the_command_that_gets_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workspace: Path) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path / "nothing"))
    out = CliRunner().invoke(main, ["-w", str(workspace), "analyze", "cell", "human-neuron"])
    assert out.exit_code == 1 and "lab data get human-neuron" in out.output.replace("\n", " ")


def test_an_edf_file_gives_back_what_went_in(tmp_path: Path) -> None:
    x = np.stack([100 * np.sin(np.arange(1000) / 7), np.linspace(-500, 500, 1000)])
    rec = read_edf(edf(tmp_path / "a.edf", x, ["O1", "O2"]))
    assert rec.duration == 10_000 and rec.traces[0].labels == ["O1", "O2"]
    np.testing.assert_allclose(rec.traces[0].data, x, atol=0.03)
    (tmp_path / "cut.edf").write_bytes((tmp_path / "a.edf").read_bytes()[:300])
    with pytest.raises(ValueError):
        open_recording(tmp_path / "cut.edf")


def test_an_allen_file_is_read_in_the_usual_units(tmp_path: Path) -> None:
    h5py = pytest.importorskip("h5py")
    with h5py.File(tmp_path / "cell.nwb", "w") as box:
        box["nwb_version"] = "NWB-1.0.6"
        for k, amps in enumerate((-50e-12, 100e-12)):
            for place, data in (("acquisition/timeseries", np.full(2000, -0.070)), ("stimulus/presentation", np.r_[np.zeros(500), np.full(1000, amps), np.zeros(500)])):
                sweep = box.create_group(f"{place}/Sweep_{k + 1}")
                sweep["data"] = data
                sweep["aibs_stimulus_name"] = "Long Square"
                sweep["aibs_stimulus_amplitude_pa"] = amps * 1e12
                sweep.create_dataset("starting_time", data=0.0).attrs["rate"] = 10_000.0
    rec = open_recording(tmp_path / "cell.nwb", sweep="all")
    volts, current = rec.trace("voltage"), rec.trace("current")
    assert volts.data.shape == (2, 2000) and volts.dt == pytest.approx(0.1)
    assert volts.data.mean() == pytest.approx(-70) and sorted(np.round(current.data[:, 700])) == [-50, 100]


# -- the brain ----------------------------------------------------------------------------------------------


def test_the_wiring_is_put_in_the_right_order(shelf: Path) -> None:
    wiring, function = opendata.hcp()
    np.testing.assert_allclose(wiring, wiring.T)
    rs = regions()
    first = next(k for k, r in enumerate(rs) if r.title == "Left precentral")
    near = next(k for k, r in enumerate(rs) if r.title == "Left postcentral")
    away = next(k for k, r in enumerate(rs) if r.title == "Right lateral occipital")
    assert function[first, near] > function[first, away]


def test_a_brain_is_built_and_compared(shelf: Path) -> None:
    built = workshop.build(recipe(), minutes=1)
    found = built.result.meta["data"]
    assert 0 < found["score"] <= 1 and "fMRI" in " ".join(built.result.meta["summary"])
    assert workshop.story(built)["facts"][0]["value"] == f"{found['score']:.2f}"


def test_a_recipe_with_a_mistake_is_explained(tmp_path: Path) -> None:
    file = tmp_path / "mine.toml"
    file.write_text('[wiring]\nfrom = "hcp"\nscail = "root"\n')
    with pytest.raises(ValueError, match="scale"):
        workshop.read_recipe(file)


def test_the_way_scans_are_mixed_is_fair() -> None:
    mixes = workshop._mixes(4, 1)
    assert mixes.shape[1] == 8
    assert set(mixes.sum(axis=1)) == {4} and len(np.unique(mixes, axis=0)) == len(mixes) == 70
    assert mixes[0].tolist() == [False] * 4 + [True] * 4


def test_a_lesion_is_tested_against_chance(shelf: Path) -> None:
    rec = workshop.lesion(recipe(), ["left thalamus"], repeats=4, minutes=1)
    assert 2 / 70 <= rec.meta["data"]["p"] <= 1  # 70 ways to put eight scans into two sets
    assert "Left thalamus" not in rec.meta["data"]["regions"] and len(rec.meta["data"]["score"]) == 75
    with pytest.raises((ValueError, KeyError)):
        workshop.lesion(recipe(), ["left tahlamus"], repeats=4, minutes=1)


def test_a_region_is_rebuilt_from_measured_cells(shelf: Path) -> None:
    rec = workshop.zoom(recipe(), "left precentral", exciting=80, inhibiting=20, duration=600)
    assert rec.units >= 100 and rec.spike_times.size > 0


def test_brain_commands_from_the_terminal(shelf: Path, workspace: Path, pages: list) -> None:
    run = CliRunner()
    made = run.invoke(main, ["-w", str(workspace), "new", "brain", "mine"])
    assert made.exit_code == 0 and workshop.read_recipe(workspace / "models" / "mine.toml").source == "hcp"
    (workspace / "models" / "quick.toml").write_text('[wiring]\nfrom = "hcp"\n[compare]\nfunction = "hcp"\nrhythm = ""\nminutes = 1\n')
    built = run.invoke(main, ["-w", str(workspace), "brain", "build", "quick"])
    assert built.exit_code == 0, built.output
    assert "living brain" in built.output and pages and pages[0].endswith("living-brain.html")
    wrong = run.invoke(main, ["-w", str(workspace), "brain", "lesion", "left tahlamus", "--json"])
    assert wrong.exit_code == 1 and "thalamus" in wrong.output
