# Lesson 2: how hard to push

A neuron turns input into spikes. This lesson measures how, and finds two families of neurons that do it differently.

## One curve for one neuron

You could run the same neuron 21 times and write down how fast it fires. `--sweep` does that in one go.

```sh
lab sim adex --sweep I=0:1000:21
```

`0:1000:21` means 21 values from 0 to 1000. The unit is picoampere, a millionth of a millionth of an ampere. That is the size of the currents in a real cell.

[[figure fi-adex | Each dot is one simulated neuron. It is silent up to a point, then fires faster and faster.]]

This curve is called the **f-I curve**, frequency against current. It is the first thing a laboratory measures in a new cell. Two numbers describe it:

- The weakest current that makes it fire, called the **rheobase**. Here it is between 200 and 250 pA.
- The slope, called the **gain**: how many more spikes for a little more current.

## Two families

Look at how the curve begins. Compare these two.

```sh
lab sim morris-lecar class-1 --sweep I=30:60:31
lab sim hh --sweep I=0:20:21
```

[[figure fi-class1 | This neuron starts at a few spikes per second. Any rate is possible.]]

[[figure fi-hh | This one is silent, then gives a single spike, and then fires at 50 to 60 per second at once. There is no slow firing.]]

The first is called **class 1**. It turns the strength of an input into a rate, smoothly, like a dimmer. The second is **class 2**. It is more like a switch, and it cares about rhythm: inputs that arrive at its own pace move it more than others.

Alan Hodgkin found the two families in the nerves of crabs in 1948. Fast inhibitory cells of the cortex often belong to class 2, and pyramidal cells to class 1.

## Try it yourself

1. Find the point where the Hodgkin-Huxley neuron begins to fire again and again. Start with `lab sim hh --sweep I=5:8:13 -t 1s`, which gives every current a full second.
2. At `I=2.5` that neuron fires once and then stays quiet, although the current keeps flowing. Why could that be useful?

[[answer What you should find]]

It starts between 6.25 and 6.5. At 6.25 it fires seven times and gives up. At 6.5 it goes on for ever, at 55 per second.

A neuron that fires once at the beginning reports a **change**, not a level. That is good for noticing that something has started. Many neurons for hearing and touch work this way.

[[end]]

## What you know now

You can describe a neuron with a curve and two numbers, and you can tell two families apart. You do not know yet *why* one can fire slowly and the other cannot. That is the most beautiful part of the subject, and it comes next.
