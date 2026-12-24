#!/usr/bin/env python3
"""A neuron with a dendrite in NEURON: the spike starts in the soma and fades along the dendrite."""

from neuron import h

import neurolab

h.load_file('stdrun.hoc')

# --- Shape (lengths in micrometres) ---
soma, dend = h.Section(name='soma'), h.Section(name='dend')
soma.L = soma.diam = 20
dend.L, dend.diam, dend.nseg = 400, 2, 21
dend.connect(soma(1))

# --- Membrane ---
for section in (soma, dend):
    section.Ra, section.cm = 100, 1       # axial resistance (ohm cm), capacitance (uF/cm2)
soma.insert('hh')                         # sodium, potassium and leak channels
dend.insert('pas')                        # the dendrite only leaks
for segment in dend:
    segment.pas.g, segment.pas.e = 0.0001, -65

# --- Electrode: 0.3 nA into the soma for 60 ms ---
clamp = h.IClamp(soma(0.5))
clamp.delay, clamp.dur, clamp.amp = 10, 60, 0.3

# --- Record ---
time = h.Vector().record(h._ref_t)
places = {'soma': soma(0.5), 'dendrite, 200 um': dend(0.5), 'dendrite, 400 um': dend(1.0)}
volts = [h.Vector().record(place._ref_v) for place in places.values()]

# --- Run ---
h.finitialize(-65)
h.continuerun(80)
for name, v in zip(places, volts):
    print(f"{name:<18} peak {v.max():6.1f} mV")

# --- Keep it: `lab show last --report` opens it, `lab results` lists it ---
print(f"Saved in {neurolab.save(time, volts[0], title='Soma with a dendrite (NEURON)').folder}")
