# The Studio

The Studio is NeuroLab in a window. Learning and working happen in the same place, side by side.

```sh
lab studio                # opens in your browser
lab studio --window       # opens as a window of its own, and ends when you close it
lab studio --no-browser   # only prints the address
```

A double click on [the AppImage](#install) does the same, and `o` in the terminal dashboard.

It runs on your computer and nowhere else. No other computer can reach it, and other pages in your browser cannot either. It needs no network.

## What is in it

| Page | What you do there |
| :-- | :-- |
| **Learn** | Small projects. You guess, you try, you write the equation yourself, and you see what it means |
| **Station** | **Write** [Neuro](#neuro) or Python and watch it come alive. Or **Connect** blocks on [the canvas](#canvas) |
| **Models** | Every neuron and network that is ready to use, alive, with its knobs |
| **Brain** | 76 regions with their activity. A script can change it while it runs |
| **Wiring** | Every neuron of a worm or a fly in 3D, and who is joined to whom. Drive some and see who answers. [More](#connectomes) |
| **Tools** | All tools of NeuroLab as forms, each under the question it answers |
| **Results** | Everything you kept, with its report and the command that repeats it |
| **Guide** | These pages |
| **Extend** | Tools, file readers and blocks of your own, and packs from other people. [More](#extend) |

## Several things at once

Every page opens in a tab. Drag a tab to the edge of the window and the two stand side by side. You can have as many as you like: a lesson on the left, the Station on the right, the brain below.

`Ctrl K` finds any page, tool, model or file by name. Next time you open the Studio, everything stands where you left it.

## The Station

The left side is text, the right side is what the text does. Change a number and the running cells change with it. Drag a number sideways to turn it like a knob.

Below the picture stand the equations as mathematicians write them, with the values they have at this moment. Point at a letter to see what it stands for.

`Write` and `Connect` at the top are two ways to the same thing: text, or blocks and wires.

## Which details are real

The activity, the numbers and the wiring are what the engine calculates. The shape of the brain comes from averaged scans of real people. The trees of the neurons are grown by a program with the statistics of real ones, so no single branch was ever measured. The branches on the page **Wiring** are the exception: those of the worm come from photographs of a real one.

Some details are only there to help the eye: the glow of a spike along an axon is slower than in life, small vesicles are larger than they should be, and the colours are chosen. The picture says so where it matters.

## Your files

The Studio reads and writes the folder you started it in. Programs are saved in `scripts/`, canvases in `flows/`, your own blocks, tools and readers in `blocks/`, `tools/` and `readers/`, results in `results/`. They are plain text files, and everything else in NeuroLab can use them.
