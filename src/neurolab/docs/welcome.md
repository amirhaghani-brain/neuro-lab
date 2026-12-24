# Welcome: what NeuroLab is

NeuroLab is a workbench for neuroscience that runs in a terminal. It simulates neurons, networks and a whole brain, opens real recordings, and connects the two.

You can use it in three ways, and you can move from one to the next.

<ul class="paths">
<li><a href="#lesson-1">I want to learn</a><p>Eight lessons. The first makes one neuron fire. The last builds a brain from the measured wiring of real people.</p></li>
<li><a href="#own-models">I have an idea to test</a><p>Write equations or a network in a text file, and every tool works with it.</p></li>
<li><a href="#tools">I know what I need</a><p>All tools, each under the question it answers. Then <a href="#commands">every command and option</a>.</p></li>
</ul>

## The shape of it

Everything in NeuroLab is one of three things.

- A **model** is something you can simulate: a neuron, a network or a brain. `lab models` lists them. Your own files join the list.
- A **recording** is something that was measured: a file of yours, an open data set, or a practice recording that NeuroLab makes with a known answer.
- A **run** is a result. NeuroLab keeps each one in `results/` with its numbers, its settings, an interactive report, and the command that repeats it.

The tools do not care which of these you hand them. You can fit a model to a recording, then analyze the fitted model as if it were a recording, then compare the two. That is where the interesting work happens.

```sh
lab analyze cell human-neuron     # measure a real neuron
lab fit human-neuron/noise        # find a model that behaves like it
lab check last                    # ask which parts of the answer to believe
```

## What makes it different

**It answers in sentences.** Every tool says what it found first, and shows the charts after that. A person who is new to a method can still read the answer.

**It says when not to believe it.** Simulations are repeated with a finer time step. Decoders are compared with shuffled answers. Fits are tested on data they never saw. When a result may be luck, the text says so.

**Its limits are written down.** Each guide has a part about what the method leaves out. Read those parts before you put a number in a thesis.

> NeuroLab is for research and learning. It is not a medical device, and nothing in it is medical advice.

## How to read these pages

Commands look like the box above. Press Copy, paste them in a terminal, and press Enter. Text after `#` is a remark and does nothing.

You can search all pages with the box at the top, or press `/`. The page works without a network. Open it again at any time with `lab docs`, or with `lab docs decode` to land on one subject.
