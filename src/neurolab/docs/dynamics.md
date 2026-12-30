# Phase planes and bifurcations

Four tools that explain a model instead of only running it. If phase planes are new to you, do [lesson 3](#lesson-3) first.

## Phase plane

```sh
lab phase morris-lecar
lab phase morris-lecar -p I=60 --from -20,0.1 --from -60,0.4
lab phase adex --explore              # in the browser: drag the input, click to start a path
```

[[figure phase-fire | Nullclines, equilibria and one path of the Morris-Lecar model.]]

The picture shows the curves on which one variable stands still, the points where both do, and where the arrows lead. `--from` starts more paths.

**Models with more than two variables** have more than two axes, so a flat picture cannot show everything. NeuroLab draws the voltage against one slow variable, and holds the other variables at the values they settle to. `--against` chooses the slow variable. The equilibria are still those of the full model. The arrows are a slice of it.

## Bifurcations

```sh
lab bifurcation morris-lecar
lab bifurcation hh --along I=0:180
lab bifurcation morris-lecar --along V3=0:20 -p I=60
```

[[figure bifurcation | Each equilibrium for each input, and the range of the voltage while the neuron fires.]]

NeuroLab follows every equilibrium while one parameter moves. At each point it computes the **eigenvalues**: how fast small pushes grow or fade, and whether they swing. A sign change marks a bifurcation:

| What happens | Name | What it means for the neuron |
| :-- | :-- | :-- |
| One real eigenvalue passes zero, two equilibria meet | Saddle-node | Rest vanishes. Often the start of firing that can be slow |
| A pair of eigenvalues passes zero while swinging | Hopf | Rest begins to ring. Firing starts at the speed of the ringing |

Then it simulates the neuron twice for every value: once from rest, and once from the middle of its firing. Where the two differ, the neuron has two habits, and its past decides which one you see. The ends of such a range are found with a second, finer scan, to about a thirtieth of the distance between two points of the chart.

The words *class 1* and *class 2* come from how fast the neuron fires just above the point where it starts, as Hodgkin defined them.

## A map of two parameters

```sh
lab map izhikevich --x I=0:40 --y d=0:12 --measure pattern
lab map adex --x I=0:1000 --y b=0:200
```

[[figure map | Every point is a neuron with other settings, coloured by its firing pattern.]]

A map answers the question *where do I find this behaviour?* `--measure` takes `pattern`, `rate`, `irregularity`, `adaptation` and others, and works on networks and the brain too:

```sh
lab map balance --x inhibit_E.weight=1:6:5 --y E.count=400:1200:3 --measure rate --group E
```

A network map takes as long as all its networks together, so start with a coarse grid.

## What matters

```sh
lab sensitivity adex
```

[[figure sensitivity | How much the firing rate changes when one parameter grows by a tenth.]]

Use it before you measure anything. The parameters at the top are the ones you have to know well. Those at the bottom can stay at a textbook value.

It moves one parameter at a time. Two that change together can do something neither does alone. A map shows that.

## What to be careful with

- Bifurcations of **cycles**, such as the point where firing is born away from rest, are found by simulation, not by following the cycle. Their position is as exact as the steps of the scan.
- Neurons with a reset, such as `adex` and `izhikevich`, are not smooth. Their equilibria are exact, but firing can end or change through the reset, and no eigenvalue shows that.
- A specialist tool such as XPPAUT or MatCont follows cycles and codimension-two points. NeuroLab does not.
