#!/usr/bin/env python3
"""A small cortical network in Brian 2: excitation and inhibition in balance.

800 excitatory and 200 inhibitory neurons, connected at random. Each neuron
fires irregularly although only the wiring is random, because its excitation and
its inhibition nearly cancel. Try g = 2 (weak inhibition) and compare the two.
"""

from brian2 import *

import neurolab

start_scope()
seed(1)
prefs.codegen.target = 'numpy'  # no compiler needed; remove this line for long runs

# --- Parameters ---
duration = 500 * ms
n_exc, n_inh = 800, 200
tau_m, tau_syn = 20 * ms, 5 * ms
v_rest, v_reset, v_th = -70 * mV, -60 * mV, -50 * mV
drive = 30 * mV           # steady input, more than enough to fire alone
strength = 4 * mV         # push of one excitatory spike
g = 7.0                   # inhibitory spikes are this much stronger
connection = 0.1          # chance that two neurons are connected

# --- Neurons ---
neurons = NeuronGroup(n_exc + n_inh, '''
dv/dt = (v_rest - v + drive + excitation - inhibition) / tau_m : volt (unless refractory)
dexcitation/dt = -excitation / tau_syn : volt
dinhibition/dt = -inhibition / tau_syn : volt
''', threshold='v > v_th', reset='v = v_reset', refractory=2 * ms, method='exact')
neurons.v = 'v_rest + rand() * (v_th - v_rest)'

# --- Synapses ---
exc = Synapses(neurons[:n_exc], neurons, on_pre='excitation += strength')
exc.connect(p=connection)
inh = Synapses(neurons[n_exc:], neurons, on_pre='inhibition += g * strength')
inh.connect(p=connection)

# --- Run ---
spikes = SpikeMonitor(neurons)
voltage = StateMonitor(neurons, 'v', record=[0, 1, n_exc])
run(duration)
print(f"{spikes.num_spikes} spikes, {spikes.num_spikes / (n_exc + n_inh) / duration / Hz:.1f} per second for each neuron")

# --- Keep it: `lab show last --report` opens it, `lab results` lists it ---
print(f"Saved in {neurolab.save(spikes, title='Balanced network (Brian 2)').folder}")
