"""Wiring diagrams: read, asked, changed, run, used in programs, and shown in the window. Nothing is downloaded."""

import json
import struct

import numpy as np
import pytest
from click.testing import CliRunner

import neurolab as nl
from neurolab.cli import main
from neurolab.engine.connectomes import measure
from neurolab.engine.connectomes.diagram import Connectome
from neurolab.engine.connectomes.edits import SENTENCES
from neurolab.engine.connectomes.findings import card, needed, outcome, overview, way
from neurolab.engine.connectomes.grow import grow
from neurolab.engine.connectomes.run import let_run
from neurolab.engine.connectomes.shelf import keep_own, open_connectome, whereis
from neurolab.engine.connectomes.sources import PUBLISHED
from neurolab.engine.connectomes.tables import open_diagram, save_diagram
from neurolab.engine.language.neuro import compile_text

TABLE = """pre,post,synapses,kind,transmitter
S1,A,60,chemical,acetylcholine
S2,A,60,chemical,acetylcholine
A,B,200,chemical,acetylcholine
B,M,200,chemical,acetylcholine
H,B,200,chemical,gaba
A,B,2,electrical,
"""
NEURONS = """id,class,x,y,z
S1,sensory,0,0,0
S2,sensory,0,10,0
A,inter,20,0,0
B,inter,40,0,0
M,motor,60,0,0
H,inter,40,20,0
"""


@pytest.fixture
def table(tmp_path):
    (tmp_path / "small.csv").write_text(TABLE)
    (tmp_path / "small-neurons.csv").write_text(NEURONS)
    return tmp_path / "small.csv"


@pytest.fixture
def small(table) -> Connectome:
    return open_diagram(table)


# -- reading and writing ------------------------------------------------------------


def test_a_table_becomes_a_diagram(small) -> None:
    assert len(small) == 6 and small.chemical.size == 5 and small.electrical.size == 1
    assert small.sign[small.find("H")] == -1 and small.sign[small.find("A")] == 1
    assert small.place is not None and list(small.names(small.find("class=sensory"))) == ["S1", "S2"]


@pytest.mark.parametrize("ending", [".csv", ".graphml", ".npz"])
def test_what_is_written_can_be_read_again(small, tmp_path, ending) -> None:
    file = tmp_path / f"copy{ending}"
    small.save(file) if ending == ".npz" else save_diagram(small, file)
    again = open_diagram(file)
    for one, two in ((small.chemical, again.chemical), (small.electrical, again.electrical)):
        assert {(small.ids[a], small.ids[b], n) for a, b, n in zip(one.pre, one.post, one.count)} == {(again.ids[a], again.ids[b], n) for a, b, n in zip(two.pre, two.post, two.count)}
    assert {i: s for i, s in zip(small.ids, small.sign)} == {i: s for i, s in zip(again.ids, again.sign)}


def test_a_square_table_and_long_ids(tmp_path) -> None:
    (tmp_path / "square.csv").write_text(",X,Y\nX,0,3\nY,2,0\n")
    c = open_diagram(tmp_path / "square.csv")
    assert sorted(zip(c.ids[c.chemical.pre], c.ids[c.chemical.post], c.chemical.count)) == [("X", "Y", 3), ("Y", "X", 2)]
    (tmp_path / "fly.csv").write_text("pre_id,post_id,syn_count\n720575940624547622,720575940624547623,4\n")
    assert set(open_diagram(tmp_path / "fly.csv").ids) == {"720575940624547622", "720575940624547623"}       # a float would make them one neuron
    (tmp_path / "spoilt.csv").write_text("pre_id,post_id,syn_count\n7.20575940624548E+17,7.20575940624547E+17,4\n")
    with pytest.raises(ValueError, match="(?i)text|rounded|digits"):
        open_diagram(tmp_path / "spoilt.csv")


