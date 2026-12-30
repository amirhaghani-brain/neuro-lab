import numpy as np

import neurolab as nl


def tool(recording="practice/arm", fewest: int = 20):
    """How irregular is each neuron?

    Divides the spread of the pauses between spikes by their mean. A clock
    gives 0. Spikes that come by chance give about 1.

    fewest: Leave out neurons with fewer spikes than this
    Source: Softky and Koch 1993, J Neurosci 13:334-350
    """
    names, spread = [], []
    for unit in range(recording.units):
        pauses = np.diff(recording.train(unit))           # ms between one spike and the next
        if len(pauses) + 1 >= fewest:
            names.append(recording.label(unit))
            spread.append(np.std(pauses) / np.mean(pauses))
    if not names:
        return f"No neuron has {fewest} spikes or more."

    nl.plot(np.arange(1, len(spread) + 1), np.sort(spread), title="Every neuron, from regular to irregular",
            x="Neuron", y="Spread of its pauses / mean")

    middle = np.median(spread)
    return (f"{len(names)} neurons. The middle one has {middle:.2f}, where 0 is a clock and 1 is chance.",
            {"Neurons": len(names), "Middle": middle, "Most regular": min(spread), "Most irregular": max(spread)},
            {"Neuron": names, "Spread / mean": spread})
