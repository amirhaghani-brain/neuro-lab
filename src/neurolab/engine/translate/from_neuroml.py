"""Read NeuroML 2 (.nml), and the LEMS file that runs one (.xml).

Numbers arrive in ms, mV, pA, nS and pF. A cell with ion channels is described per area, as in the
literature: mS/cm2, uF/cm2 and uA/cm2.
"""

from __future__ import annotations

import ast
import math
import re
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Set, Tuple
from xml.etree import ElementTree

import numpy as np

from ..language.formula import compile_python, needed, read
from .incoming import LARGEST, Arrived, Sketch, finished, number, safe_name, written

UNITS: Dict[str, Tuple[str, float]] = {
    "s": ("time", 1e3), "ms": ("time", 1.0), "us": ("time", 1e-3), "min": ("time", 6e4),
    "per_s": ("rate", 1e-3), "per_ms": ("rate", 1.0), "Hz": ("rate", 1e-3), "per_min": ("rate", 1 / 6e4), "per_hour": ("rate", 1 / 3.6e6),
    "V": ("voltage", 1e3), "mV": ("voltage", 1.0), "uV": ("voltage", 1e-3), "per_V": ("per voltage", 1e-3), "per_mV": ("per voltage", 1.0),
    "A": ("current", 1e12), "mA": ("current", 1e9), "uA": ("current", 1e6), "nA": ("current", 1e3), "pA": ("current", 1.0),
    "S": ("conductance", 1e9), "mS": ("conductance", 1e6), "uS": ("conductance", 1e3), "nS": ("conductance", 1.0), "pS": ("conductance", 1e-3),
    "F": ("capacitance", 1e12), "uF": ("capacitance", 1e6), "nF": ("capacitance", 1e3), "pF": ("capacitance", 1.0),
    "S_per_cm2": ("conductance per area", 1e3), "mS_per_cm2": ("conductance per area", 1.0), "S_per_m2": ("conductance per area", 0.1),
    "uA_per_cm2": ("current per area", 1.0), "mA_per_cm2": ("current per area", 1e3), "A_per_m2": ("current per area", 100.0),
    "uF_per_cm2": ("capacitance per area", 1.0), "F_per_m2": ("capacitance per area", 100.0),
    "S_per_V": ("conductance per voltage", 1e6), "nS_per_mV": ("conductance per voltage", 1.0),
    "um": ("length", 1.0), "cm": ("length", 1e4), "m": ("length", 1e6),
    "degC": ("temperature", 1.0), "K": ("temperature", 1.0),
}
POINT = ("iafTauCell", "iafTauRefCell", "iafCell", "iafRefCell", "izhikevichCell", "izhikevich2007Cell", "adExIaFCell", "fitzHughNagumoCell", "fitzHughNagumo1969Cell",
         "pointCellCondBased", "cell", "spikeGenerator", "spikeGeneratorPoisson", "spikeArray")
NOT_HERE = {"voltageClamp": "a voltage clamp", "voltageClampTriple": "a voltage clamp", "gapJunction": "electrical synapses", "gradedSynapse": "synapses without spikes",
            "linearGradedSynapse": "synapses without spikes", "silentSynapse": "synapses without spikes", "blockingPlasticSynapse": "synapses with a magnesium block or with short-term plasticity",
            "doubleSynapse": "two synapses in one", "stdpSynapse": "NeuroML's own form of learning", "expThreeSynapse": "a synapse with three time constants",
            "alphaCurrentSynapse": "a synapse that sends a fixed current", "pinskyRinzelCA3Cell": "the two-part cell of Pinsky and Rinzel", "ionChannelKS": "ion channels made of several states (KS)",
            "gateKS": "ion channels made of several states (KS)", "gateFractional": "a gate made of parts", "spikeGeneratorRandom": "random spike times between two limits",
            "spikeGeneratorRefPoisson": "random spikes with a pause", "channelDensityGHK": "the GHK current equation", "channelDensityGHK2": "the GHK current equation",
            "channelDensityNernst": "a reversal that follows the calcium", "channelDensityNernstCa2": "a reversal that follows the calcium", "ionChannelVShift": "a channel with shifted voltages",
            "channelDensityNonUniform": "channels that change along the cell", "cell2CaPools": "calcium pools", "timedSynapticInput": "synaptic input at given times",
            "transientPoissonFiringSynapse": "random input that begins and ends"}
MOST_SINGLE, MOST_LINES = 40, 400


def _tag(element: ElementTree.Element) -> str:
    name = element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""
    return element.get("type") or name if name in ("Component", "gate", "ionChannel", "ionChannelHH", "population") and element.get("type", "")[:1].islower() else name


def _refuse(what: str) -> ValueError:
    return ValueError(f"This file uses {what}, which NeuroLab cannot take over.")


def _measure(text: Optional[str], kind: str, where: str) -> float:
    """``"-65 mV"`` as a number in NeuroLab's units."""
    m = re.fullmatch(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-z_]\w*)?\s*", text or "")
    if not m:
        raise ValueError(f"{where} should be a number with a unit, not '{(text or '').strip()[:30]}'.")
    value, unit = float(m.group(1)), m.group(2)
    if unit is None:
        if kind not in ("none", "any") and value != 0:
            raise ValueError(f"{where} needs a unit of {kind}.")
        return value
    if unit not in UNITS:
        raise ValueError(f"{where} has the unit {unit}, which I do not know.")
    if kind not in ("any", UNITS[unit][0]):
        raise ValueError(f"{where} should be a {kind}, but {unit} is a {UNITS[unit][0]}.")
    return value * UNITS[unit][1] + (273.15 if unit == "degC" else 0.0)


def _less(name: str, level: float) -> str:
    """``v - -40`` written as ``v + 40``."""
    return f"({name} {'-' if level > 0 else '+'} {number(abs(level))})" if level else name


