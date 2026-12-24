# Lesson 6: the rhythms of the brain

Close your eyes and a rhythm of ten waves a second appears at the back of your head. In this lesson you find it in a real recording, and you learn to tell a rhythm from noise.

## Get the recording

An electrode on the scalp picks up the voltage of millions of neurons at once, as long as they move together. This is an **EEG**. This one has 64 electrodes, on one person who sits still: one minute with open eyes, one minute with closed eyes.

```sh
lab data get eeg-rest             # 2.6 MB
lab open eeg-rest
```

You see 64 wiggly lines. Somewhere in there is a rhythm.

## From waves to frequencies

Any signal can be taken apart into waves of different speeds. How strong each speed is, is called the **spectrum**.

```sh
lab analyze rhythm eeg-rest --against eeg-rest/eyes-open --report
```

[[figure alpha | Each point says how strong the waves of that frequency are, with eyes closed and with eyes open. The peak at 10 per second is there only when the eyes are closed. Data: Schalk et al. 2004, PhysioNet.]]

Two things are in this picture:

- A slope that falls from left to right. Every brain signal has it, and so do many things that are not brains. It is a **background**, not a rhythm.
- A **peak** that stands on top of the background. That is a rhythm.

This difference matters. A tool that only adds up the power between 8 and 13 waves a second calls everything a rhythm, even pure noise. NeuroLab first fits the background and reports only what rises above it. Here the peak stands 23 dB above it, which is about 200 times.

The rhythm was found by Hans Berger in the 1920s, and it was the first one he found, so it is called **alpha**. It is 38 times as strong with the eyes closed as with the eyes open.

## Where is it?

[[figure alpha-head | The head from above, nose at the top. The rhythm is strongest at the back, over the part of the cortex that sees.]]

It is strongest at O1, O2 and PO8. The letters name the lobe, O for occipital, and odd numbers are on the left. The part of the brain that sees goes into a slow swing when there is nothing to see.

## A trap

Now ask the same of the recording with open eyes.

```sh
lab analyze rhythm eeg-rest/eyes-open
```

It finds a strong rhythm at 2 per second, at Fp1 and Fp2. A discovery? Those electrodes sit on the forehead, right above the eyes. The eyeball is a small battery, and each blink moves it. NeuroLab says so in the last line, but it cannot know every trap of this kind. Always look at **where** a rhythm is before you believe **what** it is.

## Try it yourself

1. The answer also lists weaker rhythms at 20 and 25 per second. One of them is not a rhythm of its own. Which one, and what is it?
2. Look at one electrode at a time: `lab analyze rhythm eeg-rest -c Oz`, then `-c Fz`. How far forward does alpha reach?

[[answer What you should find]]

20 is twice 10. When a wave is not a perfect sine, its spectrum has further peaks at twice and three times the frequency. They are called **harmonics**, and they say something about the shape of the wave, not about a second rhythm.

Alpha reaches the front too, only weaker. Part of that is real, and part is the skull and skin, which smear every signal over the whole head.

[[end]]
