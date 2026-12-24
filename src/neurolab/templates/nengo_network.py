#!/usr/bin/env python3
"""Numbers carried by spikes, in Nengo: one group of neurons holds (x, y), the next one computes their squares.

Run it here, or press g in the NeuroLab dashboard to open it in Nengo GUI.
"""

import nengo
import numpy as np

model = nengo.Network(label="Squares", seed=1)

with model:
    stimulus = nengo.Node(lambda t: [np.sin(np.pi * t), np.cos(np.pi * t)])

    # 200 spiking neurons each, together standing for a point in the plane.
    a = nengo.Ensemble(n_neurons=200, dimensions=2, radius=1.5, label="point")
    b = nengo.Ensemble(n_neurons=200, dimensions=2, radius=1.5, label="squares")

    nengo.Connection(stimulus, a)
    # Nengo finds the synapses that make `b` receive the squares of what `a` holds.
    nengo.Connection(a, b, function=lambda point: point ** 2)

    sent = nengo.Probe(stimulus)
    squares = nengo.Probe(b, synapse=0.03)
    spikes = nengo.Probe(a.neurons)

if __name__ == "__main__":  # Nengo GUI runs the model by itself
    import neurolab

    with nengo.Simulator(model) as sim:
        sim.run(2.0)

    settled = sim.trange() > 0.3
    error = np.sqrt(np.mean((sim.data[squares] - sim.data[sent] ** 2)[settled] ** 2))
    print(f"Typical error of the computed squares: {error:.3f} (the squares go from 0 to 1)")

    # Keep it: `lab show last --report` opens it, `lab results` lists it.
    print(f"Saved in {neurolab.save(sim, spikes, title='Population code (Nengo)').folder}")