def _over(text: str, scale: float) -> str:
    return f"{text} / {number(scale)}" if scale != 1 else text


class _Library:
    """Everything the file and the files it includes hold."""

    def __init__(self, beside: Optional[Callable[[str], Optional[str]]]):
        self.beside, self.seen, self.size = beside, set(), 0                    # type: ignore[var-annotated]
        self.parts: Dict[str, ElementTree.Element] = {}
        self.types: Dict[str, ElementTree.Element] = {}
        self.networks: List[ElementTree.Element] = []
        self.runs: List[ElementTree.Element] = []
        self.missing: List[str] = []
        self.notes: List[str] = []

    def read(self, text: str, name: str) -> None:
        self.size += len(text)
        if self.size > LARGEST:
            raise ValueError("These files are too long to be a model.")
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
            raise ValueError(f"{name} defines its own XML entities. NeuroLab does not open such files.")
        try:
            root = ElementTree.fromstring(text.encode("utf-8") if text.lstrip().startswith("<?xml") else text)
        except (ElementTree.ParseError, ValueError, LookupError) as error:
            raise ValueError(f"{name} is not a complete XML file: {error}") from None
        if _tag(root).lower() not in ("neuroml", "lems"):
            raise ValueError(f"{name} is XML, but not NeuroML 2.")
        if "neuroml1" in str(root.tag).lower() or "morphml" in str(root.tag).lower() or str(root.tag).endswith("schema}neuroml"):
            raise ValueError(f"{name} is NeuroML 1. NeuroLab reads version 2.")
        for child in root:
            tag = _tag(child)
            if tag in ("include", "Include"):
                self.include(child.get("href") or child.get("file") or "")
            elif tag == "ComponentType":
                self.types[child.get("name", "")] = child
            elif tag == "network" or child.get("type", "").startswith("network"):
                self.networks.append(child)
                self.parts[child.get("id", "")] = child
            elif tag == "Simulation":
                self.runs.append(child)
            elif tag == "notes":
                self.notes += [line.strip() for line in (child.text or "").splitlines() if line.strip()]
            elif child.get("id"):
                self.parts[child.get("id", "")] = child

    def include(self, href: str) -> None:
        name = href.replace("\\", "/").split("/")[-1]
        if not name or name in self.seen or name in ("Cells.xml", "Networks.xml", "Simulation.xml", "Channels.xml", "Synapses.xml", "Inputs.xml", "PyNN.xml", "NeuroMLCoreDimensions.xml",
                                                     "NeuroMLCoreCompTypes.xml", "NeuroML2CoreTypes.xml"):
            return
        self.seen.add(name)
        text = self.beside(href) if self.beside else None
        if text is None:
            self.missing.append(name)
        else:
            self.read(text, name)

    def part(self, name: str, what: str) -> ElementTree.Element:
        if name not in self.parts:
            more = f" It may be in {', '.join(self.missing[:4])}: keep the files in one folder, or open them together." if self.missing else ""
            raise ValueError(f"The {what} '{name}' is not in this file.{more}")
        return self.parts[name]


OPERATORS = {".lt.": "<", ".gt.": ">", ".leq.": "<=", ".geq.": ">=", ".eq.": "==", ".neq.": "!=", ".and.": " and ", ".or.": " or "}


