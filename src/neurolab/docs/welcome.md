# Welcome: what NeuroLab is

NeuroLab is an ecosystem for neuroscience on your own computer. In one place you learn how neurons work, build your own, open real recordings, and find out what they say.

<ul class="paths">
<li><a href="#studio">I want to learn by doing</a><p>Open the Studio. Eleven projects start with one leaking neuron and end with a brain that follows your rule.</p></li>
<li><a href="#neuro">I have an idea to test</a><p>Write an equation and watch it become a neuron. Or connect blocks, train networks, and stimulate a nerve.</p></li>
<li><a href="#tools">I have data, or a question</a><p>All tools, each under the question it answers: sorting, decoding, rhythms, model fitting.</p></li>
<li><a href="#engineering">I build things for nerves</a><p>Find the pulse that wakes a nerve, check that it is safe, sort spikes, decode a movement, stimulate at the right moment.</p></li>
</ul>

```sh
lab studio                # everything in one window
lab                       # the same tools in the terminal
```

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

## Four ways in

| | Good for |
| :-- | :-- |
| [**The Studio**](#studio), a window | Learning, building, looking. Everything side by side |
| [**The terminal**](#commands), `lab` | Repeating work, long runs, computers without a screen |
| **Python**, `import neurolab as nl` | Your own scripts and notebooks |
| [**Neuro**](#neuro), a small language | Equations that become neurons |

They share one engine and one folder. What you make in one is there in the others.

## What makes it different

**It answers in sentences.** Every tool says what it found first, and shows the charts after that. A person who is new to a method can still read the answer.

**It says when not to believe it.** Simulations are repeated with a finer time step. Decoders are compared with shuffled answers. Fits are tested on data they never saw. When a result may be luck, the text says so.

**Its limits are written down.** Each guide has a part about what the method leaves out. Read those parts before you put a number in a thesis.

> NeuroLab is for research and learning. It is not a medical device, and nothing in it is medical advice.

## How to read these pages

New here? Take the lessons in order. They use the terminal, and each takes about ten minutes. [The maths](#maths) explains the ideas behind them, one small project each.

Commands look like the box above. Press Copy, paste them in a terminal, and press Enter. Text after `#` is a remark and does nothing.

You can search all pages with the box at the top, or press `/`. The page works without a network. Open it again at any time with `lab docs`, or with `lab docs decode` to land on one subject.
