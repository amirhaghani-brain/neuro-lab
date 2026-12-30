# Connectomes

A connectome is a map of a nervous system: every neuron, and who is joined to whom. NeuroLab opens such maps, lets you change them, and lets them run.

A few brains have been cut into thin slices, photographed with an electron microscope and traced, neuron by neuron. The first was a worm with 302 neurons. The largest whole ones so far are of fruit flies.

## Fetch one

```sh
lab connectome            # what there is, and what you have
lab connectome get worm   # 17 MB
lab connectome get fly    # 860 MB, 170 MB when done
```

| Name | What it is | Size |
| :-- | :-- | :-- |
| `worm` | The worm *C. elegans*, adult hermaphrodite | 302 neurons and 135 muscle cells |
| `fly` | The whole brain of a female fruit fly | 138,639 of its 139,255 neurons, 15.1 million connections |
| `worm-male` | The worm, adult male | 381 neurons and 142 muscle cells |
| `worm-1986` | The classic diagram of 1986, completed in 2011 | 280 neurons, all body muscles as one cell |
| `worm-newborn` | The brain of the worm, just hatched | 161 neurons and 17 muscle cells |

None of them comes with NeuroLab. They are fetched from the people who published them. `lab connectome about fly` says who they are, how to cite them and what their licence allows. **Cite them when you use them.**

