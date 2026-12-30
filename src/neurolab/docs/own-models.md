# A model of your own

You have an idea: a neuron that tires in two ways, a channel that works differently in a disease, a network with a new rule. Write it in a text file, and every tool in NeuroLab works with it.

## A neuron from equations

Start from a working file and change it:

```sh
lab new cell my-cell                  # a commented example
lab new cell my-cell2 --from adex     # or a copy of a known model
```

Here is a complete one, written for this page. It has a fast fatigue and a slow one.

```toml models/two-tired.toml
name = "Two kinds of tired"
summary = "A fast fatigue spaces the spikes. A slow one ends the burst."
current_unit = "pA"

equations = """
dv/dt = (g_L*(E_L - v) - w - z + I) / C
dw/dt = -w / tau_w
dz/dt = -z / tau_z
"""
threshold = "v > -50"
reset = """
v = -58
w += b_fast
z += b_slow
"""
refractory = 2

[parameters]
I      = { value = 400, range = [0, 1000], unit = "pA", help = "injected current" }
C      = { value = 100, range = [50, 300], unit = "pF", help = "capacitance" }
g_L    = { value = 10, range = [2, 30], unit = "nS", help = "leak" }
E_L    = { value = -65, range = [-80, -55], unit = "mV", help = "resting voltage" }
tau_w  = { value = 30, range = [5, 100], unit = "ms", help = "how long the fast fatigue lasts" }
tau_z  = { value = 1000, range = [200, 3000], unit = "ms", help = "how long the slow fatigue lasts" }
b_fast = { value = 60, range = [0, 200], unit = "pA", help = "fast fatigue for each spike" }
b_slow = { value = 15, range = [0, 50], unit = "pA", help = "slow fatigue for each spike" }

[presets.fresh]
about = "Without the slow fatigue."
b_slow = 0
```

Save it as `models/two-tired.toml`. Then:

```sh
lab sim two-tired -t 3s               # the new model
lab sim two-tired fresh -t 3s         # and without its second fatigue
lab compare 1 2
lab map two-tired --x b_fast=0:200 --y b_slow=0:50
lab sensitivity two-tired
```

You have just compared two theories about why a neuron slows down. That is what modelling is.

## The rules of the language

- Time is in milliseconds and `v` is in millivolts, so `dv/dt` is in mV per ms.
- `I` is the injected current. It has to be there, and an equation has to use it.
- You can add helper lines, such as `gate = 1/(1 + exp(-(v + 45)/5))`, and use the name below.
- `**` is power. The functions are `exp log log10 sqrt abs sin cos tan sinh cosh tanh min max clip where exprel`.
- `where(test, yes, no)` chooses. `clip(x, low, high)` limits. `exprel(x)` is `(exp(x) - 1)/x`, which stays correct near zero, where channel equations often fail.
- `reset` lines run from top to bottom, and each sees what the lines before it changed.
- A model with real spikes, such as Hodgkin-Huxley, needs no `reset`. Give it `threshold = "v > 0"` and `rearm = "v < -30"`, so that each spike counts once.

A mistake is reported with the name you probably meant. The file cannot run any other code: only formulas are allowed, so a model that somebody sends you is safe to open.

## A network of your own

Read [Networks](#networks) for the parts. Your neuron works there too, by its name: `neuron = "two-tired"`.

## Test it before you believe it

```sh
lab sim two-tired                     # a fresh run of the model
lab check last                        # a finer time step, other random numbers
lab sim two-tired --dt 0.01           # or do it by hand
```

Then three questions that no program can answer for you:

1. **Does it do what it does for the reason you think?** Take the new part out and look. In the example, that is the preset `fresh`.
2. **Is there a simpler model that does the same?** If yes, use that one.
3. **What would prove you wrong?** Find the prediction that differs from the usual model, then look for a recording that can decide. [Open data](#data) may already have it.

## Take it with you

```sh
lab export last model.rs              # the same model in Rust, or eleven others
lab export last figure.svg            # the figures, ready for a paper
```
