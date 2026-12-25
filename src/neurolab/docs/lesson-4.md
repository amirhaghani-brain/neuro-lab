# Lesson 4: neurons together

Connect neurons and something appears that none of them has alone. In this lesson 200 neurons find a common rhythm, and you slow it down.

## A rhythm that nobody keeps

```sh
lab sim gamma
```

This network has 160 neurons that excite others and 40 that inhibit them. Exciting cells are drawn in teal, inhibiting cells in violet.

[[figure gamma-spikes | Each row is one neuron and each mark one spike. The marks line up in waves: exciting cells first, inhibiting cells right after them.]]

Read the answer again: *The group as a whole has a rhythm of about 38 Hz.* But the exciting cells fire only 30 times a second. So most of them skip some beats. The rhythm belongs to the group, not to any member.

Rhythms between 30 and 80 per second are called **gamma**. They appear in the cortex when it pays attention to something.

## How it works

1. The exciting cells fire and wake up the inhibiting cells.
2. The inhibiting cells fire and silence everybody.
3. The silence lasts until the inhibition fades. Then the exciting cells fire again.

So the length of a beat should depend on how long inhibition lasts. That is a prediction. Test it.

## Change one number

The network is a text file. Look at it:

```sh
lab models gamma                  # every number that you can change
lab models gamma --equations      # the file itself
```

`IE.decay` is how long the inhibition from `I` to `E` lasts, in milliseconds. It is 5. Make it 20.

```sh
lab sim gamma -p IE.decay=20
```

The rhythm drops from 38 to 20 per second. Your prediction was right.

> This is more than a toy. Some sedatives and anaesthetics make exactly these synapses last longer, and gamma rhythms slow down under them.

## Networks that do something

A rhythm is the simplest thing a network can do. These do more. Each is a file that you can read and change.

```sh
lab sim balance                   # synapses that learn to keep the peace
lab sim decision                  # two groups compete until one wins
lab sim memory                    # a thought that stays after its cue is gone
```

[[figure decision | The left and the right group each hear evidence from second 1 to second 3, and the left one hears a little more. For a while they climb together. Then the left group wins and silences the other.]]

## Try it yourself

1. In `decision`, evidence for left arrives at 45 per second and for right at 35. Make them equal with `-p evidence_left.rate=40 -p evidence_right.rate=40`, and run it with `--seed 3`, `--seed 4` and `--seed 5`. Who wins?
2. In `gamma`, cut the inhibition with `-p IE.weight=0`. What happens to the rhythm?

[[answer What you should find]]

With equal evidence the winner depends on the random numbers, just as you choose at random when you cannot tell. Right wins with seed 3, left with 4 and 5. Most runs still decide. Now and then neither has won when the evidence ends, as with seed 2.

Without inhibition the beat is gone and the exciting cells fire as fast as they can. Epilepsy is sometimes described this way: too little inhibition, and nothing left to tell the group to pause.

[[end]]

Ready to build your own? The guide [A model of your own](#own-models) starts with a file that works.
