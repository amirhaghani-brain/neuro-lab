# Networks

Every network in NeuroLab is a text file that reads like the methods section of a paper. This guide explains the parts. [File formats](#file-formats) lists every key.

## Start from one that works

```sh
lab new network my-net --from gamma   # writes models/my-net.toml
lab sim my-net
```

`--from` takes any of the examples: `starter`, `balance`, `beta`, `decision`, `gamma`, `learning`, `memory`. Change something, run it again, and compare the two runs with `lab compare 1 2`.

## The parts

A network has groups of neurons, synapses between them, and something that drives them.

```toml models/duet.toml
name = "Excitation and inhibition"
time = 1000                       # ms

[groups.E]
neuron = "adex"                   # any model, one of your own too
preset = "adapting"
count = 400
spread = { V_T = 1.5 }            # no two neurons are alike

[groups.I]
neuron = "adex"
count = 100

[background.cortex]               # random spikes from outside
to = "E"
receptor = "ampa"
rate = 1500                       # per second, in total, for each neuron
weight = 4.0                      # nS

[synapses.EI]
from = "E"
to = "I"
receptor = "ampa"
chance = 0.2                      # one pair in five is connected
weight = 2.0
delay = 1.0                       # ms

[synapses.IE]
from = "I"
to = "E"
receptor = "gaba"
chance = 0.4
weight = 4.0
delay = 1.0
```

Anything with a number can be changed from the command line, by its place in the file:

```sh
lab sim my-net -p IE.weight=0.02 -p E.count=320
lab models my-net                     # lists every name that -p takes
```

## Synapses

A **receptor** gives a synapse its usual speed and direction. Each number can be replaced in the file.

| Receptor | Effect | Fades within |
| :-- | :-- | :-- |
| `ampa` | Excites, fast | 2 ms |
| `nmda` | Excites, slow, and only a neuron that is already active | 100 ms |
| `gaba` | Inhibits, fast | 8 ms |
| `gaba-b` | Inhibits, slow | 150 ms |

Fast inhibition pulls a neuron towards -70 mV here, as in the classic network models of Brunel and Wang. In the Neuro language and in grown neurons it is -75 mV, as Destexhe and colleagues use for cortical cells (2001). Both are inside the range found in life. Set `reversal` to choose your own.

Who is connected to whom: `chance` picks pairs at random, `each` gives every neuron the same number of inputs, `pattern = "all"` connects everyone, and `near` makes neighbours on a ring talk more than strangers.

Two more things a synapse can do:

- **Tire.** `fatigue = { use = 0.5, recover = 800 }` weakens a synapse that is used often.
- **Learn.** `learn.rule = "stdp"` strengthens a synapse that speaks just before its neuron fires, and weakens it when it speaks just after. `learn.rule = "balance"` lets inhibition grow until every neuron fires at a target rate.

[[figure balance | The example "balance". The exciting cells start far too busy. Inhibition grows until they fire five times a second.]]

## Real cells in a network

With the open data set `human-cells`, each neuron can be a copy of a living human one:

```toml models/human.toml
name = "Human cells"
time = 1000

[groups.E]
neuron = "adex"
count = 200
measured = { cells = "exciting", lobe = "Temporal" }

[background.world]
to = "E"
receptor = "ampa"
rate = 1000
weight = 1.5
```

## Read the answer

For each network, NeuroLab reports three things:

1. The firing rate of each group.
2. How regularly single neurons fire. In a waking cortex each neuron is irregular.
3. Whether the group moves in waves, and at which rhythm.

Points 2 and 3 are independent. In the gamma example the group keeps a beat although its members do not.

`lab analyze pairs last`, `crowd last` and `rhythm last` go deeper, and `lab stim loop` puts a stimulator on the network.

## How large can it be?

A few thousand neurons with a million synapses run in seconds to a minute on a laptop. For more than about ten thousand neurons, or neurons with branches, [take the network to another simulator](#elsewhere): `lab export last model.py --to nest`, `neuron` or `brian2`.