class _Cell:
    """One cell type as a neuron in Neuro."""

    def __init__(self, library: _Library, element: ElementTree.Element, name: str, temperature: Optional[float]):
        self.library, self.e, self.kind, self.heat = library, element, _tag(element), temperature
        self.sketch = Sketch(name)
        self.scale = 1.0                                  # pA or nS times scale is what the equations need
        self.unit = "nS"
        self.notes: List[str] = []
        self.taken: Set[str] = set()
        self.settled: Dict[str, Tuple[str, ...]] = {}
        method = {"cell": self.cell, "pointCellCondBased": self.populations, "spikeGenerator": self.metronome, "spikeArray": self.list_of_spikes}.get(self.kind)
        if method:
            method()
        elif self.kind in POINT:
            self.point()
        else:
            raise _refuse(NOT_HERE.get(self.kind, f"the cell type {self.kind}"))

    def q(self, key: str, kind: str, default: Optional[str] = None) -> float:
        return _measure(self.e.get(key, default), kind, f"{key} of {self.e.get('id')}")

    def point(self) -> None:
        s, k = self.sketch, self.kind
        if k.startswith("iafTau"):
            s.rates = {"v": "(rest - v) / tau + I"}
            s.params = {"rest": self.q("leakReversal", "voltage"), "limit": self.q("thresh", "voltage"), "back": self.q("reset", "voltage"), "tau": self.q("tau", "time")}
        elif k in ("iafCell", "iafRefCell"):
            s.rates = {"v": "(g * (rest - v) + I) / C"}
            s.params = {"C": self.q("C", "capacitance"), "g": self.q("leakConductance", "conductance"), "rest": self.q("leakReversal", "voltage"), "limit": self.q("thresh", "voltage"),
                        "back": self.q("reset", "voltage")}
        if k.startswith("iaf"):
            s.start, s.level, s.then = {"v": s.params["rest"]}, "limit", [("v", "back")]
            if "Ref" in k:
                s.params["rests"] = self.q("refract", "time")
                s.pause = "rests"
        elif k == "izhikevichCell":
            s.rates = {"v": "0.04 * v**2 + 5 * v + 140 - u + I", "u": "a * (b * v - u)"}
            s.params = {**{x: self.q(x, "none") for x in "abcd"}, "peak": self.q("thresh", "voltage")}
            s.start = {"v": self.q("v0", "voltage"), "u": self.q("v0", "voltage") * s.params["b"]}
            s.level, s.then = "peak", [("v", "c"), ("u", "u + d")]
        elif k == "izhikevich2007Cell":
            s.rates = {"v": "(k * (v - vr) * (v - vt) - u + I) / C", "u": "a * (b * (v - vr) - u)"}
            s.params = {"C": self.q("C", "capacitance"), "k": self.q("k", "conductance per voltage"), "vr": self.q("vr", "voltage"), "vt": self.q("vt", "voltage"), "a": self.q("a", "rate"),
                        "b": self.q("b", "conductance"), "c": self.q("c", "voltage"), "d": self.q("d", "current"), "vpeak": self.q("vpeak", "voltage")}
            s.start = {"v": self.q("v0", "voltage"), "u": 0.0}
            s.level, s.then = "vpeak", [("v", "c"), ("u", "u + d")]
        elif k == "adExIaFCell":
            s.rates = {"v": "(gL * (EL - v) + gL * delT * exp((v - VT) / delT) - w + I) / C", "w": "(a * (v - EL) - w) / tau_w"}
            s.params = {"C": self.q("C", "capacitance"), "gL": self.q("gL", "conductance"), "EL": self.q("EL", "voltage"), "VT": self.q("VT", "voltage"), "delT": self.q("delT", "voltage"),
                        "a": self.q("a", "conductance"), "b": self.q("b", "current"), "tau_w": self.q("tauw", "time"), "limit": self.q("thresh", "voltage"), "back": self.q("reset", "voltage")}
            s.start = {"v": s.params["EL"], "w": 0.0}
            s.level, s.then = "limit", [("v", "back"), ("w", "w + b")]
            if self.q("refract", "time"):
                s.params["rests"] = self.q("refract", "time")
                s.pause = "rests"
        elif k.startswith("fitzHugh"):
            old = k == "fitzHughNagumoCell"
            s.rates = {"v": "(v - v**3 / 3 - w + drive + I) / 1000", "w": "0.08 * (v + 0.7 - 0.8 * w) / 1000" if old else "phi * (v + a - b * w) / 1000"}
            s.params = {"drive": self.q("I", "none"), **({} if old else {x: self.q(x, "none") for x in ("a", "b", "phi")})}
            s.start = {"v": 0.0 if old else self.q("V0", "none"), "w": 0.0 if old else self.q("W0", "none")}
            s.level = "1"
            self.notes.append("This model has no units. NeuroML counts its time in seconds, so its equations are divided by 1000 here.")
        self.no_inside()

    def no_inside(self) -> None:
        for child in self.e:
            if _tag(child) not in ("notes", "property", "annotation"):
                raise _refuse(NOT_HERE.get(_tag(child), f"{_tag(child)} inside {self.e.get('id')}"))

    def metronome(self) -> None:
        self.sketch.rates, self.sketch.params, self.sketch.start = {"v": "1 / period + 0 * I"}, {"period": self.q("period", "time")}, {"v": 0.0}
        self.sketch.level, self.sketch.then = "1", [("v", "0")]
        self.notes.append(f"{self.e.get('id')} only sends spikes, one every {number(self.q('period', 'time'))} ms. Its v is how far it is on the way to the next one.")

    def list_of_spikes(self) -> None:
        times = sorted(_measure(x.get("time"), "time", "The time of a spike") for x in self.e if _tag(x) == "spike")
        if not 0 < len(times) <= 40:
            raise _refuse("a long list of spike times" if times else "a list of spikes that is empty")
        following = "1e+09"
        for n in range(len(times) - 1, -1, -1):
            following = f"where(sent < {n + 0.5}, {number(times[n])}, {following})"
        self.sketch.rates, self.sketch.helpers, self.sketch.start = {"v": "1 + 0 * I", "sent": "0"}, {"following": following}, {"v": 0.0, "sent": 0.0}
        self.sketch.level, self.sketch.then = "following", [("sent", "sent + 1")]
        self.notes.append(f"{self.e.get('id')} only sends spikes, at the times in its list. Its v is the time in ms.")

    # -- ion channels -----------------------------------------------------------------------------------

    def cell(self) -> None:
        body = {_tag(x): x for x in self.e}
        for key, tag in (("morphology", "morphology"), ("biophysicalProperties", "biophysicalProperties")):
            if tag not in body and self.e.get(key):
                body[tag] = self.library.part(self.e.get(key, ""), key)
        if "morphology" not in body or "biophysicalProperties" not in body:
            raise ValueError(f"The cell '{self.e.get('id')}' needs a shape and its ion channels.")
        segments = [x for x in body["morphology"] if _tag(x) == "segment"]
        if len(segments) != 1:
            raise ValueError(f"The cell '{self.e.get('id')}' has {len(segments)} parts. A neuron in Neuro is one point, so NeuroLab can only take over cells with a single part. For its shape, open an SWC file "
                             "of the cell.")
        ends = {_tag(x): [float(x.get(a, "nan")) for a in ("x", "y", "z", "diameter")] for x in segments[0] if _tag(x) in ("proximal", "distal")}
        far = ends.get("distal", [math.nan] * 4)
        near = ends.get("proximal", far)
        long = math.dist(near[:3], far[:3])
        area = math.pi * far[3] ** 2 if long == 0 else math.pi * (near[3] + far[3]) / 2 * math.hypot(long, (near[3] - far[3]) / 2)
        if not area > 0:
            raise ValueError(f"The shape of the cell '{self.e.get('id')}' has no size.")
        self.scale, self.unit = float(f"{100.0 / area:.6g}"), "mS/cm2"
        self.notes.append(f"{self.e.get('id')} has {number(round(area, 1))} um2 of membrane. Conductances are in mS/cm2 and currents in uA/cm2, so its input was divided by that area.")
        inside = {_tag(x): x for x in body["biophysicalProperties"]}
        membrane = inside.get("membraneProperties")
        if membrane is None:
            raise _refuse("a cell with calcium pools" if "membraneProperties2CaPools" in inside else "a cell without a membrane")
        if any(_tag(x) == "species" for x in inside.get("intracellularProperties", ())):
            self.notes.append("How the calcium inside changes is left out: no channel that was taken over depends on it.")
        rows, level, first = [], 0.0, None
        for x in membrane:
            tag = _tag(x)
            if tag == "channelDensity":
                rows.append((x, _measure(x.get("condDensity"), "conductance per area", "condDensity"), _measure(x.get("erev"), "voltage", "erev")))
            elif tag == "channelPopulation":
                channel = self.library.part(x.get("ionChannel", ""), "ion channel")
                rows.append((x, _measure(x.get("number"), "none", "number") * _measure(channel.get("conductance"), "conductance", "conductance") * self.scale, _measure(x.get("erev"), "voltage", "erev")))
            elif tag == "spikeThresh":
                level = _measure(x.get("value"), "voltage", "spikeThresh")
            elif tag == "specificCapacitance":
                self.sketch.params["C"] = _measure(x.get("value"), "capacitance per area", "specificCapacitance")
            elif tag == "initMembPotential":
                first = _measure(x.get("value"), "voltage", "initMembPotential")
            elif tag not in ("notes", "property"):
                raise _refuse(NOT_HERE.get(tag, tag))
        self.membrane(rows, level, -65.0 if first is None else first)

    def populations(self) -> None:
        self.sketch.params["C"] = self.q("C", "capacitance")
        rows = []
        for x in self.e:
            if _tag(x) == "channelPopulation":
                channel = self.library.part(x.get("ionChannel", ""), "ion channel")
                rows.append((x, _measure(x.get("number"), "none", "number") * _measure(channel.get("conductance"), "conductance", "conductance"), _measure(x.get("erev"), "voltage", "erev")))
            elif _tag(x) not in ("notes", "property"):
                raise _refuse(NOT_HERE.get(_tag(x), _tag(x)))
        self.membrane(rows, self.q("thresh", "voltage"), self.q("v0", "voltage"))

    def fresh(self, name: str) -> str:
        out = safe_name(name, self.taken)
        self.taken.add(out)
        return out

    def membrane(self, rows: List[Tuple[ElementTree.Element, float, float]], level: float, first: float) -> None:
        s = self.sketch
        self.taken |= {"C"}
        s.start = {"v": first}
        ions = [x.get("ion", "") for x, _, _ in rows]
        flows = []
        for x, g, e in rows:
            ion, channel = x.get("ion", ""), self.library.part(x.get("ionChannel", ""), "ion channel")
            passive = not any(_tag(k).startswith("gate") for k in channel)
            tail = ion if ion and ion != "non_specific" and ions.count(ion) == 1 else "leak" if passive and "leak" not in self.taken else x.get("ionChannel", "x")
            if tail == "leak":
                self.taken.add("leak")
            strength, pull = self.fresh(f"g_{tail}"), self.fresh(f"E_{tail}")
            s.params[strength], s.params[pull] = g, e
            open_ = "".join(f" * {name}" + (f"**{n}" if n != 1 else "") for name, n in self.channel(channel, tail))
            flows.append(f"{strength}{open_} * (v - {pull})")
        s.rates = {"v": f"(I - {' - '.join(flows)}) / C" if flows else "I / C", **s.rates}
        s.level = number(level)
        helpers = [(k, read(f)) for k, f in s.helpers.items()]                  # the gates start where they settle at the first voltage
        for state, settled in self.settled.items():
            level_of = read(settled[0] if len(settled) == 1 else f"{settled[0]} / ({settled[0]} + {settled[1]})")
            at = compile_python("settled", ["v", *s.params], needed([level_of], helpers), [level_of])
            with np.errstate(all="ignore"):
                s.start[state] = round(float(np.ravel(at(np.array([first]), *[np.array([x]) for x in s.params.values()])[0])[0]), 9)

    def channel(self, channel: ElementTree.Element, tail: str) -> Iterator[Tuple[str, int]]:
        tag = _tag(channel)
        if tag not in ("ionChannelHH", "ionChannel", "ionChannelPassive"):
            raise _refuse(NOT_HERE.get(tag, f"the channel type {tag}"))
        for gate in channel:
            kind = _tag(gate)
            if kind in ("notes", "annotation", "property"):
                continue
            if not kind.startswith("gateHH"):
                raise _refuse(NOT_HERE.get(kind, f"{kind} in the channel {channel.get('id')}"))
            name = gate.get("id", "x")
            name = self.fresh(name if safe_name(name, ()) not in self.taken else f"{name}_{tail}")
            self.gate(gate, kind, name)
            yield name, int(_measure(gate.get("instances", "1"), "none", "instances"))

    def gate(self, gate: ElementTree.Element, kind: str, name: str) -> None:
        s, parts, faster = self.sketch, {}, 1.0
        for x in gate:
            tag = x.tag.rsplit("}", 1)[-1]
            if tag == "q10Settings":
                if x.get("type") == "q10Fixed":
                    faster *= _measure(x.get("fixedQ10"), "none", "fixedQ10")
                elif x.get("type") == "q10ExpTemp":
                    if self.heat is None:
                        raise ValueError("The channels depend on the temperature, but the network does not say how warm it is.")
                    faster *= _measure(x.get("q10Factor"), "none", "q10Factor") ** ((self.heat - _measure(x.get("experimentalTemp"), "temperature", "experimentalTemp")) / 10)
                else:
                    raise _refuse(f"the temperature rule {x.get('type')}")
            elif tag in ("forwardRate", "reverseRate", "steadyState", "timeCourse"):
                parts[tag] = x
            elif tag != "notes":
                raise _refuse(f"{tag} in the gate {name}")
        warm = ""
        if faster != 1:
            warm = self.fresh(f"warm_{name}")
            s.params[warm] = faster
        up = self.quantity(parts["forwardRate"], f"a_{name}") if "forwardRate" in parts else ""
        down = self.quantity(parts["reverseRate"], f"b_{name}") if "reverseRate" in parts else ""
        settles = self.quantity(parts["steadyState"], f"{name}_inf", {"alpha": up, "beta": down} if up and down else {}) if "steadyState" in parts else ""
        takes = self.quantity(parts["timeCourse"], f"tau_{name}", {**({"alpha": up, "beta": down} if up and down else {}), "rateScale": number(faster)}) if "timeCourse" in parts else ""
        if kind == "gateHHInstantaneous" and settles:
            s.helpers[name] = settles
            return
        times = f"{warm} * " if warm else ""
        if settles and takes:
            s.rates[name] = f"{times}({settles} - {name}) / {takes}"
        elif up and down and takes:
            settles = self.fresh(f"{name}_inf")
            s.helpers[settles] = f"{up} / ({up} + {down})"
            s.rates[name] = f"{times}({settles} - {name}) / {takes}"
        elif up and down and settles:
            s.rates[name] = f"{times}({settles} - {name}) * ({up} + {down})"
        elif up and down:
            s.rates[name] = f"{times}({up} * (1 - {name}) - {down} * {name})"
        else:
            raise ValueError(f"The gate {name} says too little about how it opens.")
        self.settled[name] = (settles,) if settles else (up, down)

    def quantity(self, x: ElementTree.Element, name: str, given: Optional[Mapping[str, str]] = None) -> str:
        """A rate, a level or a time that depends on the voltage, under a name of its own."""
        s, kind = self.sketch, x.get("type", "")
        name = self.fresh(name)
        if kind == "fixedTimeCourse":
            s.params[name] = _measure(x.get("tau"), "time", "tau")
            return name
        m = re.fullmatch(r"HH(Exp|Sigmoid|ExpLinear)(Rate|Variable)", kind)
        if m:
            top = _measure(x.get("rate"), "rate" if m.group(2) == "Rate" else "none", "rate")
            scale, away = _measure(x.get("scale"), "voltage", "scale"), _less("v", _measure(x.get("midpoint"), "voltage", "midpoint"))
            if m.group(1) == "Exp":
                f = f"{number(top)} * exp({_over(away, scale) if scale > 0 else _over(f'-{away}', -scale)})"
            else:
                bend = f"exp({_over(f'-{away}', scale) if scale > 0 else _over(away, -scale)})"
                f = f"{number(top)} / (1 + {bend})" if m.group(1) == "Sigmoid" else f"{number(top)} / exprel({bend[4:-1]})"
            s.helpers[name] = f
            return name
        if kind not in self.library.types:
            raise ValueError(f"The file uses {kind or 'a rate without a type'}, and does not say what it is." + (f" It may be in {', '.join(self.library.missing[:4])}." if self.library.missing else ""))
        self.own(x, self.library.types[kind], name, given or {})
        return name

    def own(self, x: ElementTree.Element, about: ElementTree.Element, name: str, given: Mapping[str, str]) -> None:
        """A rate with equations of its own, written in LEMS."""
        s = self.sketch
        if "Conc" in about.get("extends", ""):
            raise _refuse("channels that depend on calcium")
        if not re.fullmatch(r"base(Voltage(Conc)?Dep(Rate|Variable|Time)|HHRate|HHVariable)", about.get("extends", "")):
            raise _refuse(f"{about.get('name')}, which builds on {about.get('extends') or 'nothing'}")
        names: Dict[str, str] = {"v": "v", **given}
        if self.heat is not None:
            names["temperature"] = number(self.heat)
        for part in about:
            tag = _tag(part)
            if tag == "Constant":
                names[part.get("name", "")] = f"({number(_measure(part.get('value'), 'any', part.get('name', '')))})"
        for key in ("rate", "midpoint", "scale", *[p.get("name", "") for p in about if _tag(p) == "Parameter"]):
            if x.get(key):
                names[key] = f"({number(_measure(x.get(key), 'any', key))})"
        dynamics = next((p for p in about if _tag(p) == "Dynamics"), None)
        wanted = [p for p in (dynamics if dynamics is not None else ()) if _tag(p) in ("DerivedVariable", "ConditionalDerivedVariable")]
        if dynamics is None or len(wanted) != len([p for p in dynamics if isinstance(p.tag, str)]):
            raise _refuse(f"{about.get('name')}, which remembers something")
        done, last = 0, {"Rate": "r", "Time": "t"}.get(about.get("extends", "")[-4:], "x")
        while len(wanted) > done:                                               # in any order in the file
            before = done
            for p in wanted:
                key = p.get("name", "")
                if key in names:
                    continue
                cases = [(None, p.get("value", ""))] if _tag(p) == "DerivedVariable" else [(c.get("condition"), c.get("value", "")) for c in p if _tag(c) == "Case"]
                try:
                    said = [(c and self.insert(c, names), self.insert(f, names)) for c, f in cases]
                except KeyError:
                    continue
                if not said:
                    raise ValueError(f"{about.get('name')} has a choice without cases.")
                f = said[-1][1]
                for test, value in reversed(said[:-1]):
                    f = f"where({test}, {value}, {f})"
                if key != last and p.get("exposure") != last and re.fullmatch(r"[A-Za-z_]\w*|[-\d.e+]+", f):   # another name for the same thing
                    names[key] = f
                    done += 1
                    continue
                own = name if key == last or p.get("exposure") == last else self.fresh(f"{name}_{key.lower()}")
                s.helpers[own] = f
                names[key] = own
                done += 1
            if done == before:
                raise ValueError(f"{about.get('name')} uses something that NeuroLab does not know.")
        if name not in s.helpers:
            raise ValueError(f"{about.get('name')} does not say what it gives.")

    @staticmethod
    def insert(text: str, names: Mapping[str, str]) -> str:
        """The expression with its constants put in."""
        for old, new in OPERATORS.items():
            text = re.sub(re.escape(old), new, text, flags=re.I)
        plain = re.sub(r"\bln\s*\(", "log(", text.replace("^", "**")).strip()
        try:
            tree = ast.parse(plain, mode="eval")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            raise ValueError(f"I cannot read the expression '{text.strip()[:60]}'.") from None
        functions = {"exp", "log", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "abs"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in functions):
                raise _refuse(f"the function in '{text.strip()[:40]}'")
            if isinstance(n, ast.Name) and n.id not in functions and n.id not in names:
                raise KeyError(n.id)

        class Put(ast.NodeTransformer):
            def visit_Name(self, n: ast.Name) -> ast.AST:
                return ast.parse(names[n.id], mode="eval").body if n.id in names else n

            def visit_BinOp(self, n: ast.BinOp) -> ast.AST:                     # a scale of 1 ms is not worth a word
                self.generic_visit(n)
                if isinstance(n.right, ast.Constant) and n.right.value == 1 and isinstance(n.op, (ast.Mult, ast.Div)):
                    return n.left
                return n.right if isinstance(n.left, ast.Constant) and n.left.value == 1 and isinstance(n.op, ast.Mult) else n

        return ast.unparse(Put().visit(tree))


