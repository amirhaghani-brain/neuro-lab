"""Models on their way out, as programs in other languages, and on their way in from other tools."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from click.testing import CliRunner

import neurolab as nl
from neurolab.cli import main
from neurolab.engine.language.library import names
from neurolab.engine.language.neuro import compile_text
from neurolab.engine.networks.circuit import complete
from neurolab.engine.neurons.simulate import Stimulus, simulate
from neurolab.engine.translate import anywhere
from neurolab.engine.translate.incoming import arrive
from neurolab.studio.exports import Exports, imported

DUEL = """
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 12 ms
  fire when v > -50, then v = -62, pause 2 ms
cell A, B
A -| B  strength 3 nS  toward -80  fade 9 ms  delay 1.5 ms
B -| A  strength 2 mV
push A with 24
push B with 25 from 20 to 180 ms
run 200 ms
"""
CROWD = """
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 ± 1, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms
cell E[24], H[6]
rain on E at 2400 Hz strength 0.6 mV
E -> H  strength 2 mV  chance 40%
H -| E  strength 1.5  fade 8 ms
run 120 ms
"""


#: What a wiring diagram brings along: connections one by one, gap junctions, some neurons only, and input that is lost in the pause.
WIRED = {
    "name": "wired", "time": 200, "dt": 0.1,
    "groups": {"A": {"neuron": "lif", "count": 5, "scatter": 0, "deaf": True, "params": {"t_ref": 1.5}, "names": ["AVAL", "AVAR", "B,x", "D", "E"]}, "B": {"neuron": "adex", "count": 4, "scatter": 0}},
    "synapses": {"m": {"from": "A", "to": "B", "pairs": [[1, 1, 2, 5, 3], [1, 3, 2, 4, 4], [3, 1, 2, 5, 1]], "weight": 3.0, "decay": 5, "delay": 1.5},
                 "n": {"from": "B", "to": "A", "pairs": [[1, 2, 4], [5, 5, 1], [1, 2, 3]], "weight": -1.0, "kind": "kick"},
                 "c": {"from": "B", "to": "A", "pattern": "one-to-one", "weight": 30.0, "kind": "current", "decay": 4, "rise": 1, "only_from": {"B": [2, 4]}, "only_to": {"A": [1, 2]}},
                 "o": {"from": "A", "to": "A", "pattern": "all", "weight": 0.5, "kind": "kick", "only_from": {"A": [1, 2]}, "only_to": {"A": [2, 3, 4]}},
                 "g": {"from": "A", "to": "A", "kind": "gap", "pairs": [[1, 2, 3], [2, 3, 5], [1, 2, 1]], "weight": 0.05},
                 "h": {"from": "A", "to": "B", "kind": "gap", "pattern": "all", "weight": 0.5}},
    "stimuli": {"s": {"to": "A", "current": 400.0, "only": {"A": [1, 3, 5]}}, "t": {"to": "B", "current": 600, "start": 50, "stop": 150, "only": {"B": [2]}}}}


@pytest.fixture
def lab(workspace: Path):
    def run(*words: str, fails: bool = False) -> str:
        done = CliRunner().invoke(main, ["-w", str(workspace), *words])
        assert (done.exit_code != 0) == fails, done.output
        return " ".join(done.output.split())

    return run


HOW = {"rust": ("rustc", ["rustc", "-O", "{file}", "-o", "{model}"], ["{model}"]), "c": ("cc", ["cc", "-O2", "{file}", "-o", "{model}", "-lm"], ["{model}"]),
       "go": ("go", None, ["go", "run", "{file}"]), "javascript": ("node", None, ["node", "{file}"])}


def ran(made: anywhere.Written, folder: Path, build=None, run=None) -> "subprocess.CompletedProcess[str]":
    (folder / made.file).write_text(made.text, encoding="utf-8")
    if build:
        subprocess.run([x.format(file=made.file, model=folder / "model.exe") for x in build], cwd=folder, check=True, capture_output=True, timeout=120)
    return subprocess.run([x.format(file=made.file, model=folder / "model.exe") for x in run or [sys.executable, "-I", "{file}"]], cwd=folder, capture_output=True, text=True, timeout=120)


# -- out ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("target", list(anywhere.TARGETS))
def test_every_target_takes_a_neuron_and_most_take_a_network(target: str) -> None:
    neuron = anywhere.write(simulate("adex", 60), target)
    assert len(neuron.text) > 500 and neuron.file.endswith(anywhere.TARGETS[target].ending) and neuron.run and neuron.needs
    network = compile_text(DUEL, "duel")
    if target == "xppaut":
        with pytest.raises(ValueError, match="single neuron"):
            anywhere.write(network, target)
    else:
        assert len(anywhere.write(network, target).text) > 500


@pytest.mark.parametrize("model", names())
def test_the_program_in_python_finds_the_same_spikes(model: str, tmp_path: Path) -> None:
    done = ran(anywhere.write(simulate(model, 120), "python"), tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "same" in done.stdout.lower()


def test_a_wrong_program_notices_it_itself(tmp_path: Path) -> None:
    made = anywhere.write(simulate("lif", 120), "python")
    text = re.sub(r"(?m)^(v_th\s*=\s*)-50(\.0)?", r"\g<1>-52.0", made.text)
    assert text != made.text
    done = ran(anywhere.Written(made.file, text, made.target, made.needs, made.run, made.check), tmp_path)
    assert done.returncode == 1


@pytest.mark.parametrize("language", list(HOW))
def test_other_languages_give_the_same_network(language: str, tmp_path: Path) -> None:
    program, build, run = HOW[language]
    if not shutil.which(program):
        pytest.skip(f"{program} is not here")
    for text in (DUEL, CROWD):
        source = compile_text(text, "net")
        ours = ran(anywhere.write(source, "python"), tmp_path)
        theirs = ran(anywhere.write(source, language), tmp_path, build, run)
        assert ours.returncode == theirs.returncode == 0, theirs.stdout + theirs.stderr
        if text == DUEL:
            assert "same" in theirs.stdout.lower()


def in_python(source, folder: Path) -> str:
    return ran(anywhere.write(source, "python"), folder).stdout


def test_measured_wiring_and_gap_junctions_go_out_too(tmp_path: Path) -> None:
    for leave in ("", "g h", "m n c o", "o g h"):
        spec = complete({**WIRED, "synapses": {k: v for k, v in WIRED["synapses"].items() if k not in leave.split()}}, "wired")
        said = in_python(spec, tmp_path)
        assert "The same as in NeuroLab" in said and "at most 0.000000 ms apart" in said, (leave, said)
    head = (tmp_path / "wired-voltage.csv").read_text().split("\n")[0]
    assert head.startswith("time_ms,AVAL,AVAR,") and "PAIR_SEAT" in anywhere.write(spec, "rust").text


@pytest.mark.parametrize("language", list(HOW))
def test_other_languages_wire_the_same_neurons(language: str, tmp_path: Path) -> None:
    program, build, run = HOW[language]
    if not shutil.which(program):
        pytest.skip(f"{program} is not here")
    told = ran(anywhere.write(complete(WIRED, "wired"), language), tmp_path, build, run)
    assert "The same as in NeuroLab" in told.stdout, told.stdout + told.stderr


def test_chance_among_some_neurons_and_input_for_some(tmp_path: Path) -> None:
    some = {"name": "some", "time": 300, "dt": 0.1, "groups": {"A": {"neuron": "lif", "count": 40, "deaf": True, "params": {"t_ref": 4}}, "B": {"neuron": "lif", "count": 10}},
            "background": {"r": {"to": "A", "rate": 2000, "weight": 110, "kind": "current", "decay": 5, "only": {"A": list(range(1, 21))}}},
            "synapses": {"m": {"from": "A", "to": "B", "chance": 0.5, "weight": 300.0, "kind": "current", "decay": 5, "only_from": {"A": [1, 2, 3, 30]}, "only_to": {"B": [1, 2, 3]}}}}
    assert "The rates agree with NeuroLab" in in_python(complete(some, "some"), tmp_path)
    who = {int(line.split(",")[1]) for line in (tmp_path / "some-spikes.csv").read_text().split("\n")[1:] if line}
    assert who and who <= {*range(20), 40, 41, 42} and who & {40, 41, 42}
    with pytest.raises(ValueError, match="by chance alone"):
        anywhere.write(complete({**some, "synapses": {"m": {**some["synapses"]["m"], "near": 0.2}}}, "some"), "c")


def test_the_simulators_take_measured_wiring_and_say_what_they_cannot() -> None:
    plan = anywhere.plan_of(complete(WIRED, "wired"))
    assert "gap junctions" in anywhere.refusal(plan, "nest") and "gap junctions" in anywhere.refusal(plan, "neuron")
    brian = anywhere.write(plan, "brian2").text
    compile(brian, "x", "exec")
    assert "(summed)" in brian and "n_syn" in brian and "t_x = TimedArray" in brian      # a stimulus called t would hide Brian's own t
    plan = anywhere.plan_of(complete({**WIRED, "synapses": {k: v for k, v in WIRED["synapses"].items() if k not in "gh"}}, "wired"))
    for target in ("nest", "neuron"):
        text = anywhere.write(plan, target).text
        compile(text, "x", "exec")
        assert "'pairs': [[0, 0, 1, 2, 4], [0, 2, 1, 3, 3], [3, 1, 2, 1, 5]]" in text
    assert "INITIAL { receptor = receptor }" in text                                     # NEURON sets it to 0 otherwise, and every spike goes to the first receptor
    mixed = complete({**WIRED, "groups": {**WIRED["groups"], "C": {"neuron": "lif", "count": 2}}, "synapses": {}}, "wired")
    assert "two names" in anywhere.refusal(anywhere.plan_of(mixed), "nest")


def test_a_diagram_that_is_too_large_for_a_program_says_so() -> None:
    n = 400
    rows = [[i + 1 for i in range(n) for _ in range(n)], [j + 1 for _ in range(n) for j in range(n)]]
    spec = complete({"name": "big", "groups": {"A": {"neuron": "lif", "count": n}}, "synapses": {"m": {"from": "A", "to": "A", "pairs": rows, "weight": 1, "kind": "kick"}}}, "big")
    with pytest.raises(ValueError, match="160,000 connections one by one"):
        anywhere.plan_of(spec)


def test_names_from_a_model_file_cannot_become_code(tmp_path: Path) -> None:
    text = compile_text("neuron class_\n  v' = (rest - v + I) / fn\n  rest = -65, fn = 10\n  fire when v > -50, then v = rest\ncell struct_\npush struct_ with 20\nrun 50 ms\n", "x")
    plan = anywhere.plan_of(text)
    plan.name = 'a """\nimport os; os.abort() #*/ \\'
    for target in anywhere.TARGETS:
        if target in ("brian2",):
            continue
        made = anywhere.write(plan, target)
        assert not re.search(r"(?m)^import os; os\.abort", made.text)
    assert ran(anywhere.write(plan, "python"), tmp_path).returncode == 0


