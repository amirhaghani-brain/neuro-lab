# Single neurons

How to choose a model neuron, drive it, and read what it does.

## Which model to take

| You want | Take | Why |
| :-- | :-- | :-- |
| The simplest thing that fires | `lif` | One equation. There are exact formulas for it |
| Many firing patterns with few numbers | `izhikevich` | Two equations, four knobs, but the knobs have no units you can measure |
| A neuron you can compare with a recording | `adex` | Its parameters are capacitance, conductances and voltages |
| Ion channels | `hh`, `cortical`, `thalamic`, `wang-buzsaki` | You can block a channel and see what happens |
| To understand why neurons fire | `morris-lecar`, `fitzhugh-nagumo` | Two variables, so everything fits in one picture |

`lab models adex` lists the parameters with units and usual ranges. `lab models adex --equations` prints the same model as a file you can change.

## Drive it

```sh
lab sim adex adapting -p I=600 -t 1s          # a constant current for one second
lab sim hh --stimulus ramp -p I=30            # a current that grows
lab sim adex --stimulus sine --frequency 8    # a current that swings
lab sim lif --stimulus noise --noise 0.5      # a current that jumps about
lab sim thalamic rebound --stop 300           # let go after 300 ms
```

The size of the current is always `I`. `--start` and `--stop` say when it flows, in milliseconds.

The last line is worth a try. The thalamic cell is held down and silent. When you let go, it answers with a burst. Its calcium channels only become ready while the cell is held low.

You can also play back a current that was recorded. The column of the file has to be a current.

```sh
lab example                                   # writes data/example-cell.csv
lab sim adex --inject data/example-cell.csv
```

## One neuron, many inputs

```sh
lab sim adex --sweep I=0:1000:21              # 21 values from 0 to 1000
lab sim adex --sweep b=0,50,100,200 -p I=700  # or a list, for any parameter
```

Each value gets its own neuron, and all run side by side. A sweep of current is what `lab analyze cell last` needs, so you can measure a model the way a laboratory measures a cell:

```sh
lab sim hh --sweep I=-10:40:11
lab analyze cell last
```

## Read the answer

NeuroLab gives every neuron a pattern: silent, single spike, tonic, adapting, accelerating, bursting, initial burst, irregular or transient. The names follow published definitions and look only at the spike times. A pattern near the border between two names can go either way, so trust the picture more than the word.

**Irregularity** is the spread of the gaps between spikes, divided by their average. It is 0 for a clock and 1 for spikes at random moments. Neurons in a waking cortex are close to 1.

## What these models leave out

They are points. A real neuron is a tree, and a synapse far out on a branch acts differently from one near the cell body. If that matters for you, use [`nl.Cell`](#python): it has branches, an axon and synapses at any place. For models that others published for NEURON or Brian 2, `lab new neuron` and `lab new brian2` write a first script for you, and `neurolab.save()` puts its result next to your other runs.
