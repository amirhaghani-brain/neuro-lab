# Can I trust it?

A wrong simulation looks as good as a right one. This guide explains how NeuroLab tests its own results, and what remains for you to test.

## Four questions

```sh
lab check                             # does the engine agree with known theory?
lab check last                        # does this run hold up?
lab check data/example-cell.csv       # is this recording clean?
```

**The engine.** `lab check` compares it with cases that have an exact answer: how a membrane charges, how fast a leaky neuron fires for a given current or in noise, the rhythm of the Hodgkin-Huxley neuron, published firing patterns. It takes about 20 seconds. [How right is NeuroLab?](#accuracy) goes much further, with 72 numbers and every source.

**A simulation.** The run is repeated in three ways: exactly as it was, with half the time step, and with other random numbers. If the finer step changes the answer, the first answer was an accident of the calculation. If other random numbers change it, you were looking at one draw of a lottery.

**A recording.** It looks for clipping, drift, too few spikes, and intervals that are too short for one neuron.

**A fit.** It finds out which parameters the recording pins down. See [Fit a model](#fitting).

A mark is passed, careful or problem. *Careful* means that a person should look. The command ends with an error when something fails, so a script can stop there.

## How analyses protect themselves

| Tool | What it compares with |
| :-- | :-- |
| `decode` | The same decoder on shuffled answers, and only events it never learned from |
| `analyze pairs` | What slow changes of the rate alone would give, with a limit for the number of pairs |
| `analyze rhythm` | The background that every signal has, and shuffled pieces for `--against` |
| `analyze crowd` | Neurons with the same rates and nothing in common |
| `sort` | A verdict for each unit: noise mixed in, spikes too close together, distance to its neighbours |
| `stim loop` | The same number of pulses at random moments |
| `brain build` | The wiring alone, without any simulation |
| `brain lesion` | The same undamaged brain, scanned again |

## One run is not a result

This is worth doing once with your own hands. Switch off a region of the brain and compare:

```sh
lab sim brain
lab sim brain --silence "left thalamus"
lab compare 2 1
```

*Regions moving together* falls by 84%. It looks like a discovery. Now do both again with other random numbers and four times as long:

```sh
lab sim brain --seed 2 -t 20s
lab sim brain --seed 2 -t 20s --silence "left thalamus"
lab compare 2 1
```

The difference is gone. It was one draw of a lottery. A real test needs many runs of each kind, and that is what `lab brain lesion` does.

## What only you can check

- **The question.** A correct answer to the wrong question passes every test here.
- **The assumptions.** Each guide names them. Decide whether they hold for your case.
- **How often you looked.** If you try twenty analyses, one of them will look special by luck. Decide what you test before you look, or test it again on new data.

## Repeat it

Each run keeps its settings, its random seed, the versions of the software, and the command. `lab repeat last` does it again and compares every number to the last digit.