def test_a_number_below_zero_holds_back(tmp_path) -> None:
    (tmp_path / "signed.csv").write_text("pre,post,weight\nA,B,-3\nB,A,2\n")
    c = open_diagram(tmp_path / "signed.csv")
    assert c.sign[c.find("A")] == -1 and c.sign[c.find("B")] == 0 and sorted(c.chemical.count) == [2, 3]


@pytest.mark.parametrize("text", ["", "a\n1\n", "pre,post,synapses\nA,B,many\n", "pre,post\n"])
def test_a_broken_table_is_refused_in_words(tmp_path, text) -> None:
    (tmp_path / "bad.csv").write_text(text)
    with pytest.raises(ValueError) as said:
        open_diagram(tmp_path / "bad.csv")
    assert len(str(said.value)) > 15


# -- asking -------------------------------------------------------------------------


def test_finding_partners_and_ways(small) -> None:
    assert [small.names(i) for i, *_ in small.partners("A", "to")] == ["B"]
    assert {small.names(i) for i, *_ in small.partners("A", "from")} == {"S1", "S2"}
    assert [small.names(i) for i, *_ in small.path("S1", "M")] == ["S1", "A", "B", "M"]
    assert not small.path("M", "S1")
    assert dict(zip(small.ids, small.reach("S1", 2))) == {"S1": 0, "A": 1, "B": 2, "S2": -1, "M": -1, "H": -1}
    assert list(small.names(small.find("S*, M"))) == ["S1", "S2", "M"]
    with pytest.raises(LookupError, match="Did you mean"):
        small.find("clas=motor")


def test_measures_of_a_diagram_that_is_known() -> None:
    ring = Connectome.made("ring", [f"n{i}" for i in range(10)], (list(range(10)), [(i + 1) % 10 for i in range(10)], [1] * 10))
    assert measure.largest_part(ring).size == 10 and measure.returned(ring.chemical, 10) == 0 and measure.clustering(ring) == 0
    assert measure.steps_apart(ring) == pytest.approx(5)             # 1 to 9 steps, on average 5
    pair = Connectome.made("pair", list("abc"), ([0, 1, 1], [1, 0, 2], [1, 1, 1]))
    assert measure.returned(pair.chemical, 3) == pytest.approx(2 / 3)


def test_joining_at_random_keeps_every_neurons_number_of_partners(small) -> None:
    c = grow("web", "chance", 80, partners=8)
    other = c.scrambled(3)
    for one, two in zip(c.degree(), other.degree()):
        np.testing.assert_array_equal(one, two)
    assert set(zip(c.chemical.pre, c.chemical.post)) != set(zip(other.chemical.pre, other.chemical.post))
    assert not (other.chemical.pre == other.chemical.post).any()


# -- changing -----------------------------------------------------------------------


def test_changes_make_a_new_diagram(small) -> None:
    c = small.edit("remove H", "A -> B = 7; A -> M = 3", "add N class=motor", "B -> N = 5", "N holds back", "call ends = M, N")
    assert len(small) == 6 and len(c) == 6 and "H" not in set(c.ids)
    joined = {(c.ids[a], c.ids[b]): n for a, b, n in zip(c.chemical.pre, c.chemical.post, c.chemical.count)}
    assert joined["A", "B"] == 7 and joined["A", "M"] == 3 and joined["B", "N"] == 5
    assert c.sign[c.find("N")] == -1 and set(c.names(c.find("ends"))) == {"M", "N"}
    assert len(c.notes) >= len(small.notes) + 6                          # it remembers what was done to it
    assert not (small.edit("A -> B = 0").chemical.post == small.find("B")[0]).sum() == (small.chemical.post == small.find("B")[0]).sum()
    assert small.edit("A -> B * 0.5").chemical.count.sum() == small.chemical.count.sum() - 100
    with pytest.raises(ValueError, match="do not understand"):
        small.edit("make it better")


