# The dashboard

Type `lab` to open it. It has six pages, and everything on them is also a command.

[[image workbench.webp | The Workbench page of the dashboard: a list of tools on the left, and on the right the question a tool answers, its command and its result | The Workbench. Each tool stands under the question it answers, with a command that works as it is.]]

| Key | Page | What you do there |
| :-- | :-- | :-- |
| `h` | Home | See your last runs and pick a place to start |
| `l` | Live neuron | Turn the knobs of a running neuron, and touch it with the space bar |
| `w` | Workbench | Use any tool: read the question, press Enter, read the answer |
| `r` | Runs | Look at saved runs, compare them, check them, repeat them |
| `f` | Files | Open recordings and scripts |
| `c` | Checks | See what is installed, and test the engine against theory |

`o` opens [the Studio](#studio), which stops again when you leave the dashboard. `d` opens this documentation, `b` opens the 3D brain, and `?` lists all keys.

## The Workbench

This is the place to try something you have not used before.

1. Choose a tool with the arrow keys. The right side says what it answers and how much you need to know first.
2. Press `Enter`. The command runs as it stands. If it needs open data, `g` fetches it.
3. Press `e`, change the command, and press `Enter` again. `n` shows the next example.
4. Press `d` to read about the tool here.

Results land on the Runs page, where `Enter` opens the interactive report.

## The live neuron

A neuron runs while you watch. `m` changes the model and `p` its preset. Your own neurons from `models/` are in the round too. Up and down choose a knob, left and right turn it. The small plot next to the voltage shows the voltage against the slow variable. [Lesson 3](#lesson-3) explains why that plot matters.

Press `s` when you see something worth keeping.

## With an AI assistant

`lab mcp` lets an assistant such as Claude use the same tools: it can simulate, open recordings, fit, sort, decode and stimulate. Each answer it gives names the command that repeats it, so you can check. See `lab mcp --help` for how to connect it. It can also be your [tutor](#learning) in the projects.
