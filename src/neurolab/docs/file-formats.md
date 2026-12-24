# File formats

Every key you can write in a model, network or brain file. The files are in TOML: `name = value`, with sections in square brackets and remarks after `#`.

A key that NeuroLab does not know is an error, with a hint at what you may have meant. So a typing mistake is never ignored in silence.

## Neuron

| Key | Meaning | If you leave it out |
| :-- | :-- | :-- |
| `equations` | One line for each `dx/dt`, and helper lines. There has to be a `dv/dt` | Needed |
| `[parameters]` | `name = { value, range, unit, help }`. There has to be an `I` | Needed |
| `threshold` | When it fires, such as `"v > -50"` | It never counts a spike |
| `reset` | What happens then, one change on each line | Nothing is reset |
| `rearm` | A condition before the next spike counts, such as `"v < -30"` | It has to fall below the threshold |
| `refractory` | Silence after a spike, in ms or as a formula | None |
| `[start]` | Values at the beginning. They can be formulas of the parameters | Its resting state |
| `[presets.NAME]` | A named setting: `label`, `about`, and parameter values | None |
| `name`, `summary`, `reference` | Shown in lists and reports | The file name |
| `current_unit` | Unit of `I`, such as `"pA"` | `a.u.` |
| `dt` | Time step in ms, up to 1 | 0.05 |
| `method` | `"rk4"`, `"rk2"` or `"euler"` | `"rk4"` |
| `range` | Voltage range of the plots | `[-90, 50]` |
| `slow` | The variable that phase planes use | The last one |

## Network

At the top: `name`, `about`, `reference`, `time` in ms, and `dt`.

### Groups: `[groups.NAME]`

| Key | Meaning |
| :-- | :-- |
| `neuron`, `preset` | Which model, and which of its settings |
| `count` | How many |
| `params` | `{ C = 100, I = 50 }`, the same for all. `I` starts at 0 in a network, whatever the preset says |
| `spread` | `{ V_T = 1.5 }`, a random difference between neurons, as a standard deviation |
| `each` | `{ C = [90, 110, ...] }`, one value for each neuron |
| `measured` | `{ cells = "exciting", lobe = "Temporal" }`, copies of real human cells. For `adex` |
| `noise` | Random change of the voltage, for each neuron |
| `scatter` | How far apart the voltages start, in mV. Usually 5 |

### Inputs: `[inputs.NAME]`

Spikes from outside that take part in synapses as if they were a group.

| Key | Meaning |
| :-- | :-- |
| `count`, `rate` | How many senders, and how many spikes per second each sends |
| `wave` | `{ frequency = 8, depth = 1 }` makes the rate swing |
| `profile`, `every` | A list of factors for the rate, one for every so many ms |
| `times` or `file` | Exact spike times in ms, or a recording to play back |
| `start`, `stop` | When it is on, in ms |

### Background: `[background.NAME]`

Random spikes from everything that is not in the model. Each neuron gets its own. It takes `to`, `rate` in total for each neuron, `weight`, a receptor, `start`, `stop`, `profile` and `every`.

### Synapses: `[synapses.NAME]`

| Key | Meaning |
| :-- | :-- |
| `from`, `to` | A group, a list of groups, or `"all"` |
| `receptor` | `ampa`, `nmda`, `gaba` or `gaba-b`. Sets the next five, which you can still change |
| `kind` | `conductance`, `current` or `kick` |
| `decay`, `rise` | How fast it fades and builds up, in ms |
| `reversal` | The voltage that it pulls towards, in mV |
| `magnesium` | Block that opens with the voltage, as in NMDA receptors. 0 for none |
| `chance` or `each` | The share of pairs that are connected, or how many inputs each neuron gets |
| `pattern` | `random`, `all` or `one-to-one` |
| `near` | Width of the neighbourhood on a ring, as a share of the ring |
| `weight`, `spread` | Strength, and how much it differs. In nS for conductances with `adex` and `lif` |
| `delay`, `delay_spread` | Travel time in ms |
| `saturates` | Share of the receptors that one spike opens |
| `fatigue` | `{ use = 0.5, recover = 800, facilitate = 0 }` |
| `learn` | A rule, see below |

`learn` takes `rule = "stdp"` with `up`, `down`, `tau_up`, `tau_down`, `max` and `soft`, or `rule = "balance"` with `target`, `speed`, `tau` and `max`.

### Stimuli and records

`[stimuli.NAME]` injects a current: `to`, `current`, `start`, `stop`, `shape` (`step`, `ramp`, `pulses`, `sine` or `noise`), `frequency`, `width`, and `part = [0, 0.25]` for the first quarter of the group only.

`[record]` says what to keep: `voltage = 2` neurons of each group, `field = true` for the summed signal, and `weights = true` for synapses that learn.

## Brain recipe

| Section | Key | Meaning |
| :-- | :-- | :-- |
| `[wiring]` | `from` | `"hcp"`, `"sketch"` or a file with 76 by 76 numbers |
| | `scale` | `"root"`, `"log"` or `"count"`: how fibres become a strength |
| | `bridge` | From 0 to 1. Links between mirror images, as a share of the strongest link |
| `[state]` | `preset` | `rest`, `alert`, `sleep` or `seizure` |
| | any parameter | Everything that `lab models brain` lists |
| `[compare]` | `function` | `"hcp"`, or a file with 76 by 76 correlations |
| | `rhythm` | `"eeg-rest"`, or an EEG file with closed eyes |
| | `minutes` | Simulated time, from 1 to 10 |

## Recordings as text

A table with a header is enough. Units in the header are understood.

```text spikes.csv
time_ms,neuron
12.4,0
15.1,1
```

```text voltage.csv
time_ms,voltage_mV,current_pA
0.0,-65.1,0
0.1,-65.0,0
```

A table of events for `analyze trigger` and `decode` has a time in ms and a name in each row.
