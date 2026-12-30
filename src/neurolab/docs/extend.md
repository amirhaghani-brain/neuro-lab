# Extend NeuroLab

NeuroLab cannot know every question or every file. So it leaves the door open: you write a small Python file, and it becomes a tool, a reader or a block that works like all others. When it works, one file takes it to somebody else.

| You want | You write | Start with |
| :-- | :-- | :-- |
| A new kind of neuron | Equations, in [Neuro](#neuro) or a [model file](#own-models) | `lab new cell my-cell` |
| An answer that no tool gives | A **tool** | `lab new tool my-tool` |
| To open a file that NeuroLab does not know | A **reader** | `lab new reader my-amplifier` |
| A new step on [the canvas](#canvas) | A **block** | `lab new block my-block` |
| To share any of these | A **pack** | `lab pack make my-lab` |

In the [Studio](#studio), the page **Extend** does the same with buttons. It opens the file in the Station. Press **Run** there, and the report of your tool stands beside its text.

## A tool of your own

```sh
lab new tool irregular
lab tool irregular
```

The first line writes `tools/irregular.py`, a tool that works as it stands. The second runs it. It asks how irregularly each neuron fires, and this is its chart:

[[figure extend-tool | What the tool gives for the practice recording of 40 neurons in the arm area. The value is the spread of the pauses between spikes, divided by their mean. A clock has 0. Spikes that come by chance have about 1.]]

A tool is a file in `tools/` with a function called `tool`:

```python
import numpy as np


def tool(recording="practice/arm", longest: float = 2):
    """How many pauses are very short?

    A neuron cannot fire again at once. Many short pauses
    are a sign that two neurons were counted as one.

    longest: What counts as short, in ms
    Source: Hill and others 2011, J Neurosci 31:8699-8705
    """
    pauses = [np.diff(train) for train in recording.trains()]
    pauses = np.concatenate(pauses)
    share = 100 * np.mean(pauses < longest)
    return (f"{share:.1f}% of all pauses are short.",
            {"Pauses": len(pauses), "Short": (share, "%")})
```

NeuroLab reads three things from it, without running it:

- **The text at the top.** Its first line is the question. The lines after it explain the tool.
- **The inputs.** An input whose name begins with `recording` is opened for you: a file, a saved run, `last`, or practice data. All others become settings, here `--longest 3`. Write `float`, `int`, `bool`, `str`, or `Literal["mean", "median"]` for a choice.
- **Lines such as `longest: …`** explain one input. A line `Source: …` says where the method comes from. It stands in every report.

What the function gives back becomes the answer:

| You return | You get |
| :-- | :-- |
| A sentence | The headline of the report |
| `{"Short": (4.2, "%")}` | A number with its unit, large |
| `{"Neuron": [1, 2], "Rate": [3.1, 8.0]}` | A table |
| A recording, such as from `nl.simulate` | The same page as every simulation |
| Several of these, with commas between | All of them |

Charts come from `nl.plot(x, y, title="…")`, and what you `print` is kept as well. The result goes into `results/` like any other: open it, compare it, repeat it.

```sh
lab tool                             # list yours
lab tool irregular --help            # its settings
lab tool irregular practice/tetrode --fewest 5
```

## A reader of your own

A laboratory often has files that only its own programs can open. A reader is a file in `readers/` that says which files it opens, and how:

```python
import numpy as np

endings = [".amp"]


def read(path):
    """Two bytes for each sample, 20,000 a second."""
    steps = np.fromfile(path, dtype="<i2")
    return {"rate": 20000, "voltage_uv": steps * 0.195}
```

From then on `lab open`, `lab sort`, `lab fit`, the canvas and all other tools open `.amp` files. Return a dictionary of arrays with one of these:

- `rate`, the samples in a second, or an array `time_ms`.
- Signals under names that end in their unit, such as `voltage_mv`, `voltage_uv` or `current_pa`.
- For spike times, return `nl.recording(times, neurons)` instead: two arrays, the times in ms and the number of the neuron.

Look at the first result with care. A wrong factor or a wrong rate gives a curve that looks right and is not.

## A block of your own

```python
def block(signal, spikes=None):
    """Makes a signal louder."""
    return signal * 2
```

Every argument is an input on the left of the block, and `return a, b` gives two outputs on its right. It appears on the canvas under **Yours**. A block can also be made without Python: select several blocks, press `Ctrl G`, and keep them as one.

## Packs

A pack is one file that holds what you made: models, tools, readers, blocks, canvases and connectomes.

```sh
lab pack make my-lab --about "Tools of our laboratory" --licence MIT
```

This puts everything of yours into `my-lab.neuropack`. Name files after `my-lab` to take only those. NeuroLab tells you when a file names a folder of your computer. Recordings go in only if you name them, because they may hold what others should not see.

Whoever gets the file looks at it first, and then adds it:

```sh
lab pack look my-lab.neuropack
lab pack look my-lab.neuropack tools/irregular.py
lab pack add my-lab.neuropack
lab pack remove my-lab
```

The pack lies in `packs/my-lab` of the project. Everything in it keeps its name, with the pack in front: `lab sim my-lab/fast`. So two packs never get into each other's way, and yours always come first.

A Python package can bring a pack too. It keeps the folder with `pack.toml` inside itself and names it in its `pyproject.toml`:

```toml
[project.entry-points."neurolab.packs"]
my-lab = "my_lab_package.pack"
```

## Whom you let in

Models, canvases without Python, and connectomes can only calculate. **Python can do whatever you can do on your computer**: read your files, change them, send them away. So NeuroLab asks before it runs Python that you did not write here.

- `lab pack add` leaves Python files out, and canvases that hold Python as well. It says which ones. Read them, and add the pack again with `--programs` if you trust whoever made it.
- A reader runs by itself when a file is opened. One that came with somebody's folder does not run until you allow it once: `lab open cell.amp --reader readers/our-amp.py`.
- On the canvas, blocks with Python from elsewhere wait until you press **Run it**.
- A tool runs only when you call it.

What you allowed is written in `~/.config/neurolab/trusted.json`, outside of every project, so that a project cannot allow itself.
