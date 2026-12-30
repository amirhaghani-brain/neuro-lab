# Keep, compare and share

Every run is saved in `results/`, in a folder with plain files. Nothing is hidden in a database.

## Find a run

```sh
lab results                           # newest first
lab results decoded                   # only those with this word in the name
lab show last                         # look at it again
lab show 3 --report                   # the interactive report of number 3
```

Wherever a command takes a run, you can write its number, `last`, or a part of its name. For a command that needs spikes or signals, such as `lab analyze` or `lab check`, `last` is the newest result that holds them, so you can run several analyses of one recording after another.

## Compare

```sh
lab compare 1 2                       # two runs
lab compare last data/example-cell.csv  # a simulation and a recording
```

## Repeat

```sh
lab repeat last                       # is it still the same, to the last digit?
lab repeat last --seed 5              # the same with other random numbers
```

## Take it elsewhere

```sh
lab export last figure.svg            # every chart, as vectors, for a paper
lab export last numbers.csv           # every number behind them
lab export last model.rs              # the model as a program, here in Rust
```

SVG files open in Inkscape and Illustrator, and stay sharp at any size. The table has one row for each number, so it opens in any program. For the model there are [eight languages and four simulators](#elsewhere).

## What is in a run

| File | What it holds |
| :-- | :-- |
| `run.json` | The command, all settings, the seed, the versions, the answer in words and numbers |
| `recording.npz` | The data, readable with NumPy |
| `report.html` | The interactive report. It is one file that works offline, so you can send it to someone |

Before you send a report made from a recording of a person, check that you are allowed to. The report contains the data that it shows.

## From your own scripts

Two lines put the result of a Brian 2, NEURON, Nengo, snnTorch or Neo script into the same list:

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

All commands that print an answer also take `--json`, so a script can read it.

```sh
lab sim adex bursting --json
lab decode practice/arm --json --no-save
```

## Cite what you used

`lab data about NAME` gives the citation for an open data set, and every report names the paper behind its method. Name NeuroLab too, with its version from `lab --version`, so that others can repeat what you did.
