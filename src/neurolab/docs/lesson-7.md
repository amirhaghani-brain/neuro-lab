# Lesson 7: read an imagined movement

A person sits still and only *thinks* of moving the hands or the feet. A program tells from the brain waves which of the two it was. You will build that program in one line, and then try hard to prove it wrong.

## The recording

```sh
lab data get eeg-imagine          # 7.8 MB
```

The same person as in lesson 6. A mark appears on a screen, and the person imagines opening and closing both fists, or moving both feet, for four seconds. This happened 45 times.

## Decode it

```sh
lab decode eeg-imagine --report
```

*The decoder is right 100% of the time, where luck gives 50%.*

[[figure imagine-when | How often it is right, for each moment around the mark. Before the mark it is at chance, as it has to be. It needs about a second to become sure.]]

## Where the answer comes from

Over the cortex that controls movement there is a rhythm of 8 to 30 waves a second. It fades when you move, and also when you only imagine it. The hands are controlled from the sides of the head, the feet from the middle. So the *place* where the rhythm fades gives the answer away.

The decoder finds that place by itself. It looks for the mix of electrodes whose rhythm differs most between hands and feet.

[[figure imagine-head | Where the rhythm is stronger while the person thinks of both hands. The decoder worked this out from the data. Nobody told it where hands and feet are.]]

This is a **brain-computer interface**. With it, a person who cannot move could choose between two things. NeuroLab also says how fast: about 17 bits a minute. That is enough for three letters.

## Try to prove it wrong

100% should make you suspicious. There are three ways to fool yourself.

**It learned the answers by heart.** NeuroLab trains on some events and tests on others, always.

**It was luck.** NeuroLab shuffles the answers 200 times and trains again each time. With shuffled answers, the score stays under 65% in 95 of 100 tries.

**It reads something else**, such as a twitch or a blink. Here is a test: look at a time when the brain cannot know yet, and at a rhythm that has nothing to do with movement.

```sh
lab decode eeg-imagine --begin 0 --end 500
lab decode eeg-imagine --low 30 --high 60
```

Both fall back to about 60%, which may be luck. So the answer sits in the right rhythm at the right time.

> The data are honest, and still they come from one person who is unusually easy to read. For most people a decoder of this kind is right 60 to 90% of the time, and for some it does not work at all.

## A harder one

```sh
lab data get eeg-hands            # 7.8 MB
lab decode eeg-hands
```

This tells a left fist from a right one. It gets 64%, and NeuroLab says: *With shuffled answers it reaches that score in 0.055 of the tries, so this may well be luck. More events would settle it.* That is not a failure. It is the correct answer to the question whether 45 events are enough.

## Try it yourself

1. `lab decode practice/arm` follows a hand in space from 40 neurons. How much worse does it get with `practice/arm:10`, and how much better with `practice/arm:100`?
2. Which is easier for a decoder: brain waves from the scalp, or spikes from inside the brain? What is the price?

[[answer What you should find]]

It explains 74% of the movement with 40 neurons, 53% with 10 and 87% with 100. Each further neuron adds less than the one before.

Spikes carry far more. `lab decode practice/arm --between left,right` needs half a second for an answer that the EEG gives after three and a half. The price is an operation that puts electrodes into the brain.

[[end]]

The guide [Neuroengineering](#engineering) goes on from here, with spike sorting and stimulation.
