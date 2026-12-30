# Lesson 8: build a living brain

Everything so far comes together here. You will take the measured wiring of real brains, run a simulation on it, look at the result with a simulated scanner, and ask how much it resembles real people.

## Three kinds of measurement

```sh
lab data get hcp eeg-rest human-cells
```

- **Wiring.** Water in the brain moves along nerve fibres more easily than across them. An MRI scanner can see that, and a computer follows the likely paths from region to region. The number of such paths tells how strongly two regions are joined. It is an estimate, not a count of real fibres.
- **Rising and falling together.** In a person who lies still, some regions become active together, minute after minute. Functional MRI sees it. This is called **functional connectivity**.
- **Rhythm.** The EEG of lesson 6.

The first two are averages over many young adults of the Human Connectome Project.

## Build it

```sh
lab brain build                   # about a minute
```

NeuroLab gives each of 76 regions a small model that makes a rhythm. It joins the regions as the measured wiring says, sets the rhythm to that of the person with closed eyes, simulates eight minutes, and passes the activity through a model of blood flow, because blood is what a scanner sees. Then it compares.

[[figure brain-match | How well three brains match the functional MRI of real people. 1 would be perfect, 0 is no better than chance.]]

- NeuroLab's built-in brain has a wiring that is only a sketch. It reaches 0.25.
- The measured wiring by itself, with no simulation at all, reaches 0.45. Regions that are joined tend to work together.
- The simulation on the measured wiring reaches 0.51. The dynamics add something, but the wiring does most of the work.

That second bar is the important one. Many texts report the third number and leave the second one out.

[[figure brain-waves | The simulated rhythm at the back of the head, next to that of the real person.]]

Then the finished brain opens in 3D. Turn it, press a region, and watch the activity spread along the measured paths.

## Make it better

A brain is described by a **recipe**, a short text file.

```sh
lab new brain mine                # writes models/mine.toml
lab brain tune mine --write       # tries 20 settings, keeps the best
lab brain build mine
```

`tune` picks the settings on one half of the region pairs and scores them on the other half. So the number it gives is not a boast.

You can also let the links learn:

```sh
lab brain learn mine
```

MRI shows likely paths, but not how strongly they act. This makes links a little stronger or weaker, until the regions move together more like those of real people. It never adds a link that MRI did not see. It is tested on region pairs that it never saw, and on some splits of the data it helps while on others it does not. It tells you which.

## Look inside one region

```sh
lab brain zoom "right superior parietal"
```

[[figure zoom | Half a second of one region, rebuilt from 500 single neurons. Teal excites, violet inhibits.]]

A region was one small model up to now. This rebuilds it from 500 neurons, and each is a copy of a human neuron that the Allen Institute measured one by one, as you did in lesson 5. The rest of the brain keeps running and talks to them.

You are now looking at one thing at two sizes: a brain of 76 regions, and one of its regions made of living cells.

## Damage it

What happens to the rest of a brain when a tumour, a stroke or an operation takes one region away?

```sh
lab brain lesion "right superior frontal"   # about a minute
lab brain lesion "left thalamus"
```

[[figure lesion | How much the links of each region changed when the right superior frontal region was taken out. Bars that pass the line are more than chance explains.]]

This scans the whole brain six times and the damaged one six times. Scans differ even when nothing was changed, so it reports only what goes beyond that.

The right superior frontal region has the strongest links of all 76, taken together. Without it, the pattern of the whole brain changes, and regions on the *other* side feel it too. Neurologists know this effect: a wound in one place disturbs places far away.

The loss of the left thalamus changes much less in this model. Whether that is true of people is another question. In the model, the thalamus is a region like any other. In you, it is the gate for almost everything you see, hear and feel.

## What this is, and what it is not

It is a real method. Research groups use models of this kind to ask how a tumour, a stroke or an operation changes a brain. The guide [The brain](#brain) names the papers.

It is not a mind, and it does not think. It has 76 regions where you have 86 billion neurons. It gets the broad shape of resting activity about half right. That is in the usual range for models this simple, and knowing that is part of knowing the subject.

## Where to go now

You have used most of NeuroLab. Three good next steps:

- Test an idea of your own: [A model of your own](#own-models).
- Bring your own data: [Recordings](#recordings).
- Look through [all tools](#tools) and find one you have not touched.
