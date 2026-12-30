# Fit a model to a recording

Find the model neuron that behaves like a recorded one, and know how far to trust its numbers.

## What you need

The best recording has the voltage **and** the injected current, and the current should go up and down like noise. A current that jumps about visits every situation a neuron can be in, while a flat step visits one.

```sh
lab fit human-neuron/noise
lab fit YOUR-FILE --model lif
```

With spike times alone a fit is possible, but thousands of different neurons can produce the same spikes. NeuroLab then says that the answer is one of many.

## What it does

1. It keeps the last 30% of the recording back.
2. Between spikes, the equations of `lif` and `adex` are linear in most parameters. So those are not searched for. They are solved directly by least squares.
3. A search tunes the rest: threshold, reset, fatigue. It tries whole generations of neurons and keeps the ones whose spikes fall closest to the real ones.
4. It simulates the winner on the part that was kept back, and scores it there.

## Read the score

The score says how much of the firing the model explains on the part it never saw. If the recording repeats the same current several times, NeuroLab also measures how well the neuron predicts **itself**. That is the ceiling. In [lesson 5](#lesson-5), the model reaches 59%, and so does the neuron.

If the model is far below the ceiling, something in the neuron is missing in the model. Try `adex` instead of `lif`, or write a model with the part you suspect.

If it does well on the first part and badly on the second, it learned the noise. Take a simpler model or a longer recording.

## Which numbers to believe

A model can fire at the right moments with wrong parameters, because they make up for each other. Ask:

```sh
lab check last
```

NeuroLab takes your fitted neuron, makes three noisy copies of it with known values, and fits each one again. Parameters that come back are **pinned down** by a recording like yours. Parameters that come back rough, or not at all, should not be reported as properties of the cell.

The uncertainty it gives is the least you should allow for. It assumes that the real neuron is exactly the model, and no real neuron is.

## Use the fitted neuron

The answer ends with the command that simulates it. You can also analyze it, map it, or put its values into a group of a network.

```sh
lab fit data/example-cell.csv         # a made-up cell with known values: C = 180 pF, g_L = 11 nS
lab show last --report
lab compare last data/example-cell.csv
```

## Tips

- `--effort 3` searches longer. Do this when two fits with different `--seed` disagree.
- Correct the voltage for the resistance of the pipette before you fit. NeuroLab cannot see that error, and it ends up in the parameters.
- A minute of noisy current is usually enough. Ten seconds are not.
