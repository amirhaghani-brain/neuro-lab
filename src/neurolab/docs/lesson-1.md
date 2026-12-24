# Lesson 1: make a neuron fire

By the end you can simulate a neuron, change one thing about it, and say what kind of neuron it is. You need ten minutes and no knowledge of neuroscience.

## A neuron in two sentences

A neuron keeps a small voltage across its skin, about 65 thousandths of a volt below its surroundings. When current flows in, the voltage rises, and at some point it jumps up and falls back within a millisecond or two: a **spike**, the signal that travels to other neurons.

## Run it

```sh
lab sim izhikevich regular
```

[[figure regular | The voltage of one neuron over half a second, with a constant current flowing in. Each vertical line is a spike. Move the pointer over the curve to read values.]]

Read the sentence above the plot in your terminal: *The neuron starts fast, then slows down: 12 spikes, 24.0 per second.* Look at the gaps between the spikes. The first ones are short, the later ones long. This is called **adaptation**, and most excitatory cells of the cortex do it.

Now another setting of the same model.

```sh
lab sim izhikevich chattering
```

[[figure chattering | The same two equations with other numbers. The spikes come in groups of about five, with silence in between.]]

Same equations, same input, other habits. The brain has many kinds of neuron, and firing patterns are one way to tell them apart.

## What is inside

This model has two variables. **v** is the voltage. **u** stands for everything that holds the neuron back after it has fired. Four numbers decide its character:

| Knob | What it does |
| :-- | :-- |
| `a` | How fast the brake `u` reacts |
| `b` | How strongly the brake follows the voltage |
| `c` | Where the voltage lands after a spike |
| `d` | How much each spike adds to the brake |

You can change any of them with `-p`. Take the brake away, bit by bit:

```sh
lab sim izhikevich regular -p d=2
lab sim izhikevich regular -p d=0
```

With `d=8`, the usual value, the neuron fires 24 times a second. With `d=2` it fires 58 times, and with `d=0` it fires 228 times. The brake was doing a lot of work.

## Try it yourself

1. `I` is the current that flows in. It is 10 here. What happens at 5, and at 20?
2. `lab models` shows nine kinds of neuron. Run three of them. Which one never slows down?
3. Open the dashboard with `lab`, press `l`, and turn the knobs while the neuron runs.

[[answer What you should find]]

At `I=5` it fires 12 times a second, at an even rhythm. At `I=20` it fires 48 times and opens with a burst: a strong push gets spikes out before the brake has built up. More current means more spikes, and [lesson 2](#lesson-2) measures how many more.

`lab sim lif` never slows down. That model has no brake at all, only a leak, a threshold and a reset. `lab sim hh` does not slow down either. It is the model of a squid's nerve, which is built to send signals, not to weigh them.

[[end]]

## Can you believe it?

Under the plot, NeuroLab says that it repeated the run with a finer time step and got the same spikes. A computer moves time forward in small steps, and steps that are too large give wrong spikes that look perfectly normal. NeuroLab checks this for you. The guide [Can I trust it?](#trust) says how.
