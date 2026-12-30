#!/usr/bin/env python3
"""Spike-train statistics with Neo and Elephant.

    lab run neo_analysis.py                  made-up data: 40 trials of one neuron
    lab run neo_analysis.py cell1.abf        your own recording, one spike train per neuron
"""

import sys

import elephant.statistics as stats
import neo
import numpy as np
import quantities as pq

import neurolab

if len(sys.argv) > 1:
    recording = neurolab.open_recording(sys.argv[1])
    title = recording.name
    trains = [neo.SpikeTrain(t * pq.ms, t_stop=recording.duration * pq.ms) for t in recording.trains()]
else:
    # A neuron that fires 20 times a second, a little more regularly than pure chance.
    title, rng = "40 trials (Neo)", np.random.default_rng(1)
    trains = []
    for _ in range(40):
        times = np.cumsum(rng.gamma(shape=2.0, scale=25.0, size=200))
        trains.append(neo.SpikeTrain(times[times < 1000] * pq.ms, t_stop=1000 * pq.ms))

counts = [len(train) for train in trains]
rates = [stats.mean_firing_rate(train).rescale(pq.Hz).item() for train in trains]
intervals = np.concatenate([stats.isi(train).rescale(pq.ms).magnitude for train in trains if len(train) > 1])

print(f"Spike trains:  {len(trains)}, with {sum(counts)} spikes")
print(f"Firing rate:   {np.mean(rates):.1f} Hz")
print(f"Irregularity:  {stats.cv(intervals):.2f}  (CV of the intervals; 0 is a clock, 1 is chance)")
if len(trains) > 1:
    # The Fano factor compares trials with each other, so one spike train is not enough.
    print(f"Fano factor:   {stats.fanofactor(trains):.2f}  (how much the count varies between trains; 1 is chance)")

# Keep it: `lab show last --report` opens it, `lab results` lists it.
segment = neo.Segment(name=title)
segment.spiketrains.extend(trains)
print(f"Saved in {neurolab.save(segment, title=title).folder}")
