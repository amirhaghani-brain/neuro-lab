# The Studio

The Studio is NeuroLab in a window. Learning and working happen in the same place, side by side.

```sh
lab studio                # opens in your browser
lab studio --window       # opens as a window of its own, and ends when you close it
lab studio --no-browser   # only prints the address
```

A double click on [the AppImage](#install) does the same, and `o` in the terminal dashboard.

It runs on your computer and nowhere else. No other computer can reach it, and other pages in your browser cannot either. It needs no network.

## The first start

The first time you open it, the Studio asks three short questions: how well you know neuroscience, what you want to do first, and how it should look. You answer by pulling a light into a neuron until it fires. A click, a tap or the keyboard does the same.

| Question | What your answer changes |
| :-- | :-- |
| **How well do you know neuroscience?** | How often a new word is explained, which settings are open, and which program the Station begins with |
| **What do you want to do first?** | The space you start in |
| **How should it look?** | Dark, light or like your computer, and the size of the text |

You can skip the questions. **You**, the last button at the top, holds your answers, and you can change each of them at any time. They stay on your computer, and they never lock anything.

## Three spaces

The Studio has three spaces, one for each way to use it. Each shows only what belongs there.

| Space | What it is for | Pages |
| :-- | :-- | :-- |
| **Learn** | Understand it. A path of small projects, one step at a time | **Path**, **Projects**, **Models**, **Brain** |
| **Work** | Ask your data. One recording on the desk, and the questions you can ask it | **Desk**, **Tools**, **Results** |
| **Build** | Make your own: equations, scripts, networks from blocks, tools | **Start**, **Station**, **Canvas**, **Models**, **Brain**, **Wiring**, **Extend** |

What each page does:

| Page | What you do there |
| :-- | :-- |
| **Projects** | Small projects. You guess, you try, you write the equation yourself, and you see what it means. Their questions come back after a week. [How the projects teach](#learning) |
| **Station** | Write [Neuro](#neuro) or Python and watch it come alive |
| **Canvas** | Connect blocks on [the canvas](#canvas) |
| **Models** | Every neuron and network that is ready to use, alive, with its knobs |
| **Brain** | 76 regions with their activity. A script can change it while it runs |
| **Wiring** | Every neuron of a worm or a fly in 3D, and who is joined to whom. Drive some and see who answers. [More](#connectomes) |
| **Tools** | All tools of NeuroLab as forms, each under the question it answers |
| **Results** | Everything you kept, with its report and the command that repeats it |
| **Extend** | Tools, file readers and blocks of your own, and packs from other people. [More](#extend) |

The guide you are reading opens in every space.

## Several things at once

**Together**, at the top, puts two or all three spaces side by side. A lesson can stand on the left while you build the same neuron on the right. Hold `Shift` while you click a space, and it comes beside the one you are in.

The spaces hand things to each other. Drag a recording, a result or a model from one space to another, or choose it in the menu of the thing:

| You take | And let go in | What happens |
| :-- | :-- | :-- |
| a model | Learn | You play with it |
| a model | Work | The tools study it |
| a model | Build | Its equations open |
| a recording | Work | You choose a question for it |
| a program or a canvas | Build | It opens, ready to change |
| a tool or its result | Learn | The project opens in which you build what is behind it |

Inside Build every page opens in a tab. Drag a tab to the edge of the space and the two stand side by side, as many as you like.

`Ctrl K` finds any page, tool, model or file by name. `Ctrl Alt 1`, `2` and `3` go to the spaces. Next time you open the Studio, everything stands where you left it.

## The Station

The left side is text, the right side is what the text does. Change a number and the running cells change with it. Drag a number sideways to turn it like a knob.

Below the picture stand the equations as mathematicians write them, with the values they have at this moment. Point at a letter to see what it stands for.

`Write` and `Connect` at the top are two ways to the same thing: text, or blocks and wires.

## Which details are real

The activity, the numbers and the wiring are what the engine calculates. The shape of the brain comes from averaged scans of real people. The trees of the neurons are grown by a program with the statistics of real ones, so no single branch was ever measured. The branches on the page **Wiring** are the exception: those of the worm come from photographs of a real one.

Some details are only there to help the eye: the glow of a spike along an axon is slower than in life, small vesicles are larger than they should be, and the colours are chosen. The picture says so where it matters.

## Your files

The Studio reads and writes the folder you started it in. Programs are saved in `scripts/`, canvases in `flows/`, your own blocks, tools and readers in `blocks/`, `tools/` and `readers/`, results in `results/`. They are plain text files, and everything else in NeuroLab can use them.