def test_the_export_command(lab, tmp_path: Path) -> None:
    lab("sim", "adex", "-t", "100")
    out = lab("export", "last", str(tmp_path / "mine.rs"))
    assert "Rust" in out and "fn main" in (tmp_path / "mine.rs").read_text(encoding="utf-8")
    lab("export", "last", str(tmp_path / "mine.py"), "--to", "neuron", "--no-check")
    assert "neuron" in (tmp_path / "mine.py").read_text(encoding="utf-8")
    assert "ends in" in lab("export", "last", str(tmp_path / "wrong.rs"), "--to", "nest", fails=True)
    assert "already exists" in lab("export", "last", str(tmp_path / "mine.rs"), fails=True)


# -- in: XPPAUT -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("model", names())
def test_a_neuron_comes_back_from_xppaut_with_the_same_spikes(model: str) -> None:
    for stimulus in (None, Stimulus("sine", start=20, frequency=6)):
        before = simulate(model, 200, stimulus=stimulus)
        made = arrive(Path("it.ode"), anywhere.write(before, "xppaut", check=False).text)
        after = compile_text(made.text, "it").run()
        assert after.spike_times.size == before.spike_times.size
        if after.spike_times.size and model not in ("adex", "hh"):                     # these two are solved in another way by themselves
            assert np.abs(after.spike_times - before.spike_times).max() < 0.06