class _Network:
    """Populations, connections and inputs as lines of Neuro."""

    def __init__(self, library: _Library, net: ElementTree.Element, step: float):
        self.library, self.step = library, step
        self.lines: List[str] = []
        heat = net.get("temperature")
        self.heat = _measure(heat, "temperature", "temperature") if heat else None
        self.cells: Dict[str, _Cell] = {}
        self.notes: List[str] = []
        self.size: Dict[str, int] = {}
        self.of: Dict[str, str] = {}
        self.latest = 0.0
        self.alone: Set[str] = set()
        wires: List[Tuple[str, str, List[Tuple[int, int, float, float]], str]] = []
        pushes: List[Tuple[str, List[int], str, float]] = []
        for x in net:
            tag = _tag(x)
            if tag in ("population", "populationList"):
                name = x.get("id", "")
                spots = [k for k in x if _tag(k) == "instance"]
                self.size[name] = len(spots) or int(_measure(x.get("size", "1"), "none", "size"))
                self.of[name] = x.get("component", "")
                if not 1 <= self.size[name] <= 100_000:
                    raise ValueError(f"The population {name} has {self.size[name]} cells.")
        for x in net:
            tag = _tag(x)
            if tag == "projection":
                a, b = x.get("presynapticPopulation", ""), x.get("postsynapticPopulation", "")
                rows = []
                for c in x:
                    if _tag(c) not in ("connection", "connectionWD"):
                        continue
                    rows.append((self.seat(c.get("preCellId", ""))[1], self.seat(c.get("postCellId", ""))[1], _measure(c.get("weight", "1"), "none", "weight"), _measure(c.get("delay", "0ms"), "time", "delay")))
                if rows:
                    wires.append((a, b, rows, x.get("synapse", "")))
            elif tag in ("synapticConnection", "synapticConnectionWD"):
                (a, i), (b, j) = self.seat(x.get("from", "")), self.seat(x.get("to", ""))
                wires.append((a, b, [(i, j, _measure(x.get("weight", "1"), "none", "weight"), _measure(x.get("delay", "0ms"), "time", "delay"))], x.get("synapse", "")))
            elif tag == "explicitInput":
                a, i = self.seat(x.get("target", ""))
                pushes.append((a, [i], x.get("input", ""), 1.0))
            elif tag == "inputList":
                for c in x:
                    if _tag(c) in ("input", "inputW"):
                        a, i = self.seat(c.get("target", ""))
                        weight = _measure(c.get("weight", "1"), "none", "weight")
                        same = next((p for p in pushes if p[0] == a and p[2] == x.get("component") and p[3] == weight and i not in p[1]), None)
                        if same:
                            same[1].append(i)
                        else:
                            pushes.append((a, [i], x.get("component", ""), weight))
            elif tag in ("electricalProjection", "electricalConnection", "continuousProjection", "continuousConnection"):
                raise _refuse("electrical synapses" if tag.startswith("el") else "synapses without spikes")
            elif tag not in ("population", "populationList", "notes", "annotation", "property", "space", "region", "extracellularProperties"):
                raise _refuse(f"{tag} in its network")
        self.build(wires, pushes)

    def seat(self, text: str) -> Tuple[str, int]:
        """``../iafCells/2/iaf`` and ``iafCells[2]`` are both the third cell of iafCells."""
        m = re.fullmatch(r"(?:\.\./)*([A-Za-z_]\w*)\[(\d+)\](?:/.*)?", text) or re.fullmatch(r"(?:\.\./)*([A-Za-z_]\w*)/(\d+)(?:/.*)?", text)
        if not m or m.group(1) not in self.size:
            raise ValueError(f"I cannot find the cell '{text[:60]}' in the network.")
        if int(m.group(2)) >= self.size[m.group(1)]:
            raise ValueError(f"The network names cell {m.group(2)} of {m.group(1)}, which has only {self.size[m.group(1)]}.")
        return m.group(1), int(m.group(2))

    def build(self, wires: List[Any], pushes: List[Any]) -> None:
        alone = self.alone                                                      # populations whose cells are not all treated alike
        plans = []
        for a, b, rows, synapse in wires:
            pairs, na, nb = {(i, j) for i, j, _, _ in rows}, self.size[a], self.size[b]
            same = len({(w, d) for _, _, w, d in rows}) == 1 and len(pairs) == len(rows)
            whole = same and (len(pairs) == na * nb and a != b or a == b and pairs == {(i, j) for i in range(na) for j in range(nb) if i != j})
            twins = same and a != b and na == nb and pairs == {(i, i) for i in range(na)} and na > 1
            plans.append((a, b, rows, synapse, "whole" if whole else "twins" if twins else ""))
            if not whole and not twins:
                alone |= {a, b}
        for a, seats, _, _ in pushes:
            if len(seats) != self.size[a]:
                alone.add(a)
        big = [p for p in alone if self.size[p] > MOST_SINGLE]
        if big:
            raise ValueError(f"The network connects or pushes single cells of {big[0]}, which has {self.size[big[0]]}. NeuroLab can write such lists for up to {MOST_SINGLE} cells of a kind.")
        names: Dict[str, List[str]] = {}
        taken: Set[str] = set()
        kinds: Dict[str, str] = {}
        extra: Dict[str, List[Tuple[str, str]]] = {}

        def fresh(name: str) -> str:
            out = safe_name(name[:30], taken)
            taken.add(out)
            return out

        for pop in self.size:
            part = self.of[pop]
            element = self.library.part(part, "cell")
            if part not in kinds and _tag(element) != "spikeGeneratorPoisson":
                kinds[part] = fresh(part)
                self.cells[part] = _Cell(self.library, element, kinds[part], self.heat)
                self.notes += self.cells[part].notes
        for pop, size in self.size.items():
            split = pop in alone and size > 1
            names[pop] = [fresh(f"{pop}_{i}") for i in range(size)] if split else [fresh(pop)]
            element = self.library.part(self.of[pop], "cell")
            shown = names[pop] if split else [names[pop][0] + (f"[{size}]" if size > 1 else "")]
            if _tag(element) == "spikeGeneratorPoisson":
                rate = _measure(element.get("averageRate"), "rate", "averageRate") * 1000
                self.lines.append(f"source {', '.join(shown)} at {number(rate)} Hz")
            else:
                self.lines.append(f"cell {kinds[self.of[pop]]} {', '.join(shown)}")
        for a, seats, name, weight in pushes:
            cell = self.cells.get(self.of[a])
            if cell is None:
                raise _refuse("input into something that only sends spikes")
            who = names[a] if a not in alone or self.size[a] == 1 else [names[a][i] for i in sorted(seats)]
            self.push(self.library.part(name, "input"), who, cell, weight, a, extra)
        for a, b, rows, synapse, way in plans:
            if way:
                for x in names[a]:
                    for y in names[b]:
                        if x != y or a == b:
                            self.wire(x, y, synapse, rows[0][2], rows[0][3], b, " one to one" if way == "twins" else "")
            else:
                for i, j, w, d in rows:
                    self.wire(names[a][i if a in alone and self.size[a] > 1 else 0], names[b][j if b in alone and self.size[b] > 1 else 0], synapse, w, d, b, "")
        if len(self.lines) > MOST_LINES:
            raise ValueError(f"The network has {len(self.lines)} single connections and inputs. NeuroLab can write up to {MOST_LINES} one by one.")
        for part, more in extra.items():
            s = self.cells[part].sketch
            s.rates = {k: re.sub(r"\bI\b", "(I + " + " + ".join(n for n, _ in more) + ")", f) if k == "v" else f for k, f in s.rates.items()}
            s.rates["clock"], s.start["clock"] = "1", 0.0
            s.helpers = {**s.helpers, **dict(more)}

    def push(self, x: ElementTree.Element, who: List[str], cell: _Cell, weight: float, pop: str, extra: Dict[str, List[Tuple[str, str]]]) -> None:
        tag = _tag(x).removesuffix("DL")
        no_units = _tag(x).endswith("DL")
        if tag == "compoundInput":
            for k in x:
                if _tag(k) != "notes":
                    self.push(k, who, cell, weight, pop, extra)
            return
        if tag not in ("pulseGenerator", "sineGenerator", "rampGenerator"):
            if tag == "poissonFiringSynapse":
                rate = _measure(x.get("averageRate"), "rate", "averageRate") * 1000
                self.lines += [f"rain on {w} at {number(rate)} Hz {self.synapse(x.get('synapse', ''), weight, cell)[1]}" for w in who]
                return
            raise _refuse(NOT_HERE.get(tag, f"the input {tag}"))
        if cell.kind in ("spikeGenerator", "spikeArray"):
            raise _refuse("input into something that only sends spikes")
        kind, scale = "none" if no_units else "current", weight * (1.0 if no_units else cell.scale)
        begin, last = _measure(x.get("delay"), "time", "delay"), _measure(x.get("duration"), "time", "duration")
        end = begin + last
        if last < 1e6:
            self.latest = max(self.latest, end)
        size = lambda key: _measure(x.get(key, "0"), kind, key) * scale  # noqa: E731
        span = f"from {number(begin)} to {number(end)} ms" if last < 1e6 else f"from {number(begin)} ms"
        if tag == "pulseGenerator":
            self.lines += [f"push {w} with {number(size('amplitude'))} {span}" for w in who]
        elif tag == "rampGenerator" and not size("startAmplitude") and not size("baselineAmplitude"):
            self.lines += [f"push {w} with {number(size('finishAmplitude'))} {span} as a ramp" for w in who]
        else:
            if [p for p in self.of if self.of[p] == self.of[pop]] != [pop] or len(who) != (self.size[pop] if len(who) > 1 else 1) or self.size[pop] > 1 and pop in self.alone and len(who) == 1:
                raise _refuse("a wave or ramp into some cells of a kind and not into others")
            more = extra.setdefault(self.of[pop], [])
            name = safe_name(x.get("id") or tag, [n for n, _ in more] + list(cell.sketch.params) + list(cell.sketch.rates) + list(cell.sketch.helpers))
            if tag == "sineGenerator":
                phase, period = _measure(x.get("phase", "0"), "none", "phase"), _measure(x.get("period"), "time", "period")
                f = f"{number(size('amplitude'))} * sin({number(phase) + ' + ' if phase else ''}2 * pi * (clock - {number(begin)}) / {number(period)})"
                rest = 0.0
            else:
                rest = size("baselineAmplitude")
                f = f"{number(size('startAmplitude'))} + {number(size('finishAmplitude') - size('startAmplitude'))} * (clock - {number(begin)}) / {number(last)}"
            more.append((name, f"where(clock >= {number(begin)} and clock < {number(end)}, {f}, {number(rest)})"))
            self.notes.append(f"The input {name} is written into the neuron, because it has a form of its own.")

    def synapse(self, name: str, weight: float, cell: _Cell) -> Tuple[bool, str]:
        x = self.library.part(name, "synapse")
        tag = _tag(x)
        if tag not in ("expOneSynapse", "expTwoSynapse", "alphaSynapse"):
            raise _refuse(NOT_HERE.get(tag, f"the synapse {tag}"))
        if cell.kind not in ("iafCell", "iafRefCell", "izhikevich2007Cell", "adExIaFCell", "pointCellCondBased", "cell"):
            raise _refuse(f"synapses on a {cell.kind}")
        erev, strength = _measure(x.get("erev"), "voltage", "erev"), _measure(x.get("gbase"), "conductance", "gbase") * weight * cell.scale
        if tag == "expOneSynapse":
            shape = f"fade {number(_measure(x.get('tauDecay'), 'time', 'tauDecay'))} ms"
        elif tag == "alphaSynapse":                                            # rise and decay alike: two times that are nearly the same
            tau = _measure(x.get("tau"), "time", "tau")
            shape = f"fade {number(tau * 1.005)} ms rise {number(tau * 0.995)} ms"
        else:
            rise, fade = sorted((_measure(x.get("tauRise"), "time", "tauRise"), _measure(x.get("tauDecay"), "time", "tauDecay")))
            shape = f"fade {number(fade)} ms" + (f" rise {number(rise)} ms" if rise else "")
        return erev >= -55, f"strength {number(strength)} {cell.unit} toward {number(erev)} {shape}"

    def wire(self, a: str, b: str, synapse: str, weight: float, delay: float, target: str, how: str) -> None:
        cell = self.cells.get(self.of[target])
        if cell is None or cell.kind in ("spikeGenerator", "spikeArray"):
            raise _refuse("connections to something that only sends spikes")
        lifts, words = self.synapse(synapse, weight, cell)
        self.lines.append(f"{a} {'->' if lifts else '-|'} {b} {words} delay {number(max(delay, self.step))} ms{how}")


