"""What other simulators answer to the same questions, for `lab accuracy`. The answers are kept in src/neurolab/data/references.json.

Run it once with each simulator, in a Python that has it:

    python tools/references.py neuron
    python tools/references.py nest

They use their own neurons (NEURON's `hh` and `pas`, NEST's `aeif_cond_exp`, `izhikevich` and `iaf_psc_delta`), not files that
NeuroLab wrote, and steps so small that a smaller one changes nothing that is compared.
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FILE = ROOT / "src" / "neurolab" / "data" / "references.json"

SQUID = {"gnabar_hh": 0.12, "gkbar_hh": 0.036, "gl_hh": 0.0003, "el_hh": -54.387, "ena": 50.0, "ek": -77.0}


def with_neuron() -> dict:
    import neuron
    from neuron import h

    from neurolab.engine.neurons.cable import Cell

    h.load_file("stdrun.hoc")
    out = {}

    def crossing(vec, t, level=-20.0):
        v, t = np.array(vec), np.array(t)
        k = np.flatnonzero((v[1:] >= level) & (v[:-1] < level))
        return t[k] + (level - v[k]) / (v[k + 1] - v[k]) * (t[k + 1] - t[k])

    # One patch of squid membrane under a steady current.
    patch = h.Section(name="patch")
    patch.L = patch.diam = 20
    patch.insert("hh")
    for k, x in SQUID.items():
        setattr(patch, k, x)
    h.celsius = 6.3
    area = np.pi * 20 * 20 * 1e-8
    push = h.IClamp(patch(0.5))
    push.delay, push.dur = 0, 1e9
    v, t = h.Vector().record(patch(0.5)._ref_v), h.Vector().record(h._ref_t)
    h.cvode_active(1)
    h.cvode.atol(1e-9)
    out["patch"] = {}
    for current in (7.0, 10.0, 20.0):                       # uA/cm2
        push.amp = current * area * 1e3                     # nA
        h.finitialize(-65)
        h.continuerun(200)
        out["patch"][f"{current:g}"] = [round(float(x), 4) for x in crossing(v, t, 0.0)]
    h.cvode_active(0)

    # A whole branched neuron, piece by piece as NeuroLab cuts it.
    def built(cell, active):
        q, parts = cell.pieces, []
        for i in range(len(cell)):
            s = h.Section(name=f"p{i}")
            s.nseg, s.L, s.diam, s.Ra, s.cm = 1, float(2 * q.radius[0] if i == 0 else q.length[i]), float(2 * q.radius[i]), cell.inside, float(cell.density["cap"][i])
            if active:
                s.insert("hh")
                for k, x in SQUID.items():
                    setattr(s, k, x)
            else:
                s.insert("pas")
                s.g_pas, s.e_pas = float(cell.density["leak"][i]), cell.pull["leak"]
            if i:
                s.connect(parts[q.parent[i]](0.5 if q.parent[i] == 0 else 1), 0)
            parts.append(s)
        return parts

    cell = Cell("pyramidal", seed=1, channels="passive")
    parts = built(cell, False)
    far = int(np.argmax(cell.pieces.path * (cell.pieces.part == 4)))
    z = h.Impedance()
    z.loc(0.5, sec=parts[0])
    z.compute(0)
    out["passive"] = {"cell": "pyramidal", "seed": 1, "pieces": len(cell), "far": far, "at_soma": z.input(0.5, sec=parts[0]), "to_tip": z.transfer(0.5, sec=parts[far])}
    z.loc(0.5, sec=parts[far])
    z.compute(0)
    out["passive"]["at_tip"] = z.input(0.5, sec=parts[far])
    del z, parts

    cell = Cell("basket", seed=1, channels="squid")
    parts = built(cell, True)
    far = int(np.argmax(cell.pieces.path * (cell.pieces.part == 3)))
    push = h.IClamp(parts[0](0.5))
    push.delay, push.dur, push.amp = 1, 1e9, 2.0
    v, w, t = (h.Vector().record(x) for x in (parts[0](0.5)._ref_v, parts[far](0.5)._ref_v, h._ref_t))
    h.steps_per_ms, h.dt = 1000, 0.001
    h.finitialize(-65)
    h.continuerun(60)
    out["branched"] = {"cell": "basket", "seed": 1, "current": 2.0, "start": 1.0, "pieces": len(cell), "far": far, "soma": [round(float(x), 4) for x in crossing(v, t)], "tip": [round(float(x), 4) for x in crossing(w, t)]}
    out["by"] = f"NEURON {neuron.__version__}"
    return out


def with_nest() -> dict:
    import nest

    nest.set_verbosity("M_ERROR")
    out = {"adex": {}, "izhikevich": {}}
    base = {"C_m": 200.0, "g_L": 10.0, "E_L": -70.0, "V_th": -50.0, "Delta_T": 2.0, "a": 2.0, "tau_w": 30.0, "b": 0.0, "V_reset": -58.0, "t_ref": 0.0, "I_e": 500.0, "V_peak": 0.0, "gsl_error_tol": 1e-9}
    for name, more in (("tonic", {}), ("adapting", {"g_L": 12.0, "tau_w": 300.0, "b": 60.0}), ("bursting", {"E_L": -58.0, "tau_w": 120.0, "b": 100.0, "V_reset": -46.0, "I_e": 210.0})):
        nest.ResetKernel()
        nest.resolution = 0.001
        cell, spikes = nest.Create("aeif_cond_exp", params={**base, **more}), nest.Create("spike_recorder")
        cell.set({"V_m": {**base, **more}["E_L"], "w": 0.0})
        nest.Connect(cell, spikes)
        nest.Simulate(400.0)
        out["adex"][name] = [round(float(x), 3) for x in spikes.events["times"]]
    for name, p in (("regular", (0.02, 0.2, -65.0, 8.0)), ("chattering", (0.02, 0.2, -50.0, 2.0)), ("fast", (0.1, 0.2, -65.0, 2.0))):
        nest.ResetKernel()
        nest.resolution = 0.001
        cell = nest.Create("izhikevich", params=dict(zip("abcd", p), V_th=30.0, I_e=10.0, consistent_integration=True))
        cell.set({"V_m": -65.0, "U_m": -65.0 * p[1]})
        spikes = nest.Create("spike_recorder")
        nest.Connect(cell, spikes)
        nest.Simulate(400.0)
        out["izhikevich"][name] = [round(float(x), 3) for x in spikes.events["times"]]
    out["crowd"] = {f"{g:g}, {eta:g}": [round(crowd(nest, g, eta, seed), 3) for seed in (1, 2, 3, 4)] for g, eta in ((5.0, 2.0), (4.5, 0.9))}
    out["by"] = f"NEST {nest.__version__}"
    return out


def crowd(nest, g: float, eta: float, seed: int) -> float:
    """The mean rate in Hz of the network of Brunel 2000 with 12,500 neurons, between 200 and 1,200 ms."""
    nest.ResetKernel()
    nest.resolution, nest.rng_seed, nest.local_num_threads = 0.1, seed, 4
    kind = {"C_m": 1.0, "tau_m": 20.0, "t_ref": 2.0, "E_L": 0.0, "V_reset": 10.0, "V_m": 0.0, "V_th": 20.0}
    excite, calm = nest.Create("iaf_psc_delta", 10000, kind), nest.Create("iaf_psc_delta", 2500, kind)
    outside, seen = nest.Create("poisson_generator", params={"rate": eta * 20 / (0.1 * 20) * 1000}), nest.Create("spike_recorder")
    nest.Connect(outside, excite + calm, syn_spec={"weight": 0.1, "delay": 1.5})
    nest.Connect(excite, excite + calm, {"rule": "fixed_indegree", "indegree": 1000}, {"weight": 0.1, "delay": 1.5})
    nest.Connect(calm, excite + calm, {"rule": "fixed_indegree", "indegree": 250}, {"weight": -0.1 * g, "delay": 1.5})
    nest.Connect(excite + calm, seen)
    nest.Simulate(1200.0)
    return float((np.asarray(seen.events["times"]) > 200).sum()) / 12500


if __name__ == "__main__":
    which = sys.argv[1]
    kept = json.loads(FILE.read_text()) if FILE.exists() else {}
    kept[which] = {"neuron": with_neuron, "nest": with_nest}[which]()
    FILE.write_text(json.dumps(dict(sorted(kept.items())), indent=1) + "\n")
    print({k: v if len(str(v)) < 300 else "..." for k, v in kept[which].items()})
