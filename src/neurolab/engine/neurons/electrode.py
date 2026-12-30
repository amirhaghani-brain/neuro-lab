"""Stimulating nerve cells: pulses into one neuron, and an electrode beside a nerve fibre.

The fibre is a myelinated axon of the kind that a cuff or a deep-brain electrode excites.
Its nodes carry the CRRSS membrane (Chiu, Ritchie, Rogart, Stagg and Sweeney; rabbit nodes at
body temperature), the myelin between them is a perfect insulator (McNeal 1976), and the
tissue around it is uniform, so an electrode is a point that sets a voltage of I rho / (4 pi r).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..analysis import panels
from ..recording import Recording

# The membrane: Sweeney, Mortimer & Durand 1987. Voltages are measured from rest (-80 mV), times in ms.
# The inside of the fibre, CORE and AXON: McIntyre, Richardson & Grill 2002, J. Neurophysiology 87:995-1006
# (70 ohm cm, and 0.69 for a fibre of 10 um). Sweeney et al. used 54.7 ohm cm, which gives a faster fibre.
CAPACITY, SODIUM, LEAK = 2.5, 1445.0, 128.0          # uF/cm2, mS/cm2, mS/cm2
E_SODIUM, E_LEAK, REST = 115.0, -0.01, -80.0         # mV
CORE, GAP, REACH = 70.0, 1.5e-4, 100.0               # ohm cm, node length in cm, internode in fibre diameters
AXON = 0.7                                           # axon diameter / fibre diameter
SHAPES = ("cathodic", "anodic", "biphasic", "anodic-first")


@dataclass(frozen=True)
class Pulse:
    shape: str = "cathodic"
    width: float = 0.1     # ms, of one phase
    pause: float = 0.0     # ms between the phases

    def __post_init__(self) -> None:
        if self.shape not in SHAPES:
            raise ValueError(f"There is no pulse called '{self.shape}'. Use one of: {', '.join(SHAPES)}")
        if not 0.005 <= self.width <= 50:
            raise ValueError("A phase lasts between 0.005 and 50 ms")

    @property
    def length(self) -> float:
        return self.width if self.shape in ("cathodic", "anodic") else 2 * self.width + self.pause

    def at(self, t: np.ndarray) -> np.ndarray:
        """The current over time, for a strength of 1. Negative is cathodic."""
        first = -1.0 if self.shape in ("cathodic", "biphasic") else 1.0
        out = np.where((t >= 0) & (t < self.width), first, 0.0)
        if self.shape in ("biphasic", "anodic-first"):
            second = self.width + self.pause
            out = out + np.where((t >= second) & (t < second + self.width), -first, 0.0)
        return out


@dataclass(frozen=True)
class Fibre:
    diameter: float = 10.0       # um, with its myelin
    distance: float = 1.0        # mm from the electrode
    resistivity: float = 300.0   # ohm cm of the tissue
    nodes: int = 41
    offset: float = 0.0          # where the electrode sits between two nodes, 0 is right above one

    def __post_init__(self) -> None:
        if not 1 <= self.diameter <= 30:
            raise ValueError("Myelinated fibres are 1 to 30 um thick")
        if not 0.05 <= self.distance <= 50:
            raise ValueError("The distance is 0.05 to 50 mm")

    @property
    def spacing(self) -> float:
        """Distance between two nodes, in cm."""
        return REACH * self.diameter * 1e-4

    def field(self) -> np.ndarray:
        """Voltage outside every node, in mV for 1 mA."""
        z = (np.arange(self.nodes) - self.nodes // 2 - self.offset) * self.spacing
        r = np.sqrt(z ** 2 + (self.distance * 0.1) ** 2)
        return self.resistivity / (4 * math.pi * r)  # ohm cm / cm = ohm; 1 mA through 1 ohm is 1 mV


def _gates(v: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    am = (97.0 + 0.363 * v) / (1.0 + np.exp(np.clip((31.0 - v) / 5.3, -60, 60)))
    bm = am / np.exp(np.clip((v - 23.8) / 4.17, -60, 60))
    bh = 15.6 / (1.0 + np.exp(np.clip((24.0 - v) / 10.0, -60, 60)))
    ah = bh / np.exp(np.clip((v - 5.5) / 5.0, -60, 60))
    return np.maximum(am, 0.0), np.maximum(bm, 0.0), ah, bh


def excite(fibre: Fibre, pulse: Pulse, strengths: Any, *, time: float = 0.0, dt: float = 0.002, keep: bool = False) -> Dict[str, Any]:
    """Give one pulse at every strength (mA). Tells which ones start a spike that travels to the end of the fibre."""
    strengths = np.atleast_1d(np.asarray(strengths, dtype=float))
    time = time or pulse.length + 1.6 + 0.012 * fibre.nodes * 10.0 / fibre.diameter * fibre.diameter / 10.0
    steps, n = int(math.ceil(time / dt)), fibre.nodes
    d = AXON * fibre.diameter * 1e-4                                  # cm
    along = math.pi * d * d / (4 * CORE * fibre.spacing) * 1e3        # mS from node to node
    area = math.pi * d * GAP                                          # cm2 of membrane at a node
    pull = along / (CAPACITY * area)                                  # 1/ms
    link = np.diag(np.full(n - 1, 1.0), 1) + np.diag(np.full(n - 1, 1.0), -1)
    link -= np.diag(link.sum(axis=1))
    # The coupling between nodes is solved exactly over a step, and the channels in two half steps around it.
    size, shape = np.linalg.eigh(link * pull)
    grow = np.exp(size * dt)
    spread = (shape * grow) @ shape.T
    with np.errstate(divide="ignore", invalid="ignore"):
        held = np.where(np.abs(size) < 1e-9, dt, (grow - 1.0) / size)
    push = ((shape * held) @ shape.T) @ (link * pull @ fibre.field())  # mV per mA in one step
    wave = pulse.at((np.arange(steps) + 0.5) * dt)
    v = np.zeros((strengths.size, n))
    am, bm, ah, bh = _gates(v)
    m, h = am / (am + bm), ah / (ah + bh)
    first = np.full((strengths.size, n), np.nan)
    shown = np.empty((steps, n)) if keep else None

    def channels(v: np.ndarray, m: np.ndarray, h: np.ndarray, step: float) -> np.ndarray:
        sodium = SODIUM * m * m * h
        total = sodium + LEAK
        goal = (sodium * E_SODIUM + LEAK * E_LEAK) / total
        return goal + (v - goal) * np.exp(-total * step / CAPACITY)

    for k in range(steps):
        v = channels(v, m, h, dt / 2)
        v = v @ spread + (strengths[:, None] * wave[k]) * push
        am, bm, ah, bh = _gates(v)
        m = am / (am + bm + 1e-12) + (m - am / (am + bm + 1e-12)) * np.exp(-(am + bm) * dt)
        h = ah / (ah + bh) + (h - ah / (ah + bh)) * np.exp(-(ah + bh) * dt)
        v = channels(v, m, h, dt / 2)
        new = np.isnan(first) & (v > 60.0) & ((k + 1) * dt > 0.0)
        first[new] = (k + 1) * dt
        if shown is not None:
            shown[k] = v[0]
    ends = [2, n - 3]
    went = np.isfinite(first[:, ends]).any(axis=1) & (first[:, ends].min(axis=1, initial=np.inf, where=np.isfinite(first[:, ends])) > 0.02)
    return {"fired": went, "first": first, "voltage": shown, "dt": dt}


def threshold(fibre: Fibre, pulse: Pulse, dt: float = 0.002) -> float:
    """The weakest pulse, in mA, that starts a travelling spike. NaN when even 1 A does not."""
    low, high = 1e-4, 1e3
    for _ in range(4):
        tries = np.geomspace(low, high, 24)
        fired = excite(fibre, pulse, tries, dt=dt)["fired"]
        if not fired.any():
            return float("nan")
        k = int(np.argmax(fired))
        if k == 0:
            return float(tries[0])
        low, high = tries[k - 1], tries[k]
        if high / low < 1.002:
            break
    return float(math.sqrt(low * high))


def velocity(fibre: Fibre) -> float:
    """Speed of the spike in m/s, away from where it starts."""
    first = excite(fibre, Pulse(), [2.0 * threshold(fibre, Pulse())])["first"][0]
    a, b = fibre.nodes // 2 + 6, fibre.nodes - 5
    return float((b - a) * fibre.spacing * 10.0 / (first[b] - first[a]))


def weiss(widths: np.ndarray, needed: np.ndarray) -> Tuple[float, float]:
    """Rheobase and chronaxie: the charge needed grows in a straight line with the width (Weiss 1901)."""
    ok = np.isfinite(needed)
    w = 1.0 / needed[ok] / widths[ok]  # equal say for short and long pulses
    slope, base = np.polyfit(widths[ok], needed[ok] * widths[ok], 1, w=w)
    return float(slope), float(base / slope)


def rheobase(widths: np.ndarray, needed: np.ndarray) -> Tuple[float, float]:
    """What the longest pulse needs, and the pulse length that needs twice as much: rheobase and chronaxie as they are defined."""
    ok = np.isfinite(needed)
    w, n = np.asarray(widths, dtype=float)[ok], np.asarray(needed, dtype=float)[ok]
    base = float(n[np.argmax(w)])
    if n.max() < 2 * base:
        return base, math.nan
    order = np.argsort(-w)  # from long to short, so that the strength grows
    return base, float(np.exp(np.interp(math.log(2 * base), np.log(np.maximum.accumulate(n[order])), np.log(w[order]))))


SHANNON = 1.85  # the usual line between stimulation that harmed tissue and stimulation that did not


def safety(current: float, width: float, area: float) -> Dict[str, Any]:
    """Charge (uC), charge density (uC/cm2) and the Shannon number for a pulse of mA and ms on an electrode of mm2."""
    charge = abs(current) * width  # mA ms = uC
    density = charge / (area * 0.01)
    k = math.log10(charge) + math.log10(density) if charge > 0 else -math.inf
    small = area < 0.002  # microelectrodes under 2000 um2 follow another rule
    return {"charge": charge, "density": density, "k": k, "small": small, "safe": charge <= 0.004 if small else k < SHANNON,
            "most": 0.004 / width if small else math.sqrt(10 ** SHANNON * area * 0.01) / width}


# -- the analyses -------------------------------------------------------------------------------------------------


CHRONAXIE_NOTE = ("The membrane of this model reacts fast: its chronaxie is about 0.02 to 0.03 ms, and nerves measure about 0.05 to 0.2 ms. "
                  "For pulses under about 0.3 ms, expect a real nerve to need more, compared with its rheobase.")


def _fibre_job(job: Tuple[Fibre, Pulse]) -> float:
    return threshold(*job)


def nerve(fibre: Fibre, pulse: Pulse, area: float = 1.0, *, current: Optional[float] = None, progress: Any = None) -> Recording:
    """Everything about exciting one fibre with one electrode."""
    from ..together import run_all

    widths = np.geomspace(0.01, 2.0, 13)
    ranges = np.geomspace(max(0.05, 0.25 * fibre.distance), 4 * fibre.distance, 10)
    sizes = np.array([2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0])
    turned = {"cathodic": "anodic", "anodic": "cathodic", "biphasic": "anodic-first", "anodic-first": "biphasic"}[pulse.shape]
    jobs = [(fibre, pulse), (fibre, replace(pulse, shape=turned))]
    jobs += [(fibre, replace(pulse, width=float(w))) for w in widths] + [(replace(fibre, distance=float(r)), pulse) for r in ranges]
    jobs += [(replace(fibre, diameter=float(s)), pulse) for s in sizes]
    found = np.array(run_all(_fibre_job, jobs, progress))
    need, other = found[0], found[1]
    by_width, by_distance, by_size = np.split(found[2:], [widths.size, widths.size + ranges.size])
    if not np.isfinite(need):
        raise ValueError("Not even 1 A excites this fibre with this pulse. Bring the electrode closer, or make the pulse longer")
    base, chronaxie = rheobase(widths, by_width)
    use = float(current) if current else 1.2 * need
    run = excite(fibre, pulse, [use], keep=True)
    speed = velocity(fibre)
    safe = safety(use, pulse.width, area)
    v, dt = run["voltage"], run["dt"]
    clock = (np.arange(v.shape[0]) + 1) * dt
    cut = max(1, v.shape[0] // 220)
    where = (np.arange(fibre.nodes) - fibre.nodes // 2) * fibre.spacing * 10.0
    fired = bool(run["fired"][0])
    said = [f"A fibre {fibre.diameter:g} um thick, {fibre.distance:g} mm away, fires from {need:.3g} mA with a {pulse.shape} pulse of {pulse.width:g} ms.",
            f"The spike runs at {speed:.0f} m/s.",
            f"With the pulse turned around it takes {other:.3g} mA, {other / need:.1f} times as much." if other >= need else
            f"With the pulse turned around it takes only {other:.3g} mA."]
    if safe["small"]:
        said.append(f"{use:.3g} mA is {safe['charge'] * 1000:.3g} nC for each phase, {'under' if safe['safe'] else 'over'} the 4 nC above which microelectrodes have harmed tissue.")
    else:
        said.append(f"On an electrode of {area:g} mm2, {use:.3g} mA has a Shannon number of {safe['k']:.2f}. " +
                    (f"Harm was seen from {SHANNON}, so this is below it. The line is crossed at {safe['most']:.3g} mA." if safe["safe"] else
                     f"Harm was seen from {SHANNON}, so this could damage the tissue. Stay below {safe['most']:.3g} mA, or use a larger electrode."))
    flat, bend = weiss(widths, by_width)
    fit_line = flat * (1 + bend / widths)
    shown = [panels.heat(f"What {use:.3g} mA does along the fibre", v[::cut].T + REST, "Time (ms)", "Distance along the fibre (mm)", "mV", xs=clock[::cut], ys=where,
                         limits=(REST - 20, 40), note="The spike starts below the electrode, at 0 mm, and runs both ways." if fired else "This pulse is too weak to start a spike."),
             panels.xy("Strength needed for each pulse length", [panels.line("needed", widths, by_width, style="dots"), panels.line("Weiss's law", widths, fit_line, style="dash", color="soft")],
                       "Length of a phase (ms)", "mA", log_x=True, log_y=True, marks=[{"x": chronaxie, "label": "chronaxie"}] if np.isfinite(chronaxie) else [],
                       note=f"Rheobase {base:.3g} mA" + (f", chronaxie {chronaxie * 1000:.0f} us." if np.isfinite(chronaxie) else ".")),
             panels.xy("Charge needed for each pulse length", [panels.line("charge", widths, by_width * widths * 1000, style="both")], "Length of a phase (ms)", "nC", log_x=True,
                       note="Short pulses need more current but less charge."),
             panels.xy("Strength needed for each distance", [panels.line("needed", ranges, by_distance, style="both")], "Distance to the electrode (mm)", "mA", log_x=True, log_y=True),
             panels.xy("Which fibres answer first", [panels.line("needed", sizes, by_size, style="both")], "Fibre thickness (um)", "mA",
                       note="Electrodes excite thick fibres first, the reverse of the order in a natural movement."),
             panels.table("Safety of the pulse", ["", "Value", "Unit"], [["Current", use, "mA"], ["Charge in a phase", safe["charge"] * 1000, "nC"], ["Charge density", safe["density"], "uC/cm2"],
                                                                       ["Shannon number k", safe["k"], ""], ["Largest current below the line", safe["most"], "mA"]],
                          note="A rule of thumb from animal experiments, not a medical clearance.")]
    return panels.analysis(f"Exciting a nerve fibre of {fibre.diameter:g} um", said, shown,
                           key=[["Threshold", need, "mA"], *([["Chronaxie", chronaxie * 1000, "us"]] if np.isfinite(chronaxie) else []), ["Rheobase", base, "mA"], ["Speed", speed, "m/s"], ["Shannon number", safe["k"], ""]],
                           notes=["The tissue is uniform here. Real tissue, myelin and the encapsulation around an implant change the numbers.",
                                  CHRONAXIE_NOTE, "A pulse with one phase leaves charge behind. Implants use two phases that cancel: --shape biphasic."] if pulse.shape in ("cathodic", "anodic") else
                           ["The tissue is uniform here. Real tissue, myelin and the encapsulation around an implant change the numbers.", CHRONAXIE_NOTE],
                           reference="Sweeney, Mortimer & Durand 1987; McNeal 1976, IEEE Trans. Biomed. Eng. 23:329-337; Shannon 1992, IEEE Trans. Biomed. Eng. 39:424-426; Cogan et al. 2016, J. Neural Eng. 13:021001",
                           tool="stim nerve", duration=float(clock[-1]),
                           data={"threshold": need, "turned": other, "chronaxie": chronaxie, "rheobase": base, "speed": speed, "safety": safe, "widths": widths, "by_width": by_width,
                                 "ranges": ranges, "by_distance": by_distance, "sizes": sizes, "by_size": by_size})


def _pulse_job(job: Tuple[str, str, Mapping[str, float], float, float, Any]) -> float:
    """The weakest pulse of one length that makes a neuron fire, or NaN."""
    from ..analysis.dynamics import setting
    from .simulate import Stimulus, simulate

    model, preset, rest, w, top, workspace = job
    cell = setting(model, preset, {}, workspace).model
    start, low, high = 60.0, 1e-4 * top, 1e3 * top
    for _ in range(3):  # each round looks more closely between two of the 24 strengths before
        tries = np.geomspace(low, high, 24)
        rec = simulate(cell, start + w + 60.0, params={**rest, "I": tries.tolist()}, stimulus=Stimulus("step", start, start + w), traces=False, dt=min(cell.dt, w / 10), strict=False)
        fired = np.array([bool((t >= start).any()) for t in rec.trains()])
        if not fired.any():
            return float("nan")
        k = int(np.argmax(fired))
        low, high = (tries[k - 1], tries[k]) if k else (tries[0] / 2, tries[0])
    return math.sqrt(low * high)


def pulse_cell(model: str, preset: str = "", params: Optional[Mapping[str, float]] = None, *, widths: Sequence[float] = (), workspace: Any = None, progress: Any = None) -> Recording:
    """How strong a pulse into one neuron has to be, for each length: any model, your own ones too."""
    from ..analysis.dynamics import setting
    from .simulate import simulate
    from ..together import run_all

    s = setting(model, preset, dict(params or {}), workspace)
    cell = s.model
    rest = {**s.params, "I": 0.0}
    unit = cell.param("I").unit
    if simulate(cell, 400.0, params=rest, traces=False).spike_times.size:
        raise ValueError(f"{cell.name} fires without any input at these settings, so there is no threshold to find")
    widths = np.array(widths or np.geomspace(0.1, 100.0, 13), dtype=float)
    top = max(abs(cell.param("I").low), abs(cell.param("I").high)) or 1.0
    # The longest pulses take longest, so they go first.
    order = np.argsort(-widths)
    needed = np.full(widths.size, np.nan)
    needed[order] = run_all(_pulse_job, [(model, preset, rest, float(widths[k]), top, workspace) for k in order], progress)
    if np.isfinite(needed).sum() < 3:
        raise ValueError(f"I found no strength that makes {cell.name} fire")
    base, chronaxie = rheobase(widths, needed)
    energy = needed ** 2 * widths
    best = float(widths[int(np.nanargmin(energy))])
    flat, bend = weiss(widths, needed)
    fit_line = flat * (1 + bend / widths)
    said = [f"{cell.name} fires from {base:.3g} {unit} with a pulse of {widths[np.isfinite(needed)].max():.3g} ms (its rheobase)." +
            (f" At {chronaxie:.2g} ms, its chronaxie, it needs twice that." if np.isfinite(chronaxie) else ""),
            f"A pulse of about {best:.2g} ms costs the least energy."]
    shown = [panels.xy("Strength needed for each pulse length", [panels.line("needed", widths, needed, style="dots"), panels.line("Weiss's law", widths, fit_line, style="dash", color="soft")],
                       "Pulse length (ms)", unit, log_x=True, log_y=True, marks=[*([{"x": chronaxie, "label": "chronaxie"}] if np.isfinite(chronaxie) else []), {"y": base, "label": "rheobase"}]),
             panels.xy("Charge and energy", [panels.line("charge", widths, needed * widths / np.nanmin(needed * widths), style="both"),
                                             panels.line("energy", widths, energy / np.nanmin(energy), style="both")], "Pulse length (ms)", "times the least", log_x=True, log_y=True)]
    return panels.analysis(f"{cell.name}: strength and duration", said, shown, key=[["Rheobase", base, unit], *([["Chronaxie", chronaxie, "ms"]] if np.isfinite(chronaxie) else []), ["Cheapest pulse", best, "ms"]],
                           reference="Lapicque 1907; Weiss 1901", tool="stim cell", data={"widths": widths, "needed": needed, "rheobase": base, "chronaxie": chronaxie})
