# The canvas: blocks and wires

On the canvas you build with blocks. Each block does one thing: it holds data, applies an equation, runs a network of neurons, learns, or draws a picture. A wire carries what one block gives to the next.

Open it in the Studio with **Station**, then **Connect**. Or run a canvas from the terminal:

```sh
lab flow                                   # the examples, and your own
lab flow digits                            # ten networks read handwritten numbers
lab flow translate --set b1.rate=20        # with a setting changed
```

## The example to start with

`digits` answers one question: which number is in the picture?

Ten networks look at it. Each one knows a single number. The first finds zeros and nothing else, the next finds ones. Each says how sure it is, and the block at the end takes the surest answer.

They learned from 3,823 numbers that 30 people wrote by hand. The exam is 1,797 numbers from 13 **other** people. On those, the ten together are right 96.4% of the time.

Draw a number of your own and see which network lights up. Then delete one of the networks and draw its number again.

## Building

- **Add a block:** pull it from the list on the left, or double-click on empty ground and choose.
- **Join two blocks:** pull a wire from the right edge of one to the left edge of another. Only ends that fit light up. Let go on empty ground, and a list shows the blocks that would fit there.
- **Change a block:** press it. Its settings open on the right, with its result under them.
- **Look inside:** neurons and networks can be seen in 3D while they fire.
- **Undo:** `Ctrl Z`. Copy, paste and `Ctrl D` (a second one) work as you know them, and `Ctrl S` saves.

Only what changed is calculated again, and everything that depends on it.

## What travels through a wire

| Kind | What it is |
| :-- | :-- |
| Signal | Numbers over time, in one or more channels |
| Spikes | The times at which each neuron fired |
| Table | Rows and columns |
| Examples | Many cases with their right answer, to learn from |
| Answers | What a trained network says about each case |

Where the kind does not fit, a small block in between translates. **Firing rate** turns spikes into a signal, and **Synapse** turns them into a current. If you join such ends anyway, the canvas offers the block that is missing.

A wire into neurons has settings of its own: how strong it is, how long it takes, and whether it excites or holds back.

## Blocks of your own

There are three ways to make one.

1. **Write it in [Neuro](#neuro).** An Equation block takes your maths. Letters that you do not define become its inputs. A value with a `?` is found from data: give the block a measurement to match, and it searches.
2. **Write it in Python.** A Script block holds a function called `block`. Its arguments become inputs.
3. **Fold several blocks into one.** Select them and press `Ctrl G`. **Keep it as your block** saves it to your list, ready for every canvas.

## Networks that learn

Give **Network that learns** examples from any data: pictures in folders, a table, or recordings that were cut into pieces. Choose what it should do:

- **Find one kind:** yes or no. This is how each of the ten digit networks learns.
- **Tell all kinds apart:** one answer out of many.
- **Predict a number.**

Its text is a network in Neuro. Start with the one that is there, and change it: more hidden cells, another bend, spiking neurons.

Part of the examples is always set aside. The network never learns from them, and only the result on them is reported. When people or animals can be told apart, set aside whole persons, not single pictures: otherwise the exam contains handwriting the network has seen before.

### Try it with your own table

1. Drop a CSV file on the canvas. It becomes a **Table** block. The first line of the file names the columns, and one of them holds the answer.
2. Press **Examples from a table** in the list on the left. It joins itself to the table and guesses which column is the answer. The block says which one it took, and you can name another.
3. Press **Network that learns**. It trains at once and says how much it got right in the exam.

A folder of pictures works the same way: put one folder inside for each kind, and use **Your pictures**.

## Neurons in a circle

If wires between neurons lead back to where they started, NeuroLab runs all of them together as one network, step by step. It says so on the block. Two groups that push and hold each other are enough for a rhythm: see `lab flow rhythm`.

## Canvases from other people

A canvas file can hold Python. When you open one you did not make, its scripts wait. You see the text and press **Run it** if you trust it. In the terminal the same step is `--scripts`. All other blocks can only calculate.

## From Python

```python
import neurolab as nl

flow = nl.Flow(time=1000)
wave = flow.add("wave", size=2, base=2, rate=4)
cell = flow.add("neuron")
flow.join(wave, cell)
done = flow.run()
print(done[cell].say)
flow.save("flows/mine")          # opens on the canvas too
```

`nl.Flow().kinds()` lists every kind of block with its settings.

## All blocks

[[blocks]]

## What it leaves out

The canvas is for understanding and for small to medium data. Learning runs on the processor, one block after the other, with up to 3 million weights. For large image networks use a library made for that, such as PyTorch.