def test_every_sentence_that_is_offered_works() -> None:
    names = ["AVAL", "AVAR", "AVBL", "MN9", "N1", "X", "Y"]
    c = Connectome.made("all", names, ([0, 0, 2, 3, 5], [2, 1, 3, 5, 6], [9] * 5), labels={"class": ["inter"] * 3 + ["motor"] * 2 + ["inter"] * 2}, sets={"sugar-shiu": [0]})
    for sentence in SENTENCES:
        assert isinstance((c.without("N1") if sentence.startswith("add") else c).edit(sentence), Connectome), sentence


# -- running ------------------------------------------------------------------------


def test_the_signal_follows_the_wiring(small) -> None:
    assert let_run(small, {"S1": 5}, ms=20).how == "graded"               # it has a gap junction, as the worm has
    small = small.edit("A -- B = 0")
    free = let_run(small, {"class=sensory": 120}, ms=400, trials=3, seed=2)
    rate = dict(zip(small.ids, free.rate))
    assert free.how == "spikes" and rate["A"] > 20 and rate["M"] > 5 and rate["H"] == 0
    held = let_run(small, {"class=sensory": 120, "H": 150}, ms=400, trials=3, seed=2)
    assert held.rate[small.find("M")] < rate["M"] / 2                    # H holds B back
    cut = let_run(small, {"class=sensory": 120}, silent="A", ms=400, trials=3, seed=2)
    assert cut.rate[small.find("M")] == 0
    again = let_run(small, {"class=sensory": 120}, ms=400, trials=3, seed=2)
    np.testing.assert_array_equal(free.rate, again.rate)


def test_one_synapse_lifts_the_voltage_as_much_as_published() -> None:
    """Shiu et al. 2024: 0.275 mV for a synapse, a threshold 7 mV above rest, 20 ms and 5 ms."""
    t = np.arange(0, 100, 0.001)
    peak = (5 / 15 * (np.exp(-t / 20) - np.exp(-t / 5))).max() * 0.275   # of the voltage, after one spike through one synapse
    needed_ = 7 / peak
    for synapses, fires in ((np.ceil(needed_) + 1, True), (np.floor(needed_) - 1, False)):
        c = Connectome.made("two", ["a", "b"], ([0], [1], [synapses]), sign=[1, 1])
        got = let_run(c, {"a": 2}, ms=2000, trials=1, seed=2)
        when, which = got.spikes[0]
        assert (which == 0).sum() >= 2 and np.diff(when[which == 0]).min() > 150        # one by one, so that they do not add up
        assert bool((which == 1).any()) == fires, synapses


def test_a_diagram_without_spikes_settles_where_the_equations_say() -> None:
    """Two cells with a gap junction, a current into one: 10 pS of leak each, 100 pS between them."""
    c = Connectome.made("pair", ["a", "b"], (), ([0], [1], [1]))
    got = let_run(c, {"a": 2.0}, ms=6000, how="graded")
    a = 2.0 * 1000 * (10 + 100) / ((10 + 100) ** 2 - 100 ** 2)
    assert got.volts is not None
    np.testing.assert_allclose(got.volts[:, -1] - got.volts[:, 0], [a, a * 100 / 110], rtol=0.01)


def test_findings_are_recordings_with_a_report(small, tmp_path) -> None:
    from neurolab.views.report import render_report

    free = let_run(small, {"class=sensory": 120}, ms=300, trials=2)
    cut = let_run(small, {"class=sensory": 120}, ms=300, trials=2, silent="A")
    for rec in (overview(small, chance=2), card(small, "A"), way(small, "S1", "M"), outcome(free, watch="M"), outcome(cut, free, watch="M"), needed(small, {"class=sensory": 120}, "M", ms=300, trials=2)):
        page = render_report(rec, {"title": rec.name})
        assert len(page) > 5000 and "NaN" not in page.split("<script", 1)[0]
    told = needed(small, {"class=sensory": 120}, "M", ms=300, trials=2)
    assert any("A" in str(row) for p in told.meta["panels"] for row in p.get("rows", []))