In the [Studio](#studio), the page **Wiring** shows each one in 3D, and has ready experiments to begin with.

## Look around

```sh
lab connectome show worm        # how it is joined
lab connectome show worm AVAL   # one neuron and its partners
lab connectome find fly "MN*"   # who is meant by a word
lab connectome path fly sugar-shiu MN9
```

Neurons can be named in five ways, and commas put them together:

| You write | It means |
| :-- | :-- |
| `AVAL` | One neuron by its name or its id |
| `VB*` | All whose name or type begins like this |
| `class=motor` | All of a class. Also `type=`, `side=`, `transmitter=` |
| `class=motor side=left` | Both have to be true |
| `touch-tail` | A group with a known part in a behaviour. `show` lists them |

`show NAME --chance 20` joins the same neurons at random, twenty times, and says what the real wiring has more of. In the worm, two neurons that share a partner are joined to each other far more often than chance would do it.

> A **synapse** is one point of contact. A **connection** is all synapses from one neuron to another. In a **gap junction** the two neurons touch directly, so current flows both ways without a transmitter.

## Let it run

Drive some neurons, and see who answers. In the fly, `sugar-shiu` are 20 neurons at the tip of its proboscis, the fly's tongue. MN9 are two motor neurons that lift the proboscis to feed.

```sh
lab connectome run fly -d sugar-shiu=100 --watch MN9
lab connectome run fly -d sugar-shiu=100 -d bitter-shiu=100 --watch MN9
lab connectome needs fly -d sugar-shiu=100 --watch MN9
```

[[figure fly-taste | Five runs of one second for each taste. The taste neurons fire about 100 times a second, for much bitter 200 times. Nobody told the model what sugar is.]]

Every neuron is the same simple one. It adds up what arrives, forgets it within some 20 ms, and fires at a threshold. So everything that differs between neurons comes from the wiring. The numbers are those of [Shiu and others 2024](https://doi.org/10.1038/s41586-024-07763-9), who tested their predictions in living flies. When the sugar neurons fire 200 times a second, the paper counts 455 neurons that answer, and NeuroLab 446.

> `sugar-shiu` are the neurons that Shiu and others took for sugar neurons in 2024. A [newer map](https://doi.org/10.1016/j.cell.2026.08.016) counts 11 of the 20 as sugar neurons and 5 as neurons for strong salt. The 11 alone still make MN9 fire, the 5 hardly do. The group stays as it was, so that the published result can be repeated.

`--silence NEURONS` lets some neurons send nothing and compares the answer. `needs` does it for one neuron after another and says who matters.

## The worm has no spikes

Most neurons of this worm do not fire, as far as anybody knows. Their voltage rises and falls smoothly, and synapses open a little or a lot. So `run` uses another model for it, by Kunert, Shlizerman and Kutz ([2014](https://doi.org/10.1103/PhysRevE.89.052805)). The strength is then a current in pA.

```sh
lab connectome run worm-1986 -d "PLML, PLMR=10" --watch "AVB*"
lab connectome run worm-1986 -d "PLML, PLMR=2000" --watch "VB*, DB*"
```

PLML and PLMR feel a touch at the tail. A touch there makes a real worm crawl forward. A small current moves the voltages a little, and they come to rest. A strong one makes the motor neurons of the body swing, on and on, though the current is steady.

[[figure worm-swing | Each dot is one run of eight seconds. Below about 1,200 pA everything comes to rest. Above it a rhythm appears.]]

A quiet state that turns into a rhythm when one number grows is a Hopf bifurcation. [Dynamics](#dynamics) shows the same in a single neuron.

> The model has no upper limit for the voltage, and strong currents drive it far beyond what a cell can reach. So look at who answers and how it swings, not at the millivolts.

## Change it

A change is a short sentence. The original stays as it is, and the new diagram remembers what was done to it.

```sh
lab connectome edit worm "remove AVAL, AVAR" --to without-ava
lab connectome edit fly "around MN9, 2 steps, from, at least 5" --to feeding
```

| You write | What happens |
| :-- | :-- |
| `keep class=motor` | Only these neurons stay |
| `remove AVAL, AVAR` | All but these |
| `around MN9, 2 steps, from, at least 5` | The circuit that leads to MN9: two steps back, over connections of 5 synapses or more. Also `to` and `both` |
| `strong 5` | Weaker connections go |
| `AVAL -> AVBL = 20` | Sets a connection to 20 synapses. 0 takes it out |
| `AVAL -> class=motor * 0.5` | Makes connections weaker or stronger |
| `AVAL -- AVBL = 3` | Sets a gap junction |
| `add N1 class=motor` | A new neuron |
| `N1 holds back` | It calms the others. Also `excites` |
| `call taste = sugar-shiu, MN9` | A name for some neurons |
| `scramble 1` | The same neurons and the same number of partners, joined at random |

`-c "remove AVAL"` after `run`, `show`, `path` or `needs` tries a change once, without keeping it.

## Bring your own, or grow one

```sh
lab connectome open edges.csv --to mine
lab connectome grow small --rule ring --neurons 60
lab connectome save mine mine.graphml
```

A table needs one row for each connection, with the columns `pre`, `post` and `synapses`. A column `kind` can say `electrical` for gap junctions, and `transmitter` says who holds back. A square table works too, and so does GraphML, which NetworkX, Gephi and Cytoscape write. What is known about the neurons goes in a second table, `edges-neurons.csv`, with `id` and any of `name`, `type`, `class`, `side`, `x`, `y`, `z`.

`grow` makes a new one from a rule: `space` (neighbours are joined more often), `chance`, `layers` or `ring`. Your diagrams lie in the folder `connectomes/` of your workspace.

## In your own model

In [Neuro](#neuro), `from` takes the neurons and `wired` takes the connections. Now every neuron follows your equation:

```neuro
neuron tired
  v' = (I - v - w) / 20 ms
  w' = -w / 300 ms
  fire when v > 7, then v = 0, w += 2, pause 3 ms

cell tired N from worm
N -> N wired strength 1.5 fade 5 ms delay 1.8 ms
N -- N wired strength 0.02
push N[AVAL, AVBL] with 40
run 1 s
```

The strength counts for one synapse, and a connection of ten synapses is ten times as strong. Neurons that calm others do so by themselves. `cell N from worm[class=motor]` takes a part, and `wired exciting` only the connections that excite. The Station draws the program on the real diagram.

This program can go out as a file in Rust, C or [another language](#elsewhere), with the measured wiring in it. Up to 100,000 connections fit.

```python Who else listens?
import neurolab as nl

worm = nl.connectome("worm")
print(len(worm), "cells, and AVAL tells", len(worm.partners("AVAL")), "of them")

small = worm.edit("around AVAL, 1 step, to, at least 10")
print(", ".join(small.names(small.find("*"))))
nl.show(small.look("AVAL"))
```

## What a connectome cannot say

- **It shows who is joined, not how strongly a synapse acts.** NeuroLab goes by the number of synapses, and in the worm by the number of thin slices in which a contact is seen. Both are good guesses, not measurements.
- **The sign is a guess too.** Whether a neuron excites or holds back follows from its transmitter. For the fly a computer read it from the pictures. In the worm glutamate does both, and here it only excites.
- **It is one animal, or a few put together.** The fly and the newborn worm are one animal each. The adult worms are assembled from several, and gaps were filled from the other sex and from neighbouring neurons. Another worm has other connections. The strong ones are mostly the same.
- **It says nothing about messengers that drift** between cells, such as dopamine or neuropeptides, or about how each neuron behaves by itself.

So a run answers one question: how much of this can the wiring alone explain? What the model finds is an idea for an experiment, not its result.
