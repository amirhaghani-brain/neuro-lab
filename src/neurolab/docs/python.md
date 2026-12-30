# In Python

Everything NeuroLab calculates can be used from a script. Two letters are enough: `import neurolab as nl`. The programs on this page run in [the Station](#studio), with `lab run file.py`, or in a notebook.

## One model, one line

`nl.simulate` takes the same names as `lab sim`: a [model](#models), a network, `"brain"`, or your own file. It gives back a **recording**: the voltages, the spikes, and what is known about them.

```python A sweep in five lines
import numpy as np
import neurolab as nl

for I in (4, 6, 10, 20):
    run = nl.simulate("izhikevich", 500, params={"I": I})
    print(f"I = {I}: {len(run.spike_times)} spikes")

nl.show(run)                                # the last one, in 3D and as a chart
```

| Part of a recording | What it holds |
| :-- | :-- |
| `run.spike_times`, `run.spike_ids` | When there was a spike, in ms, and which neuron fired |
| `run.traces[0].data`, `.times`, `.unit`, `.labels` | Curves, one in each row, with their times, unit and names |
| `run.units`, `run.duration` | How many neurons, and how many ms |
| `run.meta` | The model, every value that was used, and the seed |

`nl.plot(x, y)` draws a chart of your own, `nl.show(run)` shows a result, and `nl.save(run)` keeps it in `results/`, where every tool finds it.

## A neuron with its branches

The model neurons are points. `nl.Cell` is a whole cell: some hundred pieces of membrane, each with its own voltage, joined as they are in a tree. Its name chooses a shape: `pyramidal`, `small pyramidal`, `basket`, `purkinje`, `motor`, `stellate` or `granule`. These are grown by a rule, so they are likely shapes and not real cells. The path of an SWC file gives you a cell that somebody traced, for example from [NeuroMorpho.Org](https://neuromorpho.org).

```python The same input, near and far
import neurolab as nl

for place in ("apical 60", "apical 400"):   # micrometres from the cell body
    cell = nl.Cell("pyramidal")
    cell.synapse(at=place, times=[10], weight=2)      # nS
    cell.watch(place)
    run = cell.run(60)
    there, here = run.traces[0].data            # the cell body comes first
    print(f"{place}: {here.max() - here[0]:.1f} mV at the synapse, {there.max() - there[0]:.2f} mV at the cell body")

nl.show(run)
```

| You write | What happens |
| :-- | :-- |
| `cell.inject(0.8, at="soma", start=10, stop=60)` | A current through a pipette, in nA. It can also be a function of the time |
| `cell.synapse(at="tuft", times=[10, 15], weight=3, kind="inhibit")` | A synapse that opens at these times, in nS |
| `cell.stimulate(-20, at=(60, 0, 0), width=0.2)` | An electrode beside the cell, in µA |
| `cell.listen((50, 0, 0))` | An electrode that hears the cell from outside |
| `cell.block("sodium", part="dendrites")` | Takes channels away, as a drug does |
| `cell.watch("axon end")` | One more place whose voltage you get |

The equations of the channels are those of Hodgkin and Huxley with values for mammals. How many channels sit where was chosen by hand, so that each kind of cell behaves as its kind does. For work that depends on them, set your own with `cell.set("sodium", 0.05, part="soma")`.

## Equations as text

A program in [Neuro](#neuro) can stand inside a script. Numbers of it can be changed from outside, with two underlines where Neuro has a dot.

```python One program, three strengths
import neurolab as nl

text = """
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = rest

cell A
push A with 20
"""
for tau in (5, 10, 20):
    print(tau, "ms:", len(nl.neuro(text, 300, A__tau=tau).spike_times), "spikes")
```

## A brain that follows your rules

`nl.Brain` runs step by step. Between the steps your rules may read any region and change it.

```python Calm a region when it gets loud
import neurolab as nl

def waves(calm):
    brain = nl.Brain("rest")
    area = brain["left lateral occipital"]  # it sees

    @brain.every(20)                        # ms
    def rule(t):
        if calm:
            area.input = -60 if area.rhythm(8, 13) > 1 else 0

    run = brain.run(4000)
    print("with the rule" if calm else "left alone", f"{area.rhythm(8, 13, 2000):.2f} mV of alpha waves")
    return run

waves(False)
nl.show(waves(True))
```

## Networks that learn

`nl.Flow` builds [a canvas](#canvas) in a script, with the same blocks and the same exam on examples that were not learned.

## Results of other programs

`nl.save(...)` also understands monitors and arrays of Brian 2, NEURON, Nengo, snnTorch and Neo. Then your result stands beside your NeuroLab runs, and `lab check last` or `lab compare` work with it.

```python Keep something you calculated yourself
import numpy as np
import neurolab as nl

time = np.arange(0, 200, 0.1)               # ms
voltage = -65 + 8 * np.sin(2 * np.pi * time / 50)
print(nl.save(time, voltage, title="A slow wave").folder.name)
```
