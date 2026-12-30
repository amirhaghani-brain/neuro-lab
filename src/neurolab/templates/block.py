import numpy as np


def block(signal, spikes=None):
    """Makes a signal louder, and counts the spikes beside it."""
    louder = signal * 2
    count = 0 if spikes is None else len(spikes)
    print("Largest value:", np.max(louder), "and", count, "spikes")       # shown on the block
    return louder
