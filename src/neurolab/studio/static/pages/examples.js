// The programs that the Station offers to begin with.
"use strict";
(NL => {
  // -- things to start from --------------------------------------------------------------------------------------
  NL.examples = [
    { id: "leaky", name: "One leaky neuron", about: "One equation: a bucket that leaks, and fires when it is full", text: `# A neuron in one equation. Pull a number and watch.
neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 12 ms
  fire when v > -50, then v = rest, pause 2 ms

cell A
push A with 1.8
` },
    { id: "pair", name: "Two neurons, joined", about: "A excites B: an axon grows between them", text: `neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 12 ms
  fire when v > -50, then v = rest, pause 2 ms

cell A, B
A -> B  strength 5 mV delay 3 ms
push A with 2.1
push B with 1.2
` },
    { id: "tired", name: "A neuron that tires", about: "A second equation: every spike makes the next one harder", text: `# The second equation is a slow brake.
neuron tired
  v' = (rest - v + R*(I - w)) / tau
  w' = -w / slow
  rest = -65 mV, R = 10, tau = 10 ms, slow = 120 ms
  fire when v > -50, then v = rest, w += 0.25, pause 2 ms
  shape pyramidal

cell A
push A with 3
` },
    { id: "hh", name: "A spike from its channels", about: "Hodgkin and Huxley, 1952: sodium and potassium gates make the spike", text: `# Hodgkin and Huxley, 1952. Nobody tells it to fire:
# the spike comes out of the gates m, h and n.
neuron squid
  v' = (I - Na - K - leak) / C
  Na = gNa*m^3*h*(v - 50)
  K = gK*n^4*(v + 77)
  leak = 0.3*(v + 54.4)
  m' = a_m*(1 - m) - b_m*m
  h' = a_h*(1 - h) - b_h*h
  n' = a_n*(1 - n) - b_n*n
  a_m = 1/exprel(-(v + 40)/10)
  b_m = 4*exp(-(v + 65)/18)
  a_h = 0.07*exp(-(v + 65)/20)
  b_h = 1/(1 + exp(-(v + 35)/10))
  a_n = 0.1/exprel(-(v + 55)/10)
  b_n = 0.125*exp(-(v + 65)/80)
  gNa = 120 mS/cm2, gK = 36 mS/cm2, C = 1 uF/cm2
  fire when v > 0
  shape pyramidal

cell A
push A with 8
` },
    { id: "izh", name: "Izhikevich, four numbers", about: "Change a, b, c, d and get nearly every firing pattern", text: `# Izhikevich, 2003. Try c = -50 and d = 2 for bursts.
neuron rich
  v' = 0.04*v^2 + 5*v + 140 - u + I
  u' = a*(b*v - u)
  a = 0.02, b = 0.2, c = -65, d = 8
  fire when v > 30, then v = c, u += d
  start v = -65, u = -13

cell A
push A with 10
` },
    { id: "duel", name: "Two that take turns", about: "Each calms the other, and gets tired: a rhythm for walking", text: `# A half-centre: the smallest circuit that makes a rhythm.
neuron tired
  v' = (rest - v + R*(I - w)) / tau
  w' = -w / slow
  rest = -65 mV, R = 10, tau = 10 ms, slow = 500 ms
  fire when v > -50, then v = rest, w += 0.15, pause 2 ms

cell Left, Right
Left <-> Right  strength -2 fade 20 ms
push Left with 3
push Right with 3 from 60 ms
` },
    { id: "gamma", name: "A rhythm from two groups", about: "80 excite, 20 calm them: together they beat like cortex does", text: `# Excite, calm, recover, again: a gamma rhythm.
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms
neuron quick
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = -60, pause 1 ms

cell leaky E[80] with rest = -65 ± 1
cell quick I[20]
E -> I  strength 0.55 mV chance 50%
I -| E  strength 1.4 mV chance 60% delay 2 ms
rain on E at 2400 Hz strength 0.5 mV
rain on I at 1200 Hz strength 0.5 mV
` },
    { id: "wave", name: "A wave on a ring", about: "Neighbours excite each other, and activity travels round", text: `neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = -70, pause 28 ms

cell leaky N[120]
N -> N  strength 9 mV near 0.02 delay 2 ms
push N with 40 from 5 to 9 ms part 0% to 4%
rain on N at 30 Hz strength 2 mV
` },
    { id: "learn", name: "Synapses that learn", about: "Inputs that arrive just before a spike grow stronger", text: `# Spike timing: what helped to fire is kept.
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 15 ms
  fire when v > -52, then v = -65, pause 3 ms

cell leaky A
source S[40] at 14 Hz
S -> A  strength 1.1 mV learns
` },
    { id: "py-cell", lang: "python", name: "A whole neuron, and an electrode", about: "Python: a pyramidal cell with 960 pieces of membrane", text: `# A neuron with all its branches. Every piece of membrane is computed.
import neurolab as nl

cell = nl.Cell("pyramidal")

# 0.9 nA through a pipette, and an electrode 60 um away that listens
cell.inject(0.9, at="soma", start=5, stop=60)
cell.listen([60, 0, 0])
result = cell.run(70)

print(result)
` },
    { id: "py-dendrite", lang: "python", name: "Synapses on a dendrite", about: "Python: does it matter where an input arrives?", text: `import neurolab as nl

near = nl.Cell("pyramidal", seed=2)
near.synapse(at="basal 60", times=[10], weight=6)
a = near.run(45)

far = nl.Cell("pyramidal", seed=2)
far.synapse(at="apical 600", times=[10], weight=6)
b = far.run(45)

t = a.trace("voltage").times
nl.plot((t, a.trace("voltage").data[0]), (t, b.trace("voltage").data[0]),
        names=["input near the cell body", "input far out"], x="ms", y="mV",
        title="The same synapse at two places")
` },
    { id: "py-brain", lang: "python", name: "A brain with a rule of your own", about: "Python: stimulate, listen, and react, while it runs", text: `# The whole brain, with a rule that you wrote.
import neurolab as nl

brain = nl.Brain("rest")

@brain.at(800)
def flash():
    brain.poke("occipital", 250)
    brain.say("A flash reaches the back of the brain")

@brain.every(50)
def calm_down():
    # too active? hold it back
    if brain["thalamus left"].rate > 6:
        brain["thalamus left"].drive = 0.6
    else:
        brain["thalamus left"].drive = 1.0

brain.run(3000)
` },
  ];
})(globalThis.NL || (globalThis.NL = {}));
