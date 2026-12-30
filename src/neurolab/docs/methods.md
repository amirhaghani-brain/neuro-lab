# Methods, sources and limits

What NeuroLab computes and where each method comes from, for your methods section and for your doubts.

## Simulation

| What | How |
| :-- | :-- |
| `lif` | Exact solution between spikes, so the time step does not matter for a constant input |
| `izhikevich`, `adex` | Small steps, with the moment of each spike found inside the step. `lab sim` repeats the run with a finer step |
| `hh` | Exponential Euler in alternating steps, as in NEURON. `lab sim` repeats the run with a finer step |
| Models from equations | Fourth-order Runge-Kutta, unless the file names another method |
| Neurons with branches | Cut into pieces, all solved together in each step with the implicit Euler method, as NEURON does by default (Hines and Carnevale 1997) |
| Networks | Fixed steps. Synapses decay exactly, delays are rounded to a step |
| Connectomes | The spiking model of Shiu and others 2024 in steps of 0.1 ms, or the graded one of Kunert and others 2014 |
| The brain | Jansen-Rit circuits with delays, in steps of 1 ms |
| fMRI | The balloon model of blood flow with the values of Friston and others (2003) |

`lab accuracy` compares all of this with exact solutions, published numbers, NEURON and NEST on your own computer. [How right is NeuroLab?](#accuracy) shows the results.

## Analysis

| Tool | Method | Source |
| :-- | :-- | :-- |
| Phase plane, bifurcation | Equilibria of the full model, eigenvalues of the numerical Jacobian, simulation up and down for firing | Izhikevich 2007, *Dynamical Systems in Neuroscience* |
| `analyze trains` | CV, LV, Fano factor, bursts | Shinomoto, Shima and Tanji 2003, Neural Computation 15:2823 |
| `analyze pairs` | Correlograms against a smooth prediction with a hollow window | Stark and Abeles 2009, J. Neurosci. Methods 179:90 |
| `analyze rhythm` | Averaged spectrum, a 1/f background fitted without the peaks | Donoghue and others 2020, Nature Neuroscience 23:1655 |
| Maps of the head | Spherical splines | Perrin and others 1989 |
| `analyze crowd` | Principal components against shuffled neurons | Cunningham and Yu 2014, Nature Neuroscience 17:1500 |
| `fit` | Least squares between spikes, then CMA-ES. Score on data kept back | Pozzorini and others 2015, PLoS Comput. Biol. 11:e1004275 |
| `sort` | Whitening, clusters of shapes, then template matching | Quiroga and others 2004; Hill and others 2011; Yger and others 2018, eLife 7:e34518 |
| `decode` for signals | Common spatial patterns with shrinkage, linear discriminant | Blankertz and others 2008 |
| `decode` for movement | Population vector, Wiener filter, Kalman filter | Georgopoulos and others 1986, Science 233:1416; Wu and others 2006 |
| `stim nerve` | Myelinated fibre with CRRSS nodes, a point electrode in uniform tissue | Sweeney, Mortimer and Durand 1987; McNeal 1976 |
| Safety of pulses | Charge and charge density | Shannon 1992; Cogan and others 2016, J. Neural Eng. 13:021001 |
| `stim loop` | Phase followed with the past only | Cagnan and others 2017, [Brain 140:132](https://www.bndu.ox.ac.uk/papers/stimulating-right-time-phase-specific-deep-brain-stimulation); Rosenblum and others 2021, [Scientific Reports 11:18037](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8433321/) |
| `brain lesion` | Permutation test over scans, with a limit for all regions together | Alstott and others 2009, [PLoS Comput. Biol.](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC2688028/); Aerts and others 2016, [Brain 139:3063](https://acuresearchbank.acu.edu.au/item/887yx/brain-networks-under-attack-robustness-properties-and-the-impact-of-lesions) |

Each report names the source of the method and the model it used.

## Units

| Quantity | Unit |
| :-- | :-- |
| Time | ms |
| Voltage | mV. Extracellular recordings and EEG: µV |
| Current | pA for whole cells, µA/cm² for models of a patch of membrane. The model says which |
| Conductance | nS, or mS/cm² |
| Rates | Spikes per second, written as Hz |

## What NeuroLab is not made for

| You need | Use |
| :-- | :-- |
| Dendrites with many kinds of channels, or calcium inside them | NEURON, Arbor |
| More than 30 million synapses | NEST, or Brian 2 on a graphics card |
| Probes with hundreds of channels | Kilosort, SpyKING CIRCUS |
| Cleaning and sources of EEG and MEG | MNE-Python, EEGLAB |
| The brain of one patient from their scans | The Virtual Brain |
| Following cycles and higher bifurcations | XPPAUT, MatCont |
| Medical decisions | Certified medical software, and a doctor |

`lab new` writes a first script for several of these, and `neurolab.save()` puts their results next to yours.
