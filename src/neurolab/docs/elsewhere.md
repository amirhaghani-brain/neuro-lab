# Other languages and tools

A model should not be locked in one program. NeuroLab writes a neuron or a network as a program in another language, and it opens model files from other tools. What comes in can be changed, and go out again.

## Take a model out

```sh
lab export last model.rs              # Rust. The ending says which language
lab export last model.py --to neuron  # or --to nest, brian2, python
lab export mine.neuro model.cs        # a program in Neuro, without a run
```

In the Studio, choose **Export** in the Station, on the Models page or in the menu of a result. You see the program for each language before you save it.

| Ending | Written for | Run it with |
| :-- | :-- | :-- |
| `.rs` | Rust | `rustc -O model.rs`, then `./model` |
| `.c` | C, and valid C++ | `cc -O2 model.c -o model -lm`, then `./model` |
| `.cs` | C# | `dotnet run model.cs` (.NET 10 or newer) |
| `.jl` | Julia | `julia model.jl` |
| `.m` | MATLAB or Octave | open it and press Run |
| `.go` | Go | `go run model.go` |
| `.js` | JavaScript | `node model.js` |
| `.py --to python` | Python without any package | `python model.py` |

The program is one file and needs no library. Measured wiring and gap junctions go along, up to 100,000 connections: the whole worm fits. It is written to be read: the equations stand in it with their own names, and every number says what it is.

> The same model gives the same spikes in all eight. A network draws random numbers, so the program carries its own source of them (MRG32k3a, L'Ecuyer 1999). Started with the same seed, it wires the same network in every language.

## It checks itself

The program carries the spikes that NeuroLab found. At the end it compares its own with them and says whether they agree. If they do not, it stops with an error, so a test system notices too. `--no-check` leaves this out.

## For a simulator

| Written for | What it can hold | Worth knowing |
| :-- | :-- | :-- |
| NEURON | Neurons and networks | Its own solver picks the steps. Spikes of single neurons agreed within 0.1 ms, for the adaptive exponential neuron within 0.7 ms. In a network small differences add up, to 6 ms in one of our tests. A finer step in NeuroLab brings them together |
| NEST | Neurons and networks | Spikes sit on a grid of time steps, so each comes up to one step later |
| Brian 2 | Neurons and networks | A script to go on with in Python |
| XPPAUT | One neuron | For phase planes and bifurcations |

NEST builds the neuron from its equations with NESTML, so the first run takes a while. Larger networks than NeuroLab can hold, neurons with branches and computer clusters are the reason to go there.

## Open a model from elsewhere

```sh
lab import channel_cell.nml           # NeuroML 2
lab import fhn.ode                    # XPPAUT
lab import fhn.ode --print            # only look
```

Or drop the file on the Studio. If a file includes others, drop them together. The model opens in the Station as a program in [Neuro](#neuro), with its equations, its numbers and its input. Change it, watch it, and export it to any language above.

This is the Hodgkin-Huxley cell from the examples of NeuroML, as it arrives:

```neuro hhcell.neuro
neuron hhcell
  v' = (I - g_leak*(v - E_leak) - g_na*m^3*h*(v - E_na) - g_k*n^4*(v - E_k)) / C
  m' = a_m*(1 - m) - b_m*m
  h' = a_h*(1 - h) - b_h*h
  n' = a_n*(1 - n) - b_n*n
  a_m = 1 / exprel(-(v + 40) / 10)
  b_m = 4 * exp(-(v + 65) / 18)
  a_h = 0.07 * exp(-(v + 65) / 20)
  b_h = 1 / (1 + exp(-(v + 35) / 10))
  a_n = 0.1 / exprel(-(v + 55) / 10)
  b_n = 0.125 * exp(-(v + 65) / 80)
  C = 1, g_leak = 0.3, E_leak = -54.3, g_na = 120, E_na = 50, g_k = 36, E_k = -77
  fire when v > -20
  start v = -65, m = 0.0529, h = 0.596, n = 0.318

cell hhcell A
push A with 8 from 100 to 200 ms
run 300 ms
```

`exprel(x)` is `(exp(x) - 1) / x`. Rates of ion channels often have this form. It also gives the right value at 0, where the plain fraction would divide by nothing.

## What can come in

| | Comes in | Does not |
| :-- | :-- | :-- |
| **NeuroML 2** | Integrate-and-fire, Izhikevich, AdEx and FitzHugh-Nagumo cells. Cells of one part with ion channels, also with equations of their own. Synapses that open and fade, currents, and networks whose connections can be written one by one | Cells with branches, calcium pools, channels made of states, electrical synapses, a magnesium block |
| **XPPAUT** | Any set of differential equations, with functions, conditions, a reset and a dependence on time | Delays, noise, tables, arrays of equations, equations over space |

Nothing is left out in silence. A file with something that NeuroLab cannot do is refused, with the reason and the line. What changed on the way, such as a name or a unit, is written at the top of the program.

> We ran the examples of both tools in the tools themselves. With the same time step, NeuroLab and XPPAUT gave the same voltages to about a millionth. NeuroML's own simulator takes simpler steps: the finer we set them, the closer it came to NeuroLab's spikes.

## In Python

```python Open, run, take out
import neurolab as nl

result = nl.simulate("adex", 300)
nl.export(result, "adaptive.rs")             # the same neuron in Rust
nl.export(result, "adaptive.ode")            # and for XPPAUT

model = nl.open_model("adaptive.ode")        # and back again
print(model.text)
again = model.run(300)
print(len(result.spike_times), "spikes before,", len(again.spike_times), "after")
```

## Limits

- Octave is slow for networks: minutes where MATLAB or Julia take seconds.
- A neuron with branches (`nl.Cell`), the brain and the canvas cannot be exported this way.
- The time step of the program is that of NeuroLab's run. Before you rely on it, run `lab check last`.
- Read the licence of a model before you build on it. Most files say where they come from, and you should cite that paper.
