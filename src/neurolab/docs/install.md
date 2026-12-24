# Install and first five minutes

NeuroLab needs Linux and Python 3.10 or newer. Nothing else is needed for the simulations and most of the analysis.

## Install

```sh
pip install neurolab-cli
lab doctor                        # what is installed, and what is missing
```

Two extras add more.

```sh
pip install "neurolab-cli[files]" # opens NWB, ABF, EDF and many other formats
pip install "neurolab-cli[all]"   # also Brian 2, NEURON, Nengo and snnTorch
```

You need the first extra for [lesson 5](#lesson-5), the recording of a human neuron. The other lessons work without it.

## Five minutes

Run these one after the other. The first two need nothing but NeuroLab itself.

```sh
lab sim izhikevich chattering     # one neuron
lab sim gamma                     # 200 neurons that find a common rhythm
lab show last --report            # the interactive report, in your browser
lab                               # the dashboard
```

## Where your files go

NeuroLab works in a folder, called the workspace. It is the folder you are in, or one that you choose with `lab projects`.

| Folder | What is in it |
| :-- | :-- |
| `models/` | Your own neurons, networks and brain recipes, and your scripts |
| `data/` | Your recordings |
| `results/` | One folder for each run. You can delete any of them |

Open data sets are shared between workspaces. They are in `~/.local/share/neurolab/data`, and you can set the variable `NEUROLAB_DATA` to keep them somewhere else.

## Open data

NeuroLab does not contain recordings of people. It knows where they are published, fetches them when you ask, checks that the file is the right one, and tells you the licence and how to cite it.

```sh
lab data                          # what there is, and what you have
lab data get eeg-rest             # 2.6 MB: brain waves of one person at rest
lab data about eeg-rest           # source, licence, citation
```

## When something goes wrong

A tool that cannot do what you ask says why in one line, and usually suggests the next step. Two things to try:

- `lab doctor` shows which packages are installed. `lab doctor --deep` starts each one, and finds those that are installed but broken.
- `lab COMMAND --help` shows the options, with examples that work.
