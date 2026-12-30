# Neuro: equations that become neurons

Neuro is NeuroLab's own small language. You write down how a neuron works, and it is a neuron. You write who talks to whom, and it is a network. There is nothing else to set up.

```neuro first.neuro
neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 20 ms
  fire when v > -50, then v = rest

cell A, B
A -> B  strength 8 mV
push A with 2 from 50 to 400 ms
```

Type it in the Station of the [Studio](#studio) and it runs while you write. Or save it as a file and use it like any other model:

```sh
lab sim scripts/first.neuro --time 500ms
```

The order of the lines is free. A program says what there is, not what to do first. Everything after `#` is a remark.

## One neuron

A neuron is a name and the indented lines under it.

| You write | It means |
| :-- | :-- |
| `v' = ...` | How fast v changes, per millisecond. The prime is the derivative. v is the voltage, and one equation has to be about it |
| `tau = 20 ms` | A value. It becomes a knob in the Studio |
| `rest = -65 ± 2` | A value that differs from cell to cell: average -65, standard deviation 2 |
| `m = 1 / (1 + exp(-v))` | A shorthand that is worked out at every moment |
| `I` | The current that arrives from everything outside. An equation has to use it |
| `fire when v > -50, then v = -65, u += 2` | When it counts as a spike, and what changes right after |
| `pause 2 ms` | How long it rests after a spike. With `pause 2 ms deaf`, what arrives in this time is lost |
| `again when v < -30` | For equations that draw the spike themselves: ready again below this level |
| `start v = -65, w = 0` | Where it begins |
| `noise 0.5`, `scatter 5` | Restless voltage, and how different the starting voltages are |
| `shape pyramidal` | Which tree it is drawn with. This changes the picture, not the calculation |

Two variables are enough for bursts, and three or more are fine:

```neuro bursting.neuro
neuron quick
  v' = 0.04*v^2 + 5*v + 140 - u + I
  u' = a*(b*v - u)
  a = 0.02, b = 0.2
  fire when v > 30, then v = -50, u += 2
  start v = -65, u = -13

cell A
push A with 12
```

You do not need equations of your own. `neuron mine like adex` starts from a model of the library, with the values you change, and `cell hh A` takes one as it is.

## Several neurons

| You write | It means |
| :-- | :-- |
| `cell A, B` | Two neurons of the kind that was described last |
| `cell leaky E[80] with tau = 15 ms` | Eighty of the kind leaky, with a value of their own |
| `source S[20] at 10 Hz` | Neurons that only fire, by chance, ten times a second each |
| `A -> B strength 5 mV` | A excites B: each spike lifts B by 5 mV |
| `I -| E strength 2 nS` | I holds E back |
| `A <-> B` | Both ways |
| `A -- B strength 0.5` | A gap junction: the two touch, and current flows between them all the time |
| `A -> E[3, 7]`, `push E[1-10] with 2` | Only some neurons of a group, by their numbers |
| `push A with 2 from 50 to 300 ms` | A current. Also `every 100 ms for 5 ms`, and `as a wave at 8 Hz`, `as a ramp`, `as noise` |
| `rain on E at 800 Hz strength 0.5 mV` | Many small kicks at random times, as from thousands of cells that are not in the model |
| `run 500 ms`, `seed 3`, `watch A.u` | How long, which chance, and what to draw |

The unit of a strength says what a synapse does. **mV** is a kick: the voltage jumps. **nS** opens channels: the synapse pulls the voltage toward a level, the way real ones do. **No unit** is a current that fades.

After an arrow you can add, in any order: `delay 3 ms`, `chance 10%`, `each 20`, `fade 5 ms`, `rise 1 ms`, `slow` (NMDA for excitation, GABA-B for inhibition), `one to one`, `near 5`, `toward -80`, `learns` (spike timing changes the strength) and `tires` (the synapse runs short after many spikes).

```neuro rhythm.neuro
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 ± 1, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell E[80], I_cells[20]
rain on E at 2400 Hz strength 0.5 mV
E -> I_cells  strength 2 mV  chance 40%
I_cells -| E  strength 1.5  fade 8 ms
run 600 ms
```

## The wiring of a real animal

`from` takes the neurons of a [connectome](#connectomes), and `wired` takes their connections. The equation is yours.

```neuro
cell N from worm[class=motor]
N -> N wired strength 1.5 fade 5 ms delay 1.8 ms
push N[VB1, VB2] with 40
```

## Values, functions and choices

These work in a neuron, in an equation block and in a network that learns.

```neuro choices.neuro
size = 12                                 # a value every line can use
bend(x) = 1 / (1 + exp(-x))               # a function of your own

neuron two_minds
  v' = (rest - v + gain*I) / tau
  rest = -65 mV, tau = 15 ms
  if v > -55                              # over several lines
    gain = 14
  else
    gain = 8
  fire when v > -50, then v = rest

for k in 1 to 3                           # {k} is 1, then 2, then 3
  cell two_minds layer{k}[size]
for k in 1 to 2
  layer{k} -> layer{k+1}  strength 6 mV  chance 60%

push layer1 with 2
```

Inside a formula, `if v > 0 then 1 else 0` does the same on one line. The usual functions are there: `exp log sqrt sin cos tanh abs min max clip`, and also `sigmoid relu step`.

Time is in milliseconds and voltage in millivolts. Write a unit and it is converted: `0.02 s` is 20 ms.

## Networks that learn

On the [canvas](#canvas), a network that learns is written in the same way. A `?` marks what training has to find.

```
hidden[24] = relu(sum(w * x) + b)
out = sum(u * hidden) + c
w, b, u, c ?
```

`sum(w * x)` runs over everything that comes in. The hidden layer may also be made of spiking neurons:

```
hidden[24]
  v' = (sum(w * x) + b - v) / 20 ms
  fire when v > 1, then v = 0
out = sum(u * count(hidden)) + c
w, b, u, c ?
look 100 ms
```

A spike is all or nothing, so it has no slope that could show the way to better weights. NeuroLab uses the usual way out: it calculates forward with real spikes, and backward as if each spike had been a soft bend (Neftci, Mostafa and Zenke 2019, *IEEE Signal Processing Magazine* 36:51-63).

## When something is wrong

Every mistake is reported with its line, what the program expected, and what you may have meant. The last version that worked keeps running while you type.

A program from somebody else can calculate and nothing more. It cannot open a file or reach the network.

## What it leaves out

A cell in Neuro is one point: it has no length. For a neuron with dendrites and an axon, use `nl.Cell` in Python or the model [`cable`](#models). Steps are fixed at 0.05 to 0.1 ms unless you write `step 0.02 ms`. Check a surprising result with a finer one.
