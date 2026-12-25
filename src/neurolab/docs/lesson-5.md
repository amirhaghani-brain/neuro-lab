# Lesson 5: a real human neuron

Until now you looked at models. This neuron is real. You will measure it as a laboratory does, find a model that behaves like it, and learn when to distrust that model.

## Get the recording

When a person has brain surgery, a small piece of healthy tissue sometimes has to be removed on the way in. With the person's consent, it can be kept alive for a few hours. The Allen Institute recorded this neuron from such a piece, from the frontal lobe of a 25-year-old who had had epilepsy for nine years, and gives the recording to everyone.

```sh
lab data get human-neuron         # 34 MB
lab data about human-neuron       # whose work it is, and how to cite it
```

This needs the `files` extra from the [install page](#install).

## What kind of cell is it?

A thin glass pipette touches the cell, sends steps of current into it, and records the voltage.

```sh
lab analyze cell human-neuron --report
```

It says: *It rests at -70.5 mV and fires from 90 pA, with spikes 0.75 ms wide. Its input resistance is 150 MOhm and its time constant 22.1 ms.*

[[figure human-gain | Rheobase and gain, as in lesson 2, but now from a living cell. Data: Allen Institute for Brain Science, Cell Types Database.]]

What the numbers mean:

| Property | Here | What it tells you |
| :-- | :-- | :-- |
| Resting voltage | -70.5 mV | Where it sits when nothing happens. A cell that rests above -55 is often damaged |
| Input resistance | 150 MOhm | How far a small current moves the voltage. Small cells have a high resistance |
| Time constant | 22 ms | How long it remembers an input. Two inputs within this time add up |
| Rheobase | 90 pA | The weakest current that makes it fire |
| Spike width | 0.75 ms | Wide spikes point to an excitatory cell, spikes under 0.4 ms to an inhibitory one |

NeuroLab gets the same values that the Allen Institute published for this cell, to within a few percent. You can check a tool that way whenever somebody else has measured the same thing.

## Find a model for it

The laboratory also gave the cell a noisy current that goes up and down like the input in a living brain. It gave the *same* noise four times. Search for a model neuron that fires when this cell did:

```sh
lab fit human-neuron/noise        # one to two minutes
```

The answer has two parts, and both matter.

1. *On the part it had never seen, the model explains 59% of the firing.* The last 30% of the recording was kept back. A model that has only learned the first part by heart fails here.
2. *The neuron explains 59% of its own when the same input is repeated.* A real neuron does not do exactly the same thing twice. No model can predict the neuron better than the neuron predicts itself, so 59% is full marks.

> Always ask what the best possible score is. A score of 59% sounds poor until you know that the cell itself does no better.

## Now distrust it

The model fires at the right moments. Does that mean its numbers are those of the cell? Compare. The fit found a leak conductance of 3.4 nS. A conductance is one divided by a resistance, and 3.4 nS makes about 290 MOhm. You measured 150.

So the timing is right and this value is not. The other parameters made up for it. This happens in every fit with many parameters, in every tool, and most tools do not mention it. NeuroLab has a command for it:

```sh
lab check last                    # a few minutes
```

It makes copies of the fitted neuron, adds the same amount of noise, and fits them again. The true values of the copies are known. Values that do not come back are values that the recording does not pin down, and it lists them.

## Try it yourself

1. Fit a simpler model with `lab fit human-neuron/noise --model lif`. How much worse is it?
2. You would like to report the resistance of this cell. Which command do you take it from, and why?

[[answer What you should find]]

The simple model has no adaptation and a fixed threshold. Compare its score on the unseen part with the 59% of the larger model. If the difference is small, the simple model is the better one to work with.

Take the resistance from `lab analyze cell`. It measures the resistance directly from small steps. The fit only needs a resistance that makes the spikes come out right.

[[end]]

The guide [Fit a model](#fitting) covers your own recordings.
