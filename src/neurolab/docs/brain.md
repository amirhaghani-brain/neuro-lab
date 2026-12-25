# The brain

From a sketch that runs without any data to a brain built from the wiring of real people, tested against scans, opened up and damaged.

## Two brains

**The living brain** needs nothing. Its anatomy is real, and its wiring is a sketch from textbook facts. Use it to explore.

```sh
lab brain                             # in 3D, in your browser
lab sim brain alert                   # numbers and plots instead
lab sim brain --poke "left precentral@1000-1200" --overexcite "left hippocampus"
```

**The measured brain** uses open data. Use it when the wiring matters.

```sh
lab brain build                       # fetches what is missing, first
```

## The model

Each of the 76 regions is the circuit of Jansen and Rit: three groups of neurons that excite and inhibit each other, described by their average activity and not neuron by neuron. By itself such a circuit makes a rhythm of about ten waves a second, as the cortex does at rest. The regions are joined by links with strengths and delays. A signal that has further to go arrives later.

| Setting | What it changes |
| :-- | :-- |
| `coupling` | How strongly regions listen to each other |
| `tempo` | The speed of every circuit |
| `speed` | How fast signals travel between regions |
| `noise`, `drive` | The input from everything that is not in the model |

`lab models brain` lists all of them with their usual ranges.

The circuit's own numbers are those of Jansen and Rit. How strongly the regions are coupled at rest, how much noise they get and the extra drive at the back of the head were **chosen by hand**, so that the brain idles with a rhythm at the back. They are not measurements.

## Recipes

A recipe says which measurements go in and what to compare the result with.

```sh
lab new brain mine                    # writes models/mine.toml, with comments
lab brain build mine
```

```toml models/mine.toml
name = "My brain"

[wiring]
from = "hcp"          # or "sketch", or a file with 76 x 76 numbers
scale = "root"        # how the number of paths becomes a strength
bridge = 0.6          # adds links between mirror images, which MRI often misses

[state]
preset = "rest"
coupling = 75

[compare]
function = "hcp"      # functional MRI
rhythm = "eeg-rest"   # brain waves, or your own EEG file
minutes = 8
```

**With data of your own.** `from` and `function` take a table of 76 by 76 numbers in the order of the regions, which `lab models brain` shows. `rhythm` takes an EEG file recorded with closed eyes. This is how you would build the brain of one person.

## Read the result of `build`

[[figure brain-match | Three brains against functional MRI.]]

- **Match with fMRI** is a correlation over all pairs of cortical regions. It asks whether pairs that move together in people also do so in the model.
- **The wiring alone** is the number to beat. If the simulation is not better than that, the dynamics add nothing.
- **Rhythm at the back of the head** is set to that of the person. It is an input, not a success.

The report also shows where the model fails. It is good at neighbours and at links inside one half. It is poor at links between the halves, and `bridge` repairs only a part of that.

Two things to know before you compare this number with one from a paper. The fMRI table comes from the ENIGMA Toolbox, which set negative correlations to zero, so the model is never asked about regions that move against each other. And a brain cut into 76 pieces is easier or harder to match than one cut into 400. Only compare numbers that used the same scans and the same regions.

## Make it better

```sh
lab brain tune mine --write           # try 20 settings, keep the best
lab brain learn mine                  # let the strengths of links learn from fMRI
```

Both keep half of the region pairs out of the search and report the score on those. `learn` writes a new wiring file and leaves the old one alone. Its strengths explain the fMRI in this model. They are not measurements of synapses.

## Look inside: `zoom`

```sh
lab brain zoom "right superior parietal"
lab brain zoom "left insula" --exciting 800 --inhibiting 200 -t 6s
```

[[figure zoom | A region rebuilt from 500 neurons. Each one has the threshold, resistance, speed and gain of a living human cell.]]

The neurons are copies of cells from the Allen Institute's collection. In December 2026 it listed 413 human cells, and 389 of them had every measurement that NeuroLab needs. Of these, 321 come from the temporal lobe and 79 are inhibiting, so a region elsewhere borrows most of its neurons from the temporal lobe. The rest of the brain drives them. What is assumed: who is connected to whom inside the region. Only small samples of that have been measured in people.

## Damage: `lesion`

```sh
lab brain lesion "right superior frontal"
lab brain lesion "left insula" "left superior temporal" --repeats 10
```

It scans both brains several times and mixes the scans up in every possible way to find out what chance alone would do. The answer has two levels: whether the pattern of the whole brain changed, and which regions stand out.

If nothing stands out, it means that nothing was *shown*, not that nothing happened. More repeats find smaller effects.

## What is left out

- The wiring has no direction, and it is an average of many people. A tract that MRI misses is missing here.
- Every region is the same circuit. In life, the cortex that sees and the cortex that plans are built differently.
- There are no chemicals such as dopamine, no learning, and no body.
- 76 regions are coarse. Rhythms that travel within a region cannot appear.

This is a model of an average brain. It must not be used for decisions about a person.

## Papers

The method follows work that is easy to find and worth reading: Honey and others (2009, [PNAS](https://pubmed.ncbi.nlm.nih.gov/19188601/)) on how structure predicts function, Deco and others (2013, [Journal of Neuroscience](https://pmc.ncbi.nlm.nih.gov/articles/PMC3718368)) on brains near the edge of a change, Alstott and others (2009, [PLoS Computational Biology](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC2688028/)) on lesions, and the software The Virtual Brain, which goes further than NeuroLab and can use the scans of one person.
