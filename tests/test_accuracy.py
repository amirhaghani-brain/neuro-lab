"""The checks against known answers: they agree, and they notice when something does not."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from click.testing import CliRunner

from neurolab.cli import main
from neurolab.engine import accuracy as A
from neurolab.engine.accuracy import checks
from neurolab.engine.accuracy.rows import references

SLOW = {"crowd"}                      # half a minute between them, and the network has its own tests


@pytest.mark.parametrize("check", [c for c in A.CHECKS if not c.needs and c.key not in SLOW], ids=lambda c: c.key)
def test_every_number_agrees(check: A.Check) -> None:
    rows = check.work()
    assert rows and all(r.ok for r in rows), [(r.what, r.got, r.right) for r in rows if not r.ok]


def test_every_check_says_what_it_asks_and_where_the_answer_comes_from() -> None:
    assert len({c.key for c in A.CHECKS}) == len({c.title for c in A.CHECKS}) == len(A.CHECKS) > 20
    assert {c.group for c in A.CHECKS} == set(A.GROUPS) and not {c.key for c in A.CHECKS} & set(A.GROUPS)
    assert all(len(c.source) > 20 and c.asks.endswith(".") and c.seconds > 0 for c in A.CHECKS)
    assert references()["neuron"]["by"].startswith("NEURON") and references()["nest"]["by"].startswith("NEST")


def test_distance_and_digits() -> None:
    row = A.Row("speed", 101.0, 100.0, "m/s", 0.02)
    assert row.off == pytest.approx(0.01) and row.ok and row.digits == pytest.approx(2)
    assert not replace(row, got=103.0).ok and not replace(row, got=float("nan")).ok and not replace(row, got=float("inf")).ok
    assert replace(row, got=100.0).digits == 12
    between = A.Row("rhythm", 11.0, (8.0, 13.0), "Hz")
    assert between.ok and not replace(between, got=13.5).ok
    assert A.Row("count", 3.0, 3.0, "", 0.0).ok and not A.Row("count", 4.0, 3.0, "", 0.0).ok


def test_small_distances_are_never_called_nothing() -> None:
    assert checks.share(0.0) == "0" and checks.share(1e-12) == "< 0.0001%" and checks.share(1e-6) == "0.0001%" and checks.share(0.0123) == "1.2%"


def test_choosing() -> None:
    assert A.choose() == list(A.CHECKS)
    assert {c.group for c in A.choose(["exact"])} == {"exact"}
    assert [c.key for c in A.choose(["axon", "exact", "AXON"])][0] == "axon" and len(A.choose(["axon", "axon"])) == 1
    with pytest.raises(LookupError, match="simulators"):
        A.choose(["nothing"])


def test_a_check_without_its_diagram_is_left_out(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path))
    found = list(A.run(A.choose(["fly-taste", "touching"])))
    assert [o.missing for o in found] == [True, False]
    rec = A.report(found)
    assert "All 2 numbers" in rec.meta["summary"][0] and "lab connectome get fly" in rec.meta["summary"][1]


def test_a_wrong_number_and_a_crash_are_said(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> list:
        raise RuntimeError("no luck")

    wrong = replace(A.CHECKS[0], work=lambda: [A.Row("Speed", 5.0, 4.0, "m/s", 0.1)])
    rec = A.report(list(A.run([wrong, replace(A.CHECKS[1], work=broken)])))
    said = " ".join(rec.meta["summary"])
    assert "0 of 1 numbers" in said and "Speed: 5 m/s, but should be 4 m/s" in said and "no luck" in said
    assert "differs" in json.dumps(rec.meta["panels"])
    monkeypatch.setattr(checks, "CHECKS", (wrong,))
    assert CliRunner().invoke(main, ["accuracy", "--no-save"]).exit_code == 1


def test_the_command(workspace: Path) -> None:
    done = CliRunner().invoke(main, ["-w", str(workspace), "accuracy", "touching", "turns"])
    assert done.exit_code == 0 and "All 7 numbers" in done.output and "Digits that agree" in done.output
    kept = CliRunner().invoke(main, ["-w", str(workspace), "accuracy", "touching", "--json", "--no-save"])
    told = json.loads(kept.output)
    assert told["data"]["checks"][0]["numbers"][0]["right"] == 7.5
    assert told["tables"]["Solved on paper"][0]["Result"] == "agrees"
    listed = CliRunner().invoke(main, ["accuracy", "--list"])
    assert listed.exit_code == 0 and all(c.key in listed.output for c in A.CHECKS)
    assert CliRunner().invoke(main, ["accuracy", "nothing"]).exit_code != 0


def test_the_axon_comes_closer_with_finer_pieces() -> None:
    from neurolab.engine.accuracy.published import axon_speed

    rough, fine = axon_speed(60, 0.01), axon_speed(120, 0.005)
    assert rough < fine < 18.9 and 18.8 - fine < 0.6 * (18.8 - rough)