# -- the shelf ----------------------------------------------------------------------


def test_diagrams_of_your_own_are_kept_and_found(small, tmp_path) -> None:
    keep_own(small, "mine", tmp_path)
    assert len(open_connectome("mine", tmp_path)) == 6
    with pytest.raises(ValueError, match="(?i)already|there is"):
        keep_own(small, "mine", tmp_path)
    keep_own(small.edit("remove H"), "mine", tmp_path, force=True)
    assert len(open_connectome("mine", tmp_path)) == 5
    for name in ("../out", "a/b", "", "worm"):
        with pytest.raises(ValueError):
            keep_own(small, name, tmp_path)
    with pytest.raises(LookupError, match="Did you mean mine"):
        whereis("mime", tmp_path)


def test_a_published_diagram_says_where_it_is_from(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path))
    with pytest.raises(LookupError, match="lab connectome get worm"):
        open_connectome("worm", tmp_path)
    for p in PUBLISHED.values():
        assert "doi:" in p.cite and p.licence and p.home.startswith("https://") and all(len(f.sha256) == 64 for f in p.files)


@pytest.mark.parametrize("rule", ["space", "chance", "layers", "ring"])
def test_grown_diagrams_have_what_was_asked_for(rule) -> None:
    c = grow("g", rule, 300, partners=10, calming=0.25, seed=5)
    out, _ = c.degree()
    assert len(c) == 300 and abs(out.mean() - 10) < 3 and abs((c.sign < 0).mean() - 0.25) < 0.08
    assert not (c.chemical.pre == c.chemical.post).any()
    same = grow("g", rule, 300, partners=10, calming=0.25, seed=5)
    np.testing.assert_array_equal(c.chemical.post, same.chemical.post)


# -- in programs --------------------------------------------------------------------

PROGRAM = """neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms
cell N from small
N -> N wired strength 1 mV
N -- N wired strength 0.02
push N[S1, S2] with 25
run 400 ms
"""


def test_a_program_takes_its_cells_from_a_diagram(small, tmp_path) -> None:
    keep_own(small, "small", tmp_path)
    program = compile_text(PROGRAM, "wired", folder=tmp_path)
    rec = program.run()
    counts = np.bincount(rec.spike_ids, minlength=6)
    assert counts[small.find("S1")] > 5 and counts[small.find("A")] > 0 and counts[small.find("H")] == 0
    joined = {q["name"]: q["count"] for q in rec.meta["synapses"]}
    assert sorted(joined.values()) == [1, 5]
    with pytest.raises(ValueError, match="(?i)line 5"):
        compile_text(PROGRAM.replace("from small", "from nowhere"), "wired", folder=tmp_path)


def test_gap_junctions_and_lost_input() -> None:
    cell = "neuron still\n  v' = (rest - v + I) / tau\n  rest = 0, tau = 10 ms\n"
    rec = compile_text(cell + "cell still A, B\nA -- B strength 1\npush A with 9\nrun 300 ms\n", "gap").run()
    a, b = rec.trace("voltage").data[:, -1]
    assert (a, b) == (pytest.approx(6, abs=0.01), pytest.approx(3, abs=0.01))        # 9 = 2a - b and 0 = 2b - a
    fires = "neuron leaky\n  v' = (rest - v + I) / tau\n  rest = 0, tau = 20 ms\n  fire when v > 10, then v = 0, pause 10 ms{}\n"
    many = [compile_text(fires.format(word) + "cell leaky A, B\nA -> B strength 6 mV\npush A with 60\nrun 1000 ms\n", "deaf").run() for word in ("", " deaf")]
    heard, lost = (np.bincount(r.spike_ids, minlength=2)[1] for r in many)
    assert lost <= heard


# -- commands -----------------------------------------------------------------------


