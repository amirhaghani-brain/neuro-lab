"""Every tool in NeuroLab, with the question it answers.

One list, used by the Tools page of the dashboard and by the documentation. The first command of
a tool runs as it stands, so a person can press Enter first and change things after that.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

LEVELS = {"start": "good to start with", "deeper": "worth reading about first", "expert": "for when you know what you are looking for"}


@dataclass(frozen=True)
class Tool:
    id: str
    name: str
    group: str
    question: str                 # what a person wants to know
    about: str                    # what it does, and what to look at in the answer
    commands: Tuple[str, ...]     # the first one works as it is
    level: str = "start"
    needs: str = ""               # an open data set
    guide: str = ""               # the page of the documentation


TOOLS: Tuple[Tool, ...] = (
    Tool("neuron", "One neuron", "Simulate", "What does this kind of neuron do?",
         "Simulates one neuron and names its firing pattern. It repeats the run with a finer time step, so you know the answer is not an accident of the calculation.",
         ("lab sim izhikevich chattering", "lab sim adex bursting -p I=600", "lab sim morris-lecar", "lab sim hh --stimulus ramp"), guide="neurons"),
    Tool("sweep", "One neuron, many inputs", "Simulate", "How does the firing rate grow with the input?",
         "Runs the same neuron at many values of one parameter and draws the rate against it.", ("lab sim adex --sweep I=0:1000:21", "lab sim hh --sweep I=0:40:21"), guide="neurons"),
    Tool("network", "A network", "Simulate", "What happens when thousands of neurons talk to each other?",
         "Networks are text files that you can read, copy and change. Each example shows one idea: balance, a rhythm, a decision, a memory.",
         ("lab sim gamma", "lab sim balance", "lab sim decision", "lab sim beta"), "deeper", guide="networks"),
    Tool("own", "A model of your own", "Simulate", "Can I test my own idea?",
         "Writes a text file with working equations in models/. Change it in any editor. It then works in every tool, by its name.",
         ("lab new cell my-cell --from adex", "lab new network my-net --from gamma"), "deeper", guide="own-models"),
    Tool("phase", "Phase plane", "Understand a model", "Why does this neuron fire, or rest?",
         "Draws the two variables of a neuron against each other. Where the two curves cross, the neuron can stay. Whether it does depends on the kind of crossing.",
         ("lab phase morris-lecar", "lab phase morris-lecar --explore", "lab phase fitzhugh-nagumo"), "expert", guide="dynamics"),
    Tool("bifurcation", "Bifurcations", "Understand a model", "At which input does the behaviour change for good?",
         "Follows every resting state while one parameter moves, and marks where it appears, vanishes or loses its hold.",
         ("lab bifurcation morris-lecar", "lab bifurcation hh --along I=0:180"), "expert", guide="dynamics"),
    Tool("map", "A map of two parameters", "Understand a model", "Where in the space of settings do I find this behaviour?",
         "Simulates every combination of two parameters and colours each by what the neuron or network does.",
         ("lab map izhikevich --x I=0:40 --y d=0:12 --measure pattern", "lab map adex --x I=0:1000 --y b=0:200"), "deeper", guide="dynamics"),
    Tool("sensitivity", "What matters", "Understand a model", "Which of these parameters do I have to know well?",
         "Moves every parameter a little and ranks them by how much the firing changes.", ("lab sensitivity adex", "lab sensitivity hh --change 0.05"), "deeper", guide="dynamics"),
    Tool("open", "Open a recording", "Recordings", "What is in this file?",
         "Reads the file, finds spikes, measures them and looks for trouble such as clipping, drift or mixed units. It says what it had to guess.",
         ("lab open human-neuron/noise", "lab open practice/links", "lab open YOUR-FILE"), needs="human-neuron", guide="recordings"),
    Tool("cell", "Properties of a neuron", "Recordings", "What kind of cell did I record?",
         "From steps of current: resting voltage, resistance, time constant, the weakest current that makes it fire, the gain, and the shape of a spike.",
         ("lab analyze cell human-neuron", "lab analyze cell YOUR-FILE"), "deeper", "human-neuron", "recordings"),
    Tool("trains", "Regularity of spikes", "Recordings", "How regularly do these neurons fire?",
         "Irregularity, bursts, rhythm and refractory period of every neuron, and how much the count varies.", ("lab analyze trains practice/arm", "lab analyze trains last"), "deeper", guide="recordings"),
    Tool("pairs", "Links between neurons", "Recordings", "Which neuron drives which?",
         "Compares every pair at millisecond scale, takes out what the whole population does together, and lists the links that chance does not explain.",
         ("lab analyze pairs practice/links", "lab analyze pairs last"), "expert", guide="recordings"),
    Tool("rhythm", "Rhythms", "Recordings", "Is there a rhythm, how strong, and where on the head?",
         "Separates a true rhythm from the noise that every brain signal carries, and draws where it is.",
         ("lab analyze rhythm eeg-rest --against eeg-rest/eyes-open", "lab analyze rhythm last"), "deeper", "eeg-rest", "recordings"),
    Tool("trigger", "What follows an event", "Recordings", "What does the brain do when this happens?",
         "Averages spikes or signals around events, with error bands, and shows how rhythms swell and fade around them.",
         ("lab analyze trigger eeg-hands -c C3 -c C4", "lab analyze trigger practice/arm"), "deeper", "eeg-hands", "recordings"),
    Tool("crowd", "The population as a whole", "Recordings", "What do all these neurons do together?",
         "Finds the few patterns that carry most of the activity, and draws the path the population takes through them.", ("lab analyze crowd practice/arm", "lab analyze crowd last"), "expert", guide="recordings"),
    Tool("fit", "Fit a model", "Recordings", "Which model neuron behaves like mine?",
         "Searches the parameters until the model fires when the recorded neuron did, then scores it on a part it has not seen and against how well the neuron repeats itself.",
         ("lab fit human-neuron/noise", "lab fit YOUR-FILE --model lif"), "deeper", "human-neuron", "fitting"),
    Tool("check", "Can I trust it?", "Recordings", "Is this result real?",
         "Repeats a simulation with a finer step and other random numbers. Looks for problems in a recording. For a fit, finds out which values the data really pin down.",
         ("lab check last",), guide="trust"),
    Tool("accuracy", "How right is NeuroLab?", "Understand a model", "Can I rely on the numbers?",
         "Calculates 74 known answers again on your computer: problems solved on paper, results printed in papers, and what NEURON and NEST say. Takes about a minute.",
         ("lab accuracy", "lab accuracy exact", "lab accuracy axon --report"), "deeper", guide="accuracy"),
    Tool("brain-build", "Build a living brain", "The brain", "What rhythm does a brain with this wiring make?",
         "Takes the measured wiring of real brains, tunes the model until its regions rise and fall together as in fMRI, and sets its rhythm to that of a real EEG.",
         ("lab brain build", "lab brain learn", "lab brain zoom \"right superior parietal\""), "deeper", "hcp eeg-rest human-cells", "brain"),
    Tool("lesion", "Take a region out", "The brain", "What happens to the rest when one region is lost?",
         "Scans a whole brain and a damaged one several times, and reports only changes that are larger than those from one scan to the next. Takes about a minute.",
         ("lab brain lesion \"right superior frontal\"", "lab brain lesion \"left thalamus\""), "deeper", "hcp", "brain"),
    Tool("brain-sim", "Poke, silence, cut", "The brain", "What does the whole brain do, second by second?",
         "Simulates 76 regions. Give one a push, switch one off, excite one too much, or cut the two halves apart.",
         ("lab sim brain", "lab sim brain --silence \"left thalamus\"", "lab sim brain --split"), guide="brain"),
    Tool("connectome", "Wiring of whole brains", "The brain", "Who is joined to whom, and what can the wiring alone explain?",
         "Opens the map of every neuron in a worm or in a fly. Search it, drive some neurons and see who answers, silence others, change it or grow your own.",
         ("lab connectome", "lab connectome run fly -d sugar-shiu=100 --watch MN9", "lab connectome show worm AVAL", "lab connectome grow small --rule ring"), "deeper", guide="connectomes"),
    Tool("nerve", "Excite a nerve fibre", "Neuroengineering", "How strong must the pulse be, and is it safe?",
         "One electrode beside one myelinated fibre: threshold, strength against duration, distance and thickness, the travelling spike, and the charge limit.",
         ("lab stim nerve", "lab stim nerve --shape biphasic --width 0.06 --area 6"), "deeper", guide="engineering"),
    Tool("pulse", "Excite a neuron", "Neuroengineering", "Which pulse costs the least?",
         "Strength against duration for any neuron model, with rheobase, chronaxie and the cheapest pulse.", ("lab stim cell hh", "lab stim cell wang-buzsaki"), "deeper", guide="engineering"),
    Tool("loop", "Closed-loop stimulation", "Neuroengineering", "Can well-timed pulses calm a rhythm?",
         "A simulated device listens to a network and gives a pulse at one moment of each cycle. Every moment is tried, and compared with pulses at random. Takes about a minute.",
         ("lab stim loop beta",), "expert", guide="engineering"),
    Tool("sort", "Sort spikes", "Neuroengineering", "Which spike came from which neuron?",
         "Takes the voltage on one or more wires apart into single neurons, and says for each whether it can be trusted.",
         ("lab sort practice/tetrode", "lab sort YOUR-FILE"), "expert", guide="engineering"),
    Tool("decode", "Decode a brain signal", "Neuroengineering", "Can a machine tell what the person meant to do?",
         "Learns to tell events apart from brain waves or spikes, or follows a movement. Scored only on data it has not seen, next to what luck gives.",
         ("lab decode eeg-imagine", "lab decode practice/arm", "lab decode practice/arm --between left,right"), "expert", "eeg-imagine", "engineering"),
    Tool("compare", "Compare two results", "Keep and share", "What changed?", "Puts two runs, or a run and a recording, side by side.", ("lab compare 1 2",), guide="keeping"),
    Tool("repeat", "Repeat a run", "Keep and share", "Do I still get the same?", "Runs a saved simulation again and compares every number.", ("lab repeat last",), guide="keeping"),
    Tool("export", "Take it elsewhere", "Keep and share", "How do I get this out?",
         "Writes a vector figure, a table with every number, or the model as a program in Rust, C#, C, Julia, MATLAB and more, or for NEURON, NEST and Brian 2.",
         ("lab export last figure.svg", "lab export last numbers.csv", "lab export last model.rs", "lab export last model.py --to neuron"), guide="elsewhere"),
)

BY_ID: Dict[str, Tool] = {t.id: t for t in TOOLS}


def groups() -> List[Tuple[str, List[Tool]]]:
    out: Dict[str, List[Tool]] = {}
    for tool in TOOLS:
        out.setdefault(tool.group, []).append(tool)
    return list(out.items())
