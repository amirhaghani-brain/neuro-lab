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

The spike runs down the axon and the camera flies along to the next question. A click or a key shortens the flight. At the end you see your network from above: one cell, "you", and the three branches that will grow out of it.

| Question | What your answer changes |
| :-- | :-- |
| **How well do you know neuroscience?** | How often a new word is explained, which settings are open, and which program the Station begins with |
| **What do you want to do first?** | The space you start in |
| **How should it look?** | Dark, light or like your computer, and the size of the text |

Where the browser has no 3D, or your computer asks for less motion, the same questions come without the flights.

You can skip the questions. **You**, the last button at the top, holds your answers, and you can change each of them at any time. They stay on your computer, and they never lock anything.

## Three spaces

The Studio has three spaces, one for each way to use it. Each shows only what belongs there.

| Space | What it is for | Pages |
| :-- | :-- | :-- |
| **Learn** | Understand it. A path of small projects, one step at a time | **Path**, **Projects**, **Network**, **Models**, **Brain** |
| **Work** | Ask your data. One recording on the desk, and the questions you can ask it | **Desk**, **Tools**, **Results**, **History** |
| **Build** | Make your own: equations, scripts, networks from blocks, tools | **Start**, **Station**, **Canvas**, **Models**, **Brain**, **Wiring**, **Extend** |

What each page does:

| Page | What you do there |
| :-- | :-- |
| **Projects** | Small projects. You guess, you try, you write the equation yourself, and you see what it means. Their questions come back after a week. [How the projects teach](#learning) |
| **Network** | Everything you finished, as neurons that are joined. [More](#studio-your-network) |
| **Station** | Write [Neuro](#neuro) or Python and watch it come alive |
| **Canvas** | Connect blocks on [the canvas](#canvas) |
| **Models** | Every neuron and network that is ready to use, alive, with its knobs |
| **Brain** | 76 regions with their activity. A script can change it while it runs |
| **Wiring** | Every neuron of a worm or a fly in 3D, and who is joined to whom. Drive some and see who answers. [More](#connectomes) |
| **Tools** | All tools of NeuroLab as forms, each under the question it answers |
| **Results** | Everything you kept, with its report and the command that repeats it |
| **History** | How a result was made, back to the recording. [More](#studio-how-a-result-was-made) |
| **Extend** | Tools, file readers and blocks of your own, and packs from other people. [More](#extend) |

The guide you are reading opens in every space.

## Your network

In Learn, every project you finish grows a neuron. It counts when you solved every task of the project yourself. The next time you open **Path**, you see it grow: the axon runs ahead, the cell opens and fires, and the next one begins.

The thick axon is the path from one project to the next. A thin one joins two finished projects that share an idea, such as the squid axon and the electrode that wakes a nerve.

The page **Network** shows all of it: the projects, your recordings with the answers they gave, and the models and canvases you made. Each neuron leads back to what it stands for. Turn it with the mouse or a finger. The arrow keys go from neuron to neuron, `Enter` opens one, and **As a list** shows the same as text.

Nothing in it is a score. It is drawn from what is in your folder and from the projects you finished, and it stays on your computer.

## The desk

**Desk**, the start of Work, holds one recording. You see its signal with every channel, and under it the questions you can ask, each with the answer you already have.

- Drag over the signal to move through it. `+` and `-`, or the mouse wheel with `Shift`, bring you closer or further away. `Shift` with the up and down arrows makes the traces taller or flatter.
- Click the name of a channel to see it alone.
- **How it was made**, under an answer, leads to its history.

NeuroLab does not look for spikes in a recording with fewer than 2,000 samples per second, because they would be too coarse to trust. The desk says so, and it also says when a file has missing values or rounded times. A file whose clock has a break is not opened, because every rate from it would be wrong.

## How a result was made

**History** draws the way from a recording to a result as one still picture. The recording stands at the left. Every step that came from it follows, with the question over the line and the answer under it. The way to the step you chose is teal.

Beside the picture stands what the step was made with: the command, every setting that was not the usual one, the version of NeuroLab and the checks. **Run it again** repeats the step, and **With other settings** opens its form with the values it had.

A result also keeps a fingerprint of each file it was made from (SHA-256). So the page can say whether the recording is still exactly the same, has changed, or is gone. Results from before 0.5.1 have no fingerprint, and the page says that too.

**Save the steps** writes all of it as a shell script into `exports/`. It checks the fingerprints first and then makes every result again. In a terminal, `lab export last how.sh` does the same for one result.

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
