# Recordings

Open a file, check it, and analyze it. Everything here works on a file of yours, on open data, on practice recordings, and on any run you saved.

## Open it

```sh
lab open YOUR-FILE
lab open human-neuron/noise           # open data
lab open practice/links               # made by NeuroLab, with a known answer
```

NeuroLab reads CSV and other tables, NumPy, MATLAB, EDF, NWB, and every format that Neo knows, such as ABF, Spike2, Blackrock and Plexon. It shows the signal, says how each neuron fires, and checks the recording for trouble: clipping, drift, spikes that come too fast for one neuron, too few spikes.

When the file leaves something open, NeuroLab guesses and **says what it guessed**. You can overrule each guess:

| Option | Use it when |
| :-- | :-- |
| `--rate 20000` | the file has values but no times |
| `--time-unit s` | times are in seconds |
| `--kind spikes` | the numbers are spike times, not a voltage |
| `--threshold -20` | spikes were counted at the wrong height |
| `--var name` | the file has several columns or variables |
| `--sweep 3`, `--sweep all` | the file has several sweeps |

The simplest table that works has a header with units, such as `time_ms, voltage_mV, current_pA`. Two columns named `time` and `neuron` make a list of spikes.

## What kind of cell? `analyze cell`

Give it a recording with steps of current. It measures what a patch-clamp laboratory reports: resting voltage, resistance, time constant, sag, rheobase, gain, adaptation, and the shape of a spike.

The current has to jump to a value, stay there, and go back. With any other current NeuroLab says no, because the answers would be wrong. Use `lab fit` there.

```sh
lab analyze cell human-neuron
```

[[figure human-resistance | The voltage of a human neuron during each weak step of current. The slope of this line is the input resistance.]]

The threshold of a spike is where the voltage begins to climb faster than 5% of its steepest climb. Other programs use a fixed 20 mV per ms. The two can differ by a few millivolts, so say in your methods which one you used.

## How regular? `analyze trains`

```sh
lab analyze trains practice/arm
```

Three measures, and each corrects a weakness of the one before:

- **CV**, the spread of the intervals. It also grows when the rate drifts slowly, which has nothing to do with irregular firing.
- **LV** compares each interval only with the next one, so a slow drift does not matter. 0 is a clock, 1 is chance, and above 1 are bursts.
- **Fano factor**, how much the count varies from one window to the next. 1 is chance.

## Who drives whom? `analyze pairs`

```sh
lab analyze pairs practice/links
```

[[figure links | How often neuron 1 fires just before or after neuron 0. The peak at 2 ms is a true link: this recording was made with one.]]

Two neurons can fire together because one drives the other, or because both follow the same rhythm. NeuroLab smooths each correlogram to estimate the slow part, and reports only peaks and dips that stand out sharply from it, within 5 ms and in one direction. The practice recording has two links, one that excites and one that inhibits. It finds these two and no others.

Even so, a peak is a hint and not a proof. A third neuron that drives both with different delays leaves the same trace.

## Which rhythms? `analyze rhythm`

```sh
lab analyze rhythm eeg-rest --against eeg-rest/eyes-open
```

[[figure alpha | The peak is a rhythm. The falling line under it is not.]]

[Lesson 6](#lesson-6) explains the picture. With `--against`, the comparison is tested by shuffling pieces of the two recordings. For spikes, it finds rhythms in the firing of the whole group.

## What follows an event? `analyze trigger`

```sh
lab analyze trigger eeg-hands -c C3 -c C4
lab analyze trigger practice/arm --before 300 --after 700
lab analyze trigger human-neuron/noise --neuron 0 --before 50 --after 10
```

It averages what happens around events: marks in the file, times you give with `--at`, or a table with `--file`. With `--neuron`, the event is a spike of that neuron, so you see what led up to it. The band around a curve is the standard error. For signals, it also draws how each rhythm grows and fades around the event.

## What do they do together? `analyze crowd`

```sh
lab analyze crowd practice/arm
```

[[figure crowd | How much of the activity each pattern carries, next to what neurons without anything in common would give.]]

The activity of forty neurons is a point in a space with forty directions. Often it stays close to a few of them. This tool finds those patterns (with principal component analysis), counts how many are stronger than chance, and draws the path of the population through the first two.

## Practice first

Practice recordings are made on the spot, and their true answer is known. Try a method on one before you use it on your own data.

[[practice]]

Add a number for more or fewer neurons, and a second one for another draw: `practice/tetrode:4:7`.