def run(tmp_path, *words):
    done = CliRunner().invoke(main, ["-w", str(tmp_path), "connectome", *words])
    return done.exit_code, done.output


def test_the_commands_work_together(table, tmp_path) -> None:
    code, said = run(tmp_path, "open", str(table), "--to", "mine")
    assert code == 0, said
    for words in (("show", "mine", "--chance", "2"), ("show", "mine", "A"), ("find", "mine", "class=inter"), ("path", "mine", "S1", "M"), ("edit", "mine", "remove H", "--to", "free"),
                  ("run", "mine", "-d", "class=sensory=120", "--watch", "M", "--time", "300ms", "--trials", "2"), ("needs", "mine", "-d", "class=sensory=120", "--watch", "M", "--time", "300ms", "--trials", "2"),
                  ("grow", "made", "--rule", "ring", "-n", "40"), ("save", "mine", str(tmp_path / "out.graphml"))):
        code, said = run(tmp_path, *words)
        assert code == 0 and "Traceback" not in said, (words, said)
    assert (tmp_path / "out.graphml").is_file() and {p.stem for p in (tmp_path / "connectomes").glob("*.npz")} == {"mine", "free", "made"}
    code, said = run(tmp_path, "show", "nowhere")
    assert code != 0 and "Traceback" not in said and "nowhere" in said
    assert len(nl.connectome("free", tmp_path)) == 5


# -- in the window ------------------------------------------------------------------


@pytest.fixture
def window(small, tmp_path, monkeypatch):
    from test_studio import Window

    monkeypatch.setenv("NEUROLAB_DATA", str(tmp_path / "data"))
    keep_own(small, "small", tmp_path)
    w = Window(tmp_path)
    yield w
    w.close()


def unpacked(data: bytes):
    size = struct.unpack("<I", data[:4])[0]
    head, rest = json.loads(data[4:4 + size]), data[4 + size:]
    return head, {k: np.frombuffer(rest, {"f32": "<f4", "i32": "<i4", "u8": "u1"}[kind], many, at) for k, (kind, at, many) in head["arrays"].items()}


def test_the_window_draws_and_answers(window, small) -> None:
    status, shelf = window.json("/api/wiring/shelf")
    assert status == 200 and [d["name"] for d in shelf["own"]] == ["small"] and not any(p["here"] for p in shelf["published"])
    status, data, _ = window.ask("/api/wiring/picture?name=small")
    head, arrays = unpacked(data)
    assert status == 200 and head["neurons"] == 6 and arrays["place"].size == 18 and [int(k) - 1 for k in arrays["sign"]] == [int(k) for k in small.sign]
    changed = "%5B%22remove%20H%22%5D"
    assert unpacked(window.ask(f"/api/wiring/picture?name=small&edits={changed}")[1])[0]["neurons"] == 5
    found, who = unpacked(window.ask("/api/wiring/find?name=small&who=class%3Dsensory")[1])
    assert found["count"] == 2 and [int(i) for i in who["who"]] == [int(i) for i in small.find("class=sensory")]
    assert window.ask("/api/wiring/card?name=small&who=A")[0] == 200
    assert window.json("/api/wiring/one?name=small&at=0")[1]["name"] == small.names(0)


@pytest.mark.parametrize("ask", ["picture?name=../small", "picture?name=/etc/passwd", "picture?name=small.npz", "picture?name=", "picture?name=small&edits=%5B1%5D", "picture?name=small&edits=no",
                                 "one?name=small&at=99", "one?name=small&at=-1", "card?name=small&at=77", "find?name=small&who=nobody", "played?run=../../x", "picture?name=worm"])
def test_the_window_refuses_what_it_should(window, ask) -> None:
    status, data, _ = window.ask(f"/api/wiring/{ask}")
    assert 400 <= status < 500, (status, data[:200])
    assert b"Traceback" not in data and b"/home" not in data
