# How right is NeuroLab?

A tool for science has to show how far off it is. You do not have to believe this page: one command does the whole comparison again, on your own computer.

```sh
lab accuracy             # every check, in about a minute
lab accuracy --report    # the same, as a page with every number
lab accuracy --list      # what is compared, and with whom
```

[[figure accuracy | One bar for each check, made with `lab accuracy`. A number that is off by one percent has 2 digits that agree, one that is off by a thousandth has 3.]]

There are three ways to know a right answer, and each of them finds other mistakes.

## Solved on paper

Some equations are simple enough to be solved with a pencil. Then the right answer is certain, and whatever is left over is the error of the calculation.

> **Error**: the distance between a calculated number and the right one. Here it is given as a share of the right one, in percent.

Take the leaky neuron, the simplest there is. Its voltage creeps towards a goal, and the closer it gets, the slower it moves:

[[formula tau*dv/dt = goal - v | The further from the goal, the faster. `tau` is the time constant of the membrane.]]

Nobody has to simulate that. The voltage falls short of the goal by a distance that shrinks like `exp(-t/tau)`, and the time from one voltage to another follows:

[[formula T = tau*ln((goal - reset)/(goal - threshold)) | The time between two spikes. A goal at or below the threshold is never enough: then the neuron stays silent.]]

Now let the engine do it without telling it the formula:

```python The simplest check, by hand
import math
import numpy as np
import neurolab as nl

# The values of the model "lif", in ms and mV.
tau, rest, reset, threshold = 10, -70, -65, -50
for current in (210, 250, 600):     # pA
    goal = rest + 0.1 * current     # 0.1 GOhm times pA is mV
    right = tau * math.log((goal - reset) / (goal - threshold))
    run = nl.simulate("lif", 3000, params={"I": current})
    got = np.diff(run.spike_times).mean()
    print(f"{current} pA: {got:.6f}, on paper {right:.6f} ms")
```

The other checks of this group are harder. One of them sends a current into one end of a leaky cable and compares the voltage in space and time with the solution that Rall found in 1969. Others follow one spike through one synapse, or rain 800 random kicks a second on a neuron.

[[figure accuracy-exact | Every number of this group.]]

## Printed in papers

Here somebody else asked the question first. The most beautiful case is seventy years old. In 1952 Hodgkin and Huxley published what they had measured on the channels of one patch of a squid's nerve, wrote four equations for it, and asked: if this patch is right, how fast must a spike run along the whole nerve? They worked it out on a mechanical desk calculator and got **18.8 metres per second**. The living nerve did 21.2.

NeuroLab builds the same axon out of 480 pieces, 0.48 mm thick and at 18.5 degrees, and lets a spike run.

[[figure axon-pieces | A computer cannot follow a smooth nerve. It cuts the nerve into pieces and time into steps, and the finer both are, the closer it comes.]]

This is the picture to remember for every simulation: **the answer must stop moving when you calculate more finely.** If it still moves, you are looking at the calculation and not at the neuron. `lab check last` tries it for any run of yours.

[[figure accuracy-papers | Every number of this group. The worm and the fly need their wiring: `lab connectome get worm-1986 fly`.]]

Not all of these can agree to many digits. A paper prints two to four of them, and a network that lives on chance never does the same thing twice. In its slow, wandering state the same 12,500 neurons in NEST fire between 5.6 and 5.8 times a second, depending only on the random numbers. The equations of the paper give 6.5 there, because they leave the wandering out. So this state is compared with the other simulator, and the steady one with both.

## Other simulators

NEURON is what most people use for neurons with branches, NEST for large networks. They were written by other people in other languages. If two programs that share no line of code agree, a mistake would have to be in both.

They used their own neurons, and for single ones steps of a thousandth of a millisecond or steps that adapt to a very small error. Only the 12,500 neurons in NEST took steps of 0.1 ms. Their answers are stored in NeuroLab, so you do not have to install them. The script that made them is `tools/references.py` in the source.

[[figure accuracy-simulators | Every number of this group. The last spike of a run is the hardest one, because every small error before it has added up.]]

> A spike train is compared at the step that NeuroLab uses by default for this model, or at 0.01 ms. With a finer step, `--dt 0.005`, the spikes move closer still.

## What this does not show

- **Whether the model is right.** An equation can be solved without any error and still describe your neuron badly. That is a question for [a recording](#fitting), not for arithmetic.
- **Every corner.** These are 74 numbers. They cover the parts that everything else is built on, but your own model may go where none of them went. Try a finer step.
- **Real brains.** The fly check repeats a published simulation. Whether a living fly does the same was tested by the authors of that paper, for some of its predictions.

If a check fails on your computer, please report it with the page that `lab accuracy --report` makes. That is a mistake in NeuroLab, and we want to know.