ODE = """# A neuron with everything
par gca=1.33,vk=-.7, vl=-.5
p gl=.5 om=1
param v1=-.01 v2=.15 v3=.1 v4=.145 iapp=.12
number gk=2
minf(x)=.5*(1+tanh((x-v1)/v2))
ninf(x)=.5*(1+tanh((x-v3)/v4))
lam(x)= phi*cosh((x-v3)/ \\
   (2*v4))
phi=.333
dv/dt=(iapp+gl*(vl-V)+gk*w*(vk-V)-gca*minf(V)*(V-1) + kick)*om
w'=lam(v)*(ninf(v)-w)*om
kick=if(t>5&t<8)then(.2)else(0*heav(v)+0*mod(t,3))
aux ica=gca*minf(v)
init v=-.4 w=0
@ total=150,dt=.02
done
nothing after this line counts [
"""


def test_an_xppaut_file_becomes_a_program_that_can_be_read() -> None:
    made = arrive(Path("ml.ode"), ODE)
    program = compile_text(made.text, "ml")
    assert made.source == "XPPAUT" and "# A neuron with everything" in made.text
    assert "push A with 0.12" in made.text and "minf = 0.5 * (1 + tanh((v - v1) / v2))" in made.text
    assert any("iapp is the current I" in n for n in made.notes) and any("aux" in n for n in made.notes)
    assert program.spec["time"] == 150 and np.isfinite(program.run().traces[0].data).all()


