# Lesson 3: why a neuron fires

This is the hardest lesson, and the one that changes how you see neurons. You will learn to read a phase plane.

## Two things that chase each other

Take a neuron with two variables: the voltage **v**, which is fast, and a slow variable **w** that pulls the voltage back. In the Morris-Lecar model, `w` is the share of potassium channels that are open.

Up to now we drew `v` against time. Draw `v` against `w` instead. A moment of the neuron's life is then one point, and its life is a path.

```sh
lab phase morris-lecar -p I=60
```

[[figure phase-rest | With an input of 60. The small arrows show where the neuron goes from each place. The path spirals into the crossing and stays.]]

There are two curves in the picture, called **nullclines**. On one of them, the voltage does not change. On the other, `w` does not change. Where they cross, nothing changes at all: the neuron can rest there. Such a point is an **equilibrium**.

Whether it does rest depends on the kind of crossing. Here the arrows lead inwards. Push the neuron a little and it comes back. The equilibrium is **stable**.

Now give it more input.

```sh
lab phase morris-lecar
```

[[figure phase-fire | With an input of 100. The curves still cross, but the arrows lead away from the crossing. The path runs round and round. Each round is a spike.]]

The curves still cross, so the neuron *could* rest. But the crossing has become **unstable**, like a pencil on its tip. The neuron runs around it for ever. A closed path like this is a **limit cycle**, and that is what regular firing is.

> A neuron does not fire because the voltage passes some magic number. It fires because the resting point has lost its hold.

## The moment it happens

Turn the input up slowly and watch the resting point. NeuroLab follows it for you.

```sh
lab bifurcation morris-lecar
```

[[figure bifurcation | Everything this neuron can do, for each input. The line is the resting point: solid where it holds, dashed where it does not. The band shows how far the voltage swings when it fires.]]

The answer in words: *From rest, it starts to fire at I = 93.86 through a Hopf bifurcation.* A **bifurcation** is the point where the behaviour changes for good. There are only a few ways in which a resting point can lose its hold. The two most common ones explain the two families of lesson 2:

- In a **Hopf bifurcation**, the resting point starts to swing, and the swings grow. The neuron begins to fire at the pace of those swings, which is not slow. This is class 2.
- In a **saddle-node bifurcation**, the resting point meets a second equilibrium and both vanish. The neuron can creep past the place where they were, as slowly as you like. This is class 1.

[[figure bifurcation-rate | How fast it fires. The rate does not start at zero.]]

## Two habits at once

The text also says that this neuron has two habits, for inputs from about 88.3 to 93.9 and again from 212 to 217. In those narrow ranges it stays at rest if it was resting, and keeps firing if it was firing. One push switches it on, another switches it off. A neuron like that has a memory of one bit.

## Try it yourself

1. Run `lab bifurcation morris-lecar class-1`. Which bifurcation is it, and at which rate does the firing begin?
2. Run `lab phase morris-lecar class-1 -p I=30`. How many crossings are there?
3. Open `lab phase morris-lecar --explore`. It is a page where you can drag the input and start paths wherever you click.

[[answer What you should find]]

It is a saddle-node bifurcation at 39.96, and the firing begins at 1.4 spikes per second: class 1.

There are three crossings: a stable one, where the neuron rests, a saddle, and an unstable one. As the input grows, the first two move towards each other. At 39.96 they meet and vanish. After that there is nowhere left to rest, and the neuron fires.

[[end]]

Read more in the guide [Phase planes and bifurcations](#dynamics), which also covers neurons with more than two variables.
