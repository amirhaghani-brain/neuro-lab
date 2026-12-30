<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <b>English</b> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fr.md">Français</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.de.md">Deutsch</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fa.md">فارسی</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.ar.md">العربية</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <b>Learn how neurons compute by building them. Then measure, model and connect your own.</b><br>
  One window on your own computer, with 30 instruments behind it. Free, open, and offline.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="The Station: seventeen lines of text on the left, the hundred neurons they describe firing in rhythm on the right, and the equation of one of them below" width="900">
</p>

## Get it

**One file, nothing to install.** Download `NeuroLab-0.5.0-x86_64.AppImage` from the
[releases](https://github.com/amirhaghani-brain/neuro-lab/releases), allow it to
run, and double-click it. It works on any 64-bit Linux since 2019 and brings its
own Python.

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

**Or with Python** 3.10 or newer:

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # the window
lab                         # the same tools in the terminal
```

PyPI still has the older 0.1.7, without the window, so `pip install neurolab-cli`
alone does not give you this version. Once 0.5.0 is installed,
`pip install neo h5py scipy` adds readers for NWB, ABF, MATLAB and other files, and
`pip install brian2 neuron nengo snntorch` adds other simulators.

## The Studio

### Learn by building

Eleven projects, from one leaking neuron to a brain that follows your rule. You
guess first, write the missing line, and see at once what it does. The maths and
the vocabulary are explained at the moment you need them, not before.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="The list of learning projects, each with the maths it teaches" width="800">
</p>

### Write a neuron

**Neuro** is a small language for neurons. An equation in the text is an equation
in the cell: one more line gives it one more current, one more word gives it a
neighbour.

```
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell leaky A
push A with 20
```

The Station shows it alive while you type: the cell in 3D, its voltage, its
spikes, and every term of its equation with the value it has right now. Python
scripts run there too, with the whole engine as `import neurolab as nl`.

### Connect networks

On the canvas you draw what goes where. A block can be data, an equation, a
neuron, a network that learns, a script, or a block you made yourself.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="Ten small networks, each of which knows one digit, read a 3 that was drawn by hand" width="900">
</p>

Here ten networks each learned to find one number. Together they name 96.4% of
1,797 handwritten numbers that none of them had seen before.

### Look into a brain

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="The living brain: 76 regions with their activity, the knobs of the model and the waves of five lobes" width="900">
</p>

76 regions, their rhythms and their wiring. Send it to sleep, start a seizure and
cut the bridge between the halves, or give it a rule of your own in a script.
`lab brain build` makes one from the measured wiring of healthy adults and scores
it against their fMRI.

**What is real:** the numbers, the activity, the wiring, and the anatomy (an
average of scanned people). **What is drawn for the eye:** the branches of the
neurons, which are grown by rule, and the light that travels along them. The
picture says so itself, under "What is real here?".

### Open the wiring of a whole brain

```bash
lab connectome get worm               # every neuron of a worm, with its branches
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

A connectome is a map of every neuron and who it is joined to. NeuroLab opens the
published ones of a worm and of a fly (138,639 neurons, 15.1 million connections),
draws them in 3D and lets them run. Give the fly sugar, and the neuron that lifts
its proboscis to feed fires as strongly as in the
[published model](https://doi.org/10.1038/s41586-024-07763-9). Add something bitter,
and it falls silent. Take neurons out, change a connection, open a table of your
own, or grow a new one from a rule.

## The instruments

Every tool stands in the Studio under the question it answers, and in the terminal
as a command. What you do in one place you find again in the other.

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

`lab models adex` shows every parameter, its unit and what it means. More neurons
(Morris-Lecar, FitzHugh-Nagumo, Wang-Buzsaki, thalamic, cortical) and networks
(gamma and beta rhythms, a decision, working memory, learning) are included as
text files that you can copy and change.

### Understand why it fires

```bash
lab phase morris-lecar --explore      # a phase plane to play with
lab bifurcation hh --along I=0:180    # where rest loses its hold, and how
lab map adex --x I=0:1000 --y b=0:200 # thousands of neurons on one picture
lab sensitivity adex                  # which parameters you have to know well
```

### Look deeper into a recording

```bash
lab data get human-neuron             # a living human neuron, from the Allen Institute
lab analyze cell human-neuron         # resistance, time constant, rheobase, gain
lab analyze pairs practice/links      # which neuron drives which
lab analyze rhythm eeg-rest           # rhythms, told apart from the background
```

### Build with it: neuroengineering

```bash
lab sort practice/tetrode             # which spike came from which neuron
lab decode eeg-imagine                # hands or feet? read from the scalp
lab stim nerve --shape biphasic       # which pulse excites, and is its charge safe
lab stim loop beta                    # pulses at the right moment of a rhythm
```

Every score comes from data that the method has not seen, next to what luck gives.

### Know whether to trust it

```bash
lab accuracy      # 74 known answers, calculated again on your computer
lab check last    # does this run survive a finer time step and other random seeds?
                  # for a fit: which values does the recording really pin down?
```

`lab accuracy` compares NeuroLab with problems that were solved on paper, with
numbers printed in papers, and with NEURON and NEST. It shows how far off each one
is: the spike that Hodgkin and Huxley sent down a squid axon in 1952 runs at 18.7
metres per second here, and at 18.8 in their paper.

Single `lif`, `izhikevich` and `adex` neurons are checked every time you simulate
them. A time step that is too coarse quietly gives wrong spikes, and this catches
it.

### Repeat and compare

```bash
lab results
lab repeat 3                  # the same, down to the last digit?
lab repeat 3 -p I=350         # one thing changed
lab compare 1 2               # two runs, or a run and a recording
lab export last model.rs      # the same neuron in Rust, or for NEURON, NEST, Brian 2
lab import cell.nml           # a model from NeuroML or XPPAUT, as a program to change
```

Every run keeps its settings, its data and the command that made it, in a plain
folder under `results/`.

It works across simulators. Add two lines to a Brian 2, NEURON, Nengo, snnTorch
or Neo script, and its result joins the same list:

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

### Extend it, and share what you made

```bash
lab new tool irregular        # a tool of your own: one Python function, which works as it stands
lab tool irregular last       # it has a form, charts and a report like all the others
lab new reader our-amplifier  # open a kind of file that NeuroLab does not know
lab pack make my-lab          # models, tools, blocks, canvases and connectomes in one file
lab pack look my-lab.neuropack
```

Python that came from somebody else never runs until you say that you trust it.

## In the terminal

`lab` opens a dashboard with the same tools, a live neuron to turn knobs on, and
your runs. `o` opens the Studio from there, and `?` lists every key.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="The dashboard in the terminal: a turning brain on the left, what you can do and your last runs on the right" width="800">
</p>

```bash
lab example                        # make a recording to try things with
lab open data/example-cell.csv     # what is in it, and is it clean?
lab fit data/example-cell.csv      # find the model neuron that behaves like it
lab show last --report             # the interactive report, in your browser
lab docs                           # the guide: lessons, methods and every command
```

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

NeuroLab has no account and no telemetry, and sends nothing anywhere. It uses the
network only when you ask for open data with `lab data get` or `lab brain build`.
Reports are single files that open offline.

<details>
<summary><b>All commands</b></summary>

<br>

| Command | What it does |
| :--- | :--- |
| `lab studio` · `lab` | The window; the dashboard in the terminal |
| `lab flow` | Run a canvas without the window |
| `lab desktop` | Add NeuroLab to your application menu |
| `lab sim` · `lab models` | Simulate; list models, presets and parameters |
| `lab open` · `lab fit` · `lab example` | Recordings: look, fit a neuron, make one to try |
| `lab analyze` | Look deeper: `cell`, `trains`, `pairs`, `rhythm`, `trigger`, `crowd` |
| `lab check` · `lab accuracy` | Test a run, a recording, or NeuroLab itself |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | Understand a model |
| `lab sort` · `lab decode` · `lab stim` | Neuroengineering |
| `lab data` | Open measurements, and practice recordings |
| `lab results` · `show` · `repeat` · `compare` · `export` | Saved runs |
| `lab brain` | The 3D brain, and the workshop: `build`, `tune`, `learn`, `zoom`, `lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | Scripts and notebooks |
| `lab tool` · `lab pack` | Tools of your own, and one file to share them |
| `lab projects` · `lab doctor` | Switch project; see what is installed |
| `lab docs` | Lessons, guides and the reference |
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

`python tools/appimage/build.py` makes the AppImage. Every download it uses is
named and checked by its sum.

The version lives in `src/neurolab/__init__.py`. Change it, add a
`CHANGELOG.md` entry, and push a tag such as `v0.5.0`. The release workflow
builds the package, creates the GitHub release and publishes to PyPI without
stored passwords.

</details>

## License

MIT, see [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE).
The brain's anatomy has its own terms and authors:
[SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).