def _beside(folder: Path) -> Callable[[str], Optional[str]]:
    """Files next to the first one. Nothing outside the folder is opened, except that ../ may lead to a neighbour of it."""
    top = folder.resolve().parent

    def look(href: str) -> Optional[str]:
        if re.match(r"[A-Za-z][\w+.-]*:", href) or href.startswith(("/", "\\", "~")):
            return None
        path = (folder / href).resolve()
        if top not in path.parents or not path.is_file() or path.suffix.lower() not in (".nml", ".xml") or path.stat().st_size > LARGEST:
            return None
        return path.read_text(encoding="utf-8-sig", errors="replace")

    return look


def read_neuroml(text: str, name: str, folder: Optional[Path] = None, others: Optional[Mapping[str, str]] = None) -> Arrived:
    """The file as a program in Neuro. FOLDER or OTHERS hold the files that it includes."""
    given = dict(others or {})
    library = _Library(_beside(folder) if folder is not None else (lambda href: given.get(href.replace("\\", "/").split("/")[-1])))
    library.read(text, name)
    notes: List[str] = []
    total, step, target = 0.0, 0.025, ""
    if library.runs:
        run = library.runs[0]
        total, step, target = _measure(run.get("length"), "time", "length"), _measure(run.get("step"), "time", "step"), run.get("target", "")
    if 0 < step < 0.02:
        notes.append(f"The file asks for steps of {number(step)} ms. NeuroLab's steps are more exact (Runge-Kutta), so 0.02 ms is enough.")
    step = min(max(step, 0.02), 0.05)
    about = [*library.notes]
    if library.networks:
        net = library.parts.get(target, library.networks[0])
        about += [line.strip() for x in net if _tag(x) == "notes" for line in (x.text or "").splitlines() if line.strip()]
        made = _Network(library, net, step)
        if len(library.networks) > 1:
            notes.append(f"The file holds {len(library.networks)} networks. This is {net.get('id')}.")
        lines, sketches, notes = made.lines, [c.sketch for c in made.cells.values()], notes + made.notes
        total = total or max(300.0, 1.25 * made.latest)
    else:
        cells, sketches, lines, taken, why = {}, [], [], set(), ""                 # type: ignore[var-annotated]
        for part, x in library.parts.items():
            if _tag(x) not in POINT and _tag(x) not in ("pinskyRinzelCA3Cell", "cell2CaPools"):
                continue
            kind = safe_name(part[:30], taken)
            taken.add(kind)
            try:
                cells[part] = _Cell(library, x, kind, 273.15 + 6.3)
            except ValueError as error:
                why = str(error)
                notes.append(f"{part} was left out. {why}")
                continue
            notes += cells[part].notes
            seat = safe_name(f"{kind}_1", taken)
            taken.add(seat)
            sketches.append(cells[part].sketch)
            lines.append(f"cell {kind} {seat}")
        if not cells:
            holds = sorted({_tag(x) for x in library.parts.values()})
            if library.missing and not why:
                raise ValueError(f"This file needs {', '.join(library.missing[:4])}, which I cannot find. Keep the files in one folder, or open them together.")
            raise ValueError(why or f"There is no cell in this file, only {', '.join(holds[:4]) or 'nothing I know'}. Open the file of the network or the cell that uses it.")
        notes.append("The file holds no input. Push a neuron to see it work.")
        total = total or 300.0
    label = re.sub(r"[^A-Za-z0-9._ -]", "", name)
    rest = lambda dt: [*lines, f"run {number(min(total, 60_000.0))} ms", f"step {number(dt)} ms"]  # noqa: E731
    return finished(name, "NeuroML", written(sketches, about[:8], f"From the NeuroML file {label}", rest, step, notes), notes)
