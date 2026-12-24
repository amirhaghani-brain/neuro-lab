<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <b>Simulate neurons, open recordings, fit models to them, and know whether to trust the result.</b><br>
  In the terminal, on your own computer, next to Brian 2, NEURON, Nengo, snnTorch and Neo.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="The dashboard: a turning anatomical brain on the left, your jobs and last runs on the right" width="860">
</p>

## Install

```bash
pip install neurolab-cli
```

Linux, Python 3.10 or newer. Nothing else is needed for the commands below. The
other simulators are optional: `pip install "neurolab-cli[all]"` adds them.

## Five minutes

```bash
lab example                        # make a recording to try things with
lab open data/example-cell.csv     # what is in it, and is it clean?
lab fit data/example-cell.csv      # find the model neuron that behaves like it
lab show last --report             # the interactive report, in your browser
lab                                # the dashboard
```

## What it does

### Open a recording and understand it

```bash
lab open cell1.abf
```

CSV, NumPy, MATLAB, and every format [Neo](https://neo.readthedocs.io) reads,
such as ABF, NWB, Spike2, Blackrock and Plexon. You get the plot, a sentence
about how each neuron fires, and a check of the recording itself: clipping,
drift, too few spikes, more than one neuron in a unit. When NeuroLab had to
guess a unit or a threshold, it says what it guessed.

### Fit a neuron to your own data

```bash
lab fit cell1.abf --model adex
```

The last 30% of the recording is kept back and used as an exam, so the score
says how the model does on data it has never seen. The answer ends with the
command that simulates your fitted neuron. With spike times alone, many neurons
can explain the data, and NeuroLab tells you that instead of hiding it.

A good score is not the whole answer: the spikes can be right while a value is
not. So `lab check last` makes three noisy copies of your fitted neuron, whose
true values are known, and fits them again. It then lists which values your
recording pins down, which are rough, and which you should not report. The
numbers it gives are the least to allow for, not error bars, because no real
neuron is exactly the model.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="A report: the recorded voltage and the fitted model on top of each other" width="760">
</p>

### Simulate in one line

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # a whole f-I curve
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # 2,500 connected neurons
lab sim brain rest --silence "left precentral"   # 76 regions
```

| Model | What it is | From |
| :--- | :--- | :--- |
| `lif` | Leaky integrate-and-fire | |
| `izhikevich` | Two equations, most cortical firing patterns | Izhikevich 2003 |
| `adex` | Adaptive exponential, with measurable parameters | Brette & Gerstner 2005 |
| `hh` | Hodgkin-Huxley | Hodgkin & Huxley 1952 |
| `network` | Balanced excitatory and inhibitory network | Brunel 2000 |
| `brain` | 76 regions, each a neural mass | Jansen & Rit 1995 |

`lab models adex` shows every parameter, its unit and what it means.

### Know whether to trust it

```bash
lab check         # the engine against exact solutions and published results
lab check last    # does this run survive a finer time step and other random seeds?
                  # for a fit: which values does the recording really pin down?
```

Single `lif`, `izhikevich` and `adex` neurons are checked every time you simulate
them. A time step that is too coarse quietly gives wrong spikes, and this catches
it.

### Repeat and compare

```bash
lab results
lab repeat 3                  # the same, down to the last digit?
lab repeat 3 -p I=350         # one thing changed
lab compare 1 2               # two runs, or a run and a recording
lab export last model.py      # the same neuron, written for Brian 2
```

Every run keeps its settings, its data and the command that made it, in a plain
folder under `results/`.

It works across simulators. Add two lines to a Brian 2, NEURON, Nengo, snnTorch
or Neo script, and its result joins the same list:

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

## The dashboard

`lab` opens it. Everything in it is also a command.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/live-neuron.png" alt="The live neuron: its voltage, its knobs, and voltage against its slow variable" width="860">
</p>

On the live page a neuron runs while you turn its knobs. Press space to touch it,
`m` for another model, `n` for noise, and `s` to keep what you see as a run.
`?` lists every key. It works from 80 x 24 up, in dark and light terminals.

## A brain to learn from

```bash
lab brain
```

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="The 3D brain in the browser, coloured by simulated activity" width="860">
</p>

One web page that works without the internet. Click a region to read what it
does, stimulate it or switch it off. Put the brain to sleep, or start a seizure
and then cut the link between the halves.

**What is real:** the anatomy (the ICBM 152 average brain with CerebrA regions)
and the equations of each region (Jansen & Rit).
**What is a sketch:** the wiring, which follows well-known pathways and
distances and was not measured in anyone. For research, give your own matrix:
`lab brain --wiring my.csv`. It is not a medical tool.

## Your scripts and frameworks

```bash
lab new brian2 cortex.py      # start from a working example
lab run models/cortex.py      # run it; says what to install if something is missing
lab doctor                    # what is installed, and does it start?
```

| Key | Framework | Folder | The example |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | `notebooks/` | A neuron from scratch, checked against the exact answer |
| `2` | Brian 2 | `models/` | A balanced network of 1,000 neurons |
| `3` | NEURON | `models/` | A cell body with a dendrite |
| `4` | Nengo | `models/` | One group of neurons holds two numbers, the next squares them |
| `5` | snnTorch | `models/` | A spiking classifier that learns |
| `6` | Neo and Elephant | `analysis/` | Spike train statistics over trials |

## With an AI assistant

`lab mcp` lets an assistant that speaks the
[Model Context Protocol](https://modelcontextprotocol.io) use the same engine,
so it measures and simulates instead of guessing. For Claude Code:

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

Every answer names the command that repeats it, so you can check it yourself.

## Privacy

NeuroLab has no account and no telemetry, and sends nothing anywhere. Reports are
single files that open offline.

<details>
<summary><b>All commands</b></summary>

<br>

| Command | What it does |
| :--- | :--- |
| `lab` | The dashboard |
| `lab sim` · `lab models` | Simulate; list models, presets and parameters |
| `lab open` · `lab fit` · `lab example` | Recordings: look, fit a neuron, make one to try |
| `lab check` | Test the engine, a run or a recording |
| `lab results` · `show` · `repeat` · `compare` · `export` | Saved runs |
| `lab brain` | The 3D brain in the browser |
| `lab new` · `run` · `list` · `find` · `editor` | Scripts and notebooks |
| `lab projects` · `lab doctor` | Switch project; see what is installed |
| `lab shell` | The classic prompt |
| `lab mcp` | For AI assistants |

`neurolab` is the long name of `lab`. Commands work on the project you are in;
`-w <folder>` picks another. Most take `--json`, for scripts.

</details>

<details>
<summary><b>Development and releases</b></summary>

<br>

```bash
git clone https://github.com/amirhaghani-brain/neuro-lab.git
cd neuro-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The tests compare the engine with exact solutions and, when they are installed,
with Brian 2 and Neo. They pass without any framework too.

The version lives in `src/neurolab/__init__.py`. Change it, add a
`CHANGELOG.md` entry, and push a tag such as `v0.3.0`. The release workflow
builds the package, creates the GitHub release and publishes to PyPI without
stored passwords.

</details>

## License

MIT, see [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE).
The brain's anatomy has its own terms and authors:
[SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).