@pytest.mark.parametrize("line, why", [
    ("x[1..9]'=-x[j]", "Line 2 has an array"), ("wiener w", "Line 2 has random input"), ("v'=-delay(v,3)", "a delay"), ("table f f.tab", "Line 2 has a table"),
    ("v'=-v+", "Line 2: I cannot read the expression"), ("v'=-v+g*3", "uses g without saying"), ("v'=-v*besselj(0,v)", "Bessel"), ("@ meth=discrete", "map in steps"),
    ("v'=__import__('os')", "I cannot read|cannot take over"), ("v'=v.real", "."), ("x(t+1)=3*x", "map in steps"),
])
def test_what_xppaut_has_and_neurolab_has_not_is_refused_with_its_line(line: str, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        arrive(Path("x.ode"), f"par a=1\n{line}\ndone\n")


# -- in: NeuroML ----------------------------------------------------------------------------------------

CHANNELS = """<?xml version="1.0" encoding="UTF-8"?>
<neuroml xmlns="http://www.neuroml.org/schema/neuroml2" id="channels">
  <ComponentType name="own_inf" extends="baseVoltageDepVariable">
    <Constant name="VOLT" dimension="voltage" value="1 mV"/>
    <Dynamics><DerivedVariable name="x" exposure="x" dimension="none" value="1 / (1 + exp((V + 35) / -7.2))"/><DerivedVariable name="V" dimension="none" value="v / VOLT"/></Dynamics>
  </ComponentType>
  <ComponentType name="own_tau" extends="baseVoltageDepTime">
    <Constant name="MS" dimension="time" value="0.001 s"/><Constant name="VOLT" dimension="voltage" value="0.001 V"/>
    <Dynamics><DerivedVariable name="V" dimension="none" value="v / VOLT"/>
      <ConditionalDerivedVariable name="t" exposure="t" dimension="time"><Case condition="V .lt. ( -60 )" value="0.2 * MS"/><Case value="(0.05 + 0.15 * exp((V + 60) / -20)) * MS"/></ConditionalDerivedVariable></Dynamics>
  </ComponentType>
  <ionChannelPassive id="pas" conductance="10pS"/>
  <ionChannelHH id="na" conductance="20pS" species="na">
    <gate id="m" type="gateHHtauInf" instances="3"><q10Settings type="q10ExpTemp" q10Factor="3" experimentalTemp="10 degC"/><timeCourse type="own_tau"/><steadyState type="own_inf"/></gate>
    <gateHHrates id="h" instances="1"><forwardRate type="HHExpRate" rate="70 per_s" midpoint="-60mV" scale="-0.02V"/><reverseRate type="HHSigmoidRate" rate="1per_ms" midpoint="-30mV" scale="10mV"/></gateHHrates>
  </ionChannelHH>
  <ionChannelHH id="kv" conductance="10pS" species="k">
    <gateHHrates id="n" instances="4"><forwardRate type="HHExpLinearRate" rate="0.1per_ms" midpoint="-50mV" scale="10mV"/><reverseRate type="HHExpRate" rate="0.125per_ms" midpoint="-60mV" scale="-80mV"/></gateHHrates>
  </ionChannelHH>
</neuroml>"""
CELLS = """<neuroml xmlns="http://www.neuroml.org/schema/neuroml2" id="net">
  <include href="channels.nml"/>
  <cell id="hh">
    <morphology id="mm"><segment id="0" name="soma"><proximal x="0" y="0" z="0" diameter="20"/><distal x="0" y="25" z="0" diameter="20"/></segment></morphology>
    <biophysicalProperties id="bb"><membraneProperties>
      <channelDensity id="l" ionChannel="pas" condDensity="1 S_per_m2" erev="-65mV" ion="non_specific"/>
      <channelDensity id="nad" ionChannel="na" condDensity="60 mS_per_cm2" erev="50mV" ion="na"/>
      <channelDensity id="kd" ionChannel="kv" condDensity="12 mS_per_cm2" erev="-90mV" ion="k"/>
      <spikeThresh value="0mV"/><specificCapacitance value="1.0 uF_per_cm2"/><initMembPotential value="-65mV"/></membraneProperties></biophysicalProperties>
  </cell>
  <iafRefCell id="fine" leakReversal="-60mV" thresh="-50mV" reset="-65mV" C="0.2nF" leakConductance="0.01uS" refract="4ms"/>
  <pulseGenerator id="p" delay="50ms" duration="250ms" amplitude="0.4nA"/>
  <expTwoSynapse id="ex" gbase="1.5nS" erev="0mV" tauRise="0.5ms" tauDecay="4ms"/>
  <network id="net1" type="networkWithTemperature" temperature="20 degC">
    <population id="big" component="hh" size="1"/><population id="small" component="fine" size="3"/>
    <projection id="pr" presynapticPopulation="big" postsynapticPopulation="small" synapse="ex"><connectionWD id="0" preCellId="../big/0/hh" postCellId="../small/2/fine" weight="8" delay="3ms"/></projection>
    <explicitInput target="big[0]" input="p"/>
  </network>
</neuroml>"""


def test_a_neuroml_network_keeps_its_numbers() -> None:
    made = arrive(Path("net.nml"), CELLS, {"channels.nml": CHANNELS})
    text = made.text
    assert "C = 200, g = 10, rest = -60" in text and "pause rests" in text                 # pF, nS, mV
    assert "g_leak = 0.1" in text and "g_na = 60" in text and "warm_m = 3" in text          # per area, and three times as fast at 10 degrees more
    assert "b_h = 1 / (1 + exp(-(v + 30) / 10))" in text and "a_n = 0.1 / exprel(-(v + 50) / 10)" in text and "a_h = 0.07 *" in text
    assert "big -> small_2 strength 12 nS toward 0 fade 4 ms rise 0.5 ms delay 3 ms" in text
    area = np.pi * 20 * 25
    pushed = float(re.search(r"push big with ([\d.]+) from 50 to 300 ms", text).group(1))
    assert pushed == pytest.approx(400 * 100 / area, rel=1e-5)
    run = compile_text(text, "net").run()
    assert np.sum(run.spike_ids == 0) > 20 and run.traces[0].data[0].max() > 20


def test_a_neuroml_file_says_what_is_missing_or_wrong() -> None:
    def why(text: str, **others: str) -> str:
        with pytest.raises(ValueError) as error:
            arrive(Path("net.nml"), text, others)
        return str(error.value)

    assert "channels.nml" in why(CELLS)
    assert "should be a capacitance" in why(CELLS.replace('C="0.2nF"', 'C="0.2nS"'), **{"channels.nml": CHANNELS})
    assert "entities" in why('<!DOCTYPE x [<!ENTITY a "b">]>' + CELLS)
    assert "not a complete XML" in why("<neuroml><cell>") and "not NeuroML 2" in why("<svg/>")
    assert "one point" in why(CELLS.replace("</morphology>", '<segment id="1"><distal x="0" y="90" z="0" diameter="2"/></segment></morphology>'), **{"channels.nml": CHANNELS})
    assert "only 3" in why(CELLS.replace("../small/2/", "../small/7/"), **{"channels.nml": CHANNELS})


def test_an_included_file_is_only_read_beside_the_first(tmp_path: Path) -> None:
    home = tmp_path / "a" / "model"
    home.mkdir(parents=True)
    (tmp_path / "secret.nml").write_text(CHANNELS, encoding="utf-8")
    (home / "net.nml").write_text(CELLS.replace("channels.nml", "../../secret.nml"), encoding="utf-8")
    with pytest.raises(ValueError, match="secret.nml"):
        arrive(home / "net.nml")
    (home / "channels.nml").write_text(CHANNELS, encoding="utf-8")
    (home / "net.nml").write_text(CELLS, encoding="utf-8")
    assert "neuron hh" in arrive(home / "net.nml").text


def test_the_window_sorts_out_which_file_comes_first(tmp_path: Path) -> None:
    got = imported({"files": {"channels.nml": CHANNELS, "net.nml": CELLS}})
    assert got["name"] == "net.neuro" and "neuron hh" in got["text"] and got["source"] == "NeuroML"
    with pytest.raises(ValueError, match="ends in"):
        imported({"files": {"a.txt": "x"}})
    page = Exports(tmp_path, lambda _: None)
    out = page({"text": got["text"], "name": got["name"], "to": "rust", "check": True})
    assert "fn main" in out["text"] and out["neurons"] == 4
    assert page.save("net.rs", out["text"])["path"] == "exports/net.rs"
    with pytest.raises(ValueError):
        page.save(".rs", "x")


def test_the_import_command_and_the_python_functions(lab, workspace, tmp_path: Path) -> None:
    source = tmp_path / "my model.ode"
    source.write_text(ODE, encoding="utf-8")
    said = lab("import", str(source))
    assert "lab sim my_model" in said and (workspace / "models" / "my_model.neuro").is_file()
    assert "already exists" in lab("import", str(source), fails=True)
    lab("sim", "my_model", "-t", "50")
    model = nl.open_model(source)
    assert "neuron my_model" in model.text
    result = model.run(150)
    path = nl.export(result, tmp_path / "again.js")
    assert "NeuroLab" in path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="ends in"):
        nl.export(result, tmp_path / "again.js", to="rust")
