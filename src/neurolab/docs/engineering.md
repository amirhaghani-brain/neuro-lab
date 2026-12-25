# Neuroengineering

Four tools for people who build things that touch the nervous system: stimulate a nerve, calm a rhythm, sort spikes, decode a signal.

> These are simulations and analyses for study and design. They are not a clearance for use on people or animals.

## Excite a nerve fibre

An electrode beside a nerve has to be strong enough to start a spike and gentle enough not to harm the tissue.

```sh
lab stim nerve
lab stim nerve --shape biphasic --width 0.06 --area 6
lab stim nerve --fibre 12 --distance 2
```

[[figure nerve-duration | Short pulses need more current. Each dot is a threshold found by simulation.]]

The model is one myelinated fibre with 41 nodes in uniform tissue. It gives you:

- The **threshold** for your pulse, and for the same pulse turned around. A negative (cathodic) pulse needs several times less current than a positive one.
- **Rheobase**, the current that is enough when the pulse is long, and **chronaxie**, the pulse length that needs twice as much.
- How the threshold grows with distance, and which fibres answer first. Electrodes excite thick fibres first, the reverse of what the body does.
- The **Shannon number**, a rule from animal experiments that links charge and electrode size to damage. Tissue was harmed from about 1.85. For microelectrodes under 0.002 mm² the limit of 4 nC per phase is used instead.

[[figure nerve-distance | Twice the distance needs about four times the current.]]

**Limits.** Real tissue is not uniform, scar grows around an implant, and a nerve has thousands of fibres. The membrane of this model reacts fast: its chronaxie is about 0.02 to 0.03 ms, while large myelinated fibres are measured at about 0.05 to 0.2 ms, depending on the electrode (Ranck 1975; West and Wolstencroft 1983). So for pulses under about 0.3 ms expect a real nerve to need more than the model says, compared with its rheobase. For a device you need a geometry from images and a tool such as COMSOL or Sim4Life together with NEURON.

## Excite one neuron

```sh
lab stim cell hh
lab stim cell adex
```

The same question for any model neuron, your own too: strength against duration, and which pulse costs the least charge and the least energy. The battery of an implant pays for energy, the tissue pays for charge.

[[figure pulse | Hodgkin-Huxley. Long pulses reach the rheobase of 2.24, and at 1.6 ms it needs twice that.]]

## Calm a rhythm: closed loop

In Parkinson's disease, a rhythm of 13 to 30 per second grows too strong deep in the brain. Most stimulators against it run all day at a fixed rate. The first ones that **listen** and turn themselves up and down were approved in Europe and the USA in 2025. The next step would be a pulse only at the right moment of each wave.

```sh
lab stim loop beta                    # about a minute
```

[[figure loop | What a pulse does at each moment of the wave. Below zero the rhythm gets weaker.]]

NeuroLab builds that device. It follows the phase of the rhythm while the network runs, knowing only the past, as a real implant must. It tries eight moments of the wave, and compares them with the same number of pulses at random moments.

In the example the best moment makes the rhythm 0.4 dB weaker, and the worst one makes it 3.2 dB stronger. That is an honest and useful answer: in this network it is easy to feed the rhythm and hard to calm it, and a device with the wrong timing does harm. It is also why this is still a subject of research.

Try it on a network of your own:

```sh
lab new network my-loop --from beta
lab stim loop my-loop --current 150 --phases 12
```

Use `--reads` and `--into` to choose which group the device hears and which one it stimulates.

## Sort spikes

A wire between neurons hears several at once. Each one has its own shape, and on four wires close together, its own set of four shapes.

```sh
lab sort practice/tetrode             # with a known answer
lab sort YOUR-FILE
```

[[figure sorted-wire | 200 ms from one of four wires.]]

[[figure sorted-truth | The same 200 ms, taken apart.]]

[[figure sorted-shapes | The average shape of four of the units, each on the wire where it is largest. The sorter tells them apart by such shapes on all four wires.]]

The steps: keep the band where spikes live, make the noise alike at all frequencies, find spikes, describe each shape by a few numbers, group them, then go through the signal again with the shape of each neuron to catch spikes that lie on top of each other.

**Read the verdict of each unit.** *Single neuron* means that few spikes of others are mixed in, that no two spikes come too close together, and that no other unit looks alike. Units with another verdict still tell you about the neighbourhood, but not about one neuron.

How good is it? On practice recordings with new random numbers:

| Recording | Accuracy, on average | Neurons found well |
| :-- | :-- | :-- |
| Four wires, 4 neurons | 0.89 | almost all |
| Four wires, 6 neurons | 0.78 to 0.82 | three in four |
| One wire, 3 neurons | 0.33 | few |

The last row is not a flaw of the program. One wire does not carry enough information to tell three neurons apart. Of the units called *single neuron*, 33 of 34 were right.

**Limits.** This is made for one tetrode or a few wires that belong together, for minutes, not hours. For probes with hundreds of channels, and for electrodes that drift, use Kilosort or SpyKING CIRCUS.

Then go on with the units:

```sh
lab export last units.csv             # the spikes of each unit, as a table
lab analyze trains last
lab analyze pairs last
```

## Decode a signal

```sh
lab decode eeg-imagine                       # hands or feet, from an EEG
lab decode practice/arm --between left,right  # which way, from spikes
lab decode practice/arm                      # follow the hand
```

There are two kinds of question.

**Which one was it?** Give a recording with events that have names. For an EEG, it looks for mixes of electrodes whose rhythm differs between the events (common spatial patterns), then draws a line between them. For spikes, it counts them after each event and takes the most likely answer.

**Where is it going?** With `--follow`, or with a recording that has a movement in it, it reads out the movement moment by moment, in three ways:

[[figure arm-ways | How much of the hand's movement each way explains, on stretches that it never learned from.]]

- The **population vector**: each neuron votes for the direction it likes. It is from 1986, and easy to understand.
- A **history filter** weighs the spikes of the last few hundred milliseconds.
- A **Kalman filter** also knows that a hand cannot jump.

[[figure arm-true | The true path of the hand.]]

[[figure arm-said | The path read from 40 neurons.]]

### Is the score real?

Every score comes from data that the decoder never saw. It is shown next to the 95% range, and next to what the same decoder reaches with shuffled answers. If the text says *this may well be luck*, collect more events.

**Bits per minute** puts speed and accuracy into one number, so you can compare a slow and sure decoder with a fast and careless one.

### Your own recording

A table with events and their names is enough:

```sh
lab decode YOUR-FILE --file events.csv --between open,close
lab decode YOUR-FILE --follow hand.csv
```

`events.csv` has the time in milliseconds and a name in each row. For an EEG, set the time to use with `--begin` and `--end`, and the band with `--low` and `--high`. **Do not try many settings and report the best.** That turns luck into a result. Choose them on one recording and test them on another.

**Limits.** The decoder is trained and tested on one day. A real interface has to work tomorrow too, when the electrodes have moved, and that is much harder.
