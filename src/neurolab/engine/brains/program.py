"""A brain that you can program.

    from neurolab import Brain

    brain = Brain("rest")
    v1 = brain["left pericalcarine"]
    v1.excite = 4.0                              # change a region
    brain.connect("left thalamus", v1, 0.9)      # change the wiring

    @brain.every(20)                             # your own rule, every 20 ms of brain time
    def calm(t):
        v1.input = -80 if v1.rhythm(8, 12) > 2 else 0

    result = brain.run(5000)

It is the same model as ``lab sim brain`` and gives the same numbers when you
change nothing. The difference is that every value may change while it runs, for
each region by itself, and that your own code can read the activity and act on
it. Whatever :mod:`brain` says about what is real and what is a sketch holds
here too.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple, Union

import numpy as np

from . import brain as B
from ..recording import Recording, Trace

MODEL = ("excite", "inhibit", "tempo", "drive", "noise")
Rule = Callable[..., Any]


class Area:
    """One region of a :class:`Brain`. Read it with ``v`` and ``rate``, change it by setting its values."""

    __slots__ = ("_brain", "index")

    def __init__(self, brain: "Brain", index: int):
        object.__setattr__(self, "_brain", brain)
        object.__setattr__(self, "index", index)

    def __repr__(self) -> str:
        return f"<{self.title}: {self.v:+.2f} mV, {self.rate:.2f} spikes/s>"

    def __setattr__(self, name: str, value: Any) -> None:
        if not hasattr(type(self), name):
            raise AttributeError(f"A region has no '{name}'. You can set: excite, inhibit, tempo, drive, noise and input.")
        object.__setattr__(self, name, value)

    @property
    def id(self) -> str:
        return B.regions()[self.index].id

    @property
    def title(self) -> str:
        return B.regions()[self.index].title

    @property
    def role(self) -> str:
        """What the region is known for."""
        return B.roles().get(B.regions()[self.index].name, "")

    # what it does now
    @property
    def v(self) -> float:
        """Its activity now, in mV: what an electrode on it would follow."""
        return float(self._brain._volts[self.index])

    @property
    def rate(self) -> float:
        """The mean firing rate of its main neurons now, in spikes per second."""
        return float(self._brain._fired[self.index])

    def recent(self, ms: float = 1000.0) -> np.ndarray:
        """Its activity over the last ``ms``, one value for each millisecond, oldest first."""
        return self._brain._recent(self.index, ms)

    def rhythm(self, low: float, high: float, window: float = 1000.0) -> float:
        """How strong its waves between two frequencies are now, in mV."""
        return self._brain._rhythm(self.index, low, high, window)

    # what you can change
    def _get(self, name: str) -> float:
        return float(self._brain._own[name][self.index])

    def _set(self, name: str, value: Any) -> None:
        self._brain._put(name, [self.index], value)

    excite = property(lambda s: s._get("excite"), lambda s, x: s._set("excite", x), doc="strength of excitation, in mV")
    inhibit = property(lambda s: s._get("inhibit"), lambda s, x: s._set("inhibit", x), doc="strength of inhibition, in mV")
    tempo = property(lambda s: s._get("tempo"), lambda s, x: s._set("tempo", x), doc="speed of its circuit")
    drive = property(lambda s: s._get("drive"), lambda s, x: s._set("drive", x), doc="steady input, in 1/s")
    noise = property(lambda s: s._get("noise"), lambda s, x: s._set("noise", x), doc="random input, in 1/s")
    input = property(lambda s: s._get("input"), lambda s, x: s._set("input", x), doc="your own extra input, in 1/s; zero at the start")

    def poke(self, strength: float = 250.0, start: float = 0.0, length: float = 100.0) -> "Area":
        """Extra input for a while. ``start`` counts from now."""
        self._brain._pokes.append((self.index, self._brain.t + float(start), self._brain.t + float(start) + float(length), float(strength)))
        return self

    def silence(self) -> "Area":
        """Switch the region off, as if it were removed."""
        self._brain._alive[self.index] = 0.0
        self._brain._dirty = True
        return self

    def wake(self) -> "Area":
        self._brain._alive[self.index] = 1.0
        self._brain._dirty = True
        return self

    def replace(self, rule: Optional[Callable[[float, float], float]]) -> "Area":
        """Let your own function stand in for the region. It gets the time (ms) and what the region hears, and returns a firing rate (0 to 5)."""
        if rule is None:
            self._brain._stand_in.pop(self.index, None)
        else:
            self._brain._stand_in[self.index] = rule
        return self

    def listens_to(self) -> Dict[str, float]:
        """The regions that send to this one, strongest first."""
        row = self._brain.wiring[self.index]
        return {B.regions()[j].id: round(float(row[j]), 4) for j in np.argsort(-row) if row[j] > 0}


class Areas(list):
    """Several regions. Setting a value sets it for all of them."""

    def __setattr__(self, name: str, value: Any) -> None:
        if name in (*MODEL, "input"):
            for area in self:
                setattr(area, name, value)
        else:
            raise AttributeError(f"Regions have no '{name}'. You can set: excite, inhibit, tempo, drive, noise and input.")

    @property
    def v(self) -> np.ndarray:
        return np.array([a.v for a in self])

    @property
    def rate(self) -> np.ndarray:
        return np.array([a.rate for a in self])

    def silence(self) -> "Areas":
        for a in self:
            a.silence()
        return self

    def wake(self) -> "Areas":
        for a in self:
            a.wake()
        return self

    def poke(self, strength: float = 250.0, start: float = 0.0, length: float = 100.0) -> "Areas":
        for a in self:
            a.poke(strength, start, length)
        return self


class Brain:
    """76 regions, their wiring, and your rules.

    ``state``   rest, alert, sleep or seizure
    ``wiring``  a 76 x 76 matrix (row = listener, column = sender) instead of the built-in sketch
    ``params``  any parameter of ``lab sim brain``: coupling, drive, back, noise, excite, inhibit, tempo, speed
    """

    MEMORY = 4096     # milliseconds of activity that rules can look back on

    def __init__(self, state: str = "rest", wiring: Optional[np.ndarray] = None, seed: int = 1, **params: float):
        self.state, self.seed, self.dt = state, int(seed), 1.0
        p = self.params = B.resolve(state, params)
        if p["tempo"] <= 0 or p["speed"] <= 0 or p["noise"] < 0:
            raise ValueError("tempo and speed must be positive, and noise not negative")
        self.n = n = len(B.regions())
        self.wiring = B.sketch_connectome() if wiring is None else np.array(wiring, dtype=float)
        if self.wiring.shape != (n, n):
            raise ValueError(f"the wiring must be {n} x {n}")
        self._sketch = wiring is None
        self._total = max(self.wiring.sum(axis=1).mean(), 1e-12)     # as `balance` does, once, so that a new link adds to the rest
        self._own = {k: np.full(n, p[k]) for k in ("excite", "inhibit", "tempo", "noise")}
        self._own["drive"] = p["drive"] + p["back"] * B.back_to_front()
        self._own["input"] = np.zeros(n)
        self._alive = np.ones(n)
        self._pokes: List[Tuple[int, float, float, float]] = []
        self._stand_in: Dict[int, Callable[[float, float], float]] = {}
        self._rules: List[Tuple[float, Rule, str]] = []
        self._volts, self._fired = np.zeros(n), np.zeros(n)
        self._memory = np.zeros((self.MEMORY, n))
        self._head = 0
        self._dirty = True
        self._ready = False
        self._stopped = False
        self.t = 0.0
        self.said: List[Tuple[float, str]] = []

    def __repr__(self) -> str:
        return f"<Brain '{self.state}': {self.n} regions, {int((self.wiring > 0).sum())} connections, t = {self.t:g} ms>"

    # -- regions ---------------------------------------------------------------------------------------

    def __getitem__(self, name: Union[str, int, Area, Sequence[Any]]) -> Any:
        """``brain["left thalamus"]``, ``brain["v1"]``, ``brain[12]``, or several: ``brain["occipital"]``, ``brain["left"]``."""
        if isinstance(name, Area):
            return name
        if isinstance(name, (int, np.integer)):
            return Area(self, range(self.n)[int(name)])
        if isinstance(name, str):
            many = self._group(name)
            return Areas(Area(self, i) for i in many) if many else Area(self, B.find_region(name).index)
        return Areas(self[x] for x in name)

    def __iter__(self) -> Iterator[Area]:
        return (Area(self, i) for i in range(self.n))

    def __len__(self) -> int:
        return self.n

    @staticmethod
    def _group(name: str) -> List[int]:
        words = name.strip().lower().replace("-", " ").split()
        side = {"left": "L", "right": "R"}.get(words[0]) if words else None
        rest = " ".join(words[1:] if side else words)
        lobes = {r.lobe.lower() for r in B.regions()}
        if rest not in ("", "all", "cortex", "everything") and rest not in lobes:
            return []
        return [r.index for r in B.regions() if (side is None or r.side == side)
                and (rest in ("", "all", "everything") or r.lobe.lower() == rest or (rest == "cortex" and r.lobe != "Deep"))]

    def _where(self, name: Any) -> List[int]:
        found = self[name]
        return [found.index] if isinstance(found, Area) else [a.index for a in found]

    # -- wiring ----------------------------------------------------------------------------------------

    def connect(self, sender: Any, listener: Any, strength: float = 0.5, both: bool = False) -> "Brain":
        """Make, change or (with 0) remove a connection. The strongest built-in tracts have a strength of 1."""
        if not (np.isfinite(strength) and strength >= 0):
            raise ValueError("strength must be zero or more")
        for i in self._where(listener):
            for j in self._where(sender):
                if i != j:
                    self.wiring[i, j] = strength
                    if both:
                        self.wiring[j, i] = strength
        self._sketch = False
        self._dirty = True
        return self

    def disconnect(self, a: Any, b: Any) -> "Brain":
        """Cut every connection between two regions or groups, in both directions: ``brain.disconnect("left", "right")``."""
        x, y = self._where(a), self._where(b)
        self.wiring[np.ix_(x, y)] = 0.0
        self.wiring[np.ix_(y, x)] = 0.0
        self._sketch = False
        self._dirty = True
        return self

    # -- rules -----------------------------------------------------------------------------------------

    def every(self, ms: float = 10.0) -> Callable[[Rule], Rule]:
        """Run a function again and again while the brain runs. It may take the time in ms, or nothing."""
        if not ms >= 1:
            raise ValueError("a rule can run at most once a millisecond")

        def add(rule: Rule) -> Rule:
            self._rules.append((float(round(ms)), rule, getattr(rule, "__name__", "rule")))
            return rule

        return add

    def at(self, ms: float) -> Callable[[Rule], Rule]:
        """Run a function once, at a given time."""
        def add(rule: Rule) -> Rule:
            self._rules.append((-float(round(ms)) - 1, rule, getattr(rule, "__name__", "rule")))
            return rule

        return add

    def poke(self, where: Any, strength: float = 250.0, start: float = 0.0, length: float = 100.0) -> "Brain":
        """Extra input to one region or several, for a while: ``brain.poke("occipital")`` is ``brain["occipital"].poke()``."""
        self[where].poke(strength, start, length)
        return self

    def silence(self, where: Any) -> "Brain":
        """Take a region out. ``wake`` brings it back."""
        self[where].silence()
        return self

    def wake(self, where: Any) -> "Brain":
        self[where].wake()
        return self

    def say(self, text: str) -> None:
        """Write a line on the time axis, such as "stimulation on"."""
        self.said.append((self.t, str(text)))

    def stop(self) -> None:
        """End the run from inside a rule."""
        self._stopped = True

    def _put(self, name: str, where: Sequence[int], value: Any) -> None:
        value = float(value)
        if not np.isfinite(value) or (name == "tempo" and value <= 0) or (name in ("excite", "inhibit", "noise") and value < 0):
            raise ValueError(f"{name} cannot be {value:g}")
        self._own[name][list(where)] = value
        if name not in ("input", "drive"):
            self._dirty = True

    def _recent(self, i: int, ms: float) -> np.ndarray:
        k = max(1, min(int(round(ms)), self.MEMORY))
        return self._memory[(self._head - k + np.arange(k)) % self.MEMORY, i].copy()

    def _rhythm(self, i: int, low: float, high: float, window: float) -> float:
        x = self._recent(i, window)
        x = (x - x.mean()) * np.hanning(len(x))
        power = np.abs(np.fft.rfft(x)) ** 2 / (np.hanning(len(x)) ** 2).sum() / len(x) * 2
        f = np.fft.rfftfreq(len(x), 0.001)
        return float(np.sqrt(power[(f >= low) & (f <= high)].sum()))

    # -- the physics: the same steps as brain.simulate_brain, with every value free to change -------------

    def _prepare(self) -> None:
        n, own, h = self.n, self._own, self.dt / 1000.0
        w = self.wiring / self._total * self._alive[:, None] * self._alive[None, :]
        listener, sender = np.nonzero(w)
        self._weight = w[listener, sender]
        late = self._lag[listener, sender]
        self._reads = ((np.arange(self._depth)[:, None] - late) % self._depth) * n + sender
        self._heard, self._first = np.unique(listener, return_index=True) if len(listener) else (np.array([], dtype=int), np.array([], dtype=int))
        k = own["tempo"]
        a, b, big_a, big_b = B.RATE_E * k, B.RATE_I * k, own["excite"] * k, own["inhibit"] * k
        self._slow = np.array([a, a, b])
        self._gain = np.array([big_a * a, big_a * a, big_b * b]) / self._slow ** 2
        self._half_fade, self._fade = np.exp(-self._slow * h / 2), np.exp(-self._slow * h)
        self._jolt = big_a * a * own["noise"] * np.sqrt(h * 0.001)
        self._dirty = False

    def _begin(self) -> None:
        n = self.n
        self._lag = np.rint(B.distances() / self.params["speed"] / self.dt).astype(int)
        self._depth = int(self._lag.max()) + 1
        self._rng = np.random.default_rng(self.seed)
        self._y = np.array([np.full(n, 0.1), 18.0 + self._rng.uniform(-3, 3, n), 12.0 + self._rng.uniform(-3, 3, n)])
        self._z = np.zeros((3, n))
        self._incoming = np.zeros(n)
        self._history = np.tile(B.firing(self._y[1] - self._y[2]) * self._alive, self._depth)
        settle = int(round(min(2000.0 / float(self._own["tempo"].min()), 8000.0) / self.dt))
        self._step = -settle
        while self._step < 0:
            self._once()
        self._ready = True

    def _pull(self, state: np.ndarray, drive: np.ndarray) -> np.ndarray:
        out = B.firing(np.array([state[1] - state[2], state[0] * B.C1, state[0] * B.C3]))
        out[1] = drive + B.C2 * out[1]
        out[2] *= B.C4
        return out * self._gain

    def _once(self) -> None:
        if self._dirty:
            self._prepare()
        n, h, y, z = self.n, self.dt / 1000.0, self._y, self._z
        slot = self._step % self._depth
        volts = (y[1] - y[2]) * self._alive
        fired = B.firing(y[1] - y[2]) * self._alive
        if self._heard.size:
            self._incoming[:] = 0.0
            block = self._history
            block[slot * n:(slot + 1) * n] = fired
            self._incoming[self._heard] = np.add.reduceat(self._weight * block.take(self._reads[slot]), self._first)
        for i, rule in self._stand_in.items():
            r = float(np.clip(rule(max(self.t, 0.0), float(self._incoming[i])), 0.0, 2 * B.E0))
            fired[i] = r * self._alive[i]
            volts[i] = (B.V0 - np.log(max(2 * B.E0 / max(r, 1e-3) - 1, 1e-6)) / B.SLOPE) * self._alive[i]
        self._history[slot * n:(slot + 1) * n] = fired
        self._volts, self._fired = volts, fired
        self._memory[self._head] = volts
        self._head = (self._head + 1) % self.MEMORY
        drive = self._own["drive"] + self.params["coupling"] * self._incoming + self._own["input"]
        if self._step >= 0 and self._pokes:
            now = self._step * self.dt
            self._pokes = [q for q in self._pokes if now < q[2]]
            for who, start, stop, strength in self._pokes:
                if start <= now:
                    drive[who] += strength
        goal = self._pull(y, drive)
        slow = self._slow
        middle = (y - goal + (z + slow * (y - goal)) * h / 2) * self._half_fade + goal
        goal = self._pull(middle, drive)
        away = y - goal
        push = z + slow * away
        self._y = (away + push * h) * self._fade + goal
        self._z = (z - slow * push * h) * self._fade
        self._z[1] += self._jolt * self._rng.standard_normal(n)
        self._step += 1

    def run(self, duration: float = 5000.0, sample: float = 4.0, progress: Optional[Callable[[float], None]] = None) -> Recording:
        """Run for ``duration`` ms from where the brain is now. A second call goes on from there."""
        from .. import stage

        if not (np.isfinite(duration) and 0 < duration <= 600_000):
            raise ValueError("duration must be between 0 and 600,000 ms")
        if not self._ready:
            self._begin()
        steps, every = int(round(duration / self.dt)), max(1, int(round(sample / self.dt)))
        out = np.zeros((self.n, (steps + every - 1) // every))
        begun, first = self.t, len(self.said)
        self._stopped = False
        due = [begun if gap > 0 else -gap - 1 for gap, _, _ in self._rules]
        live = stage.open_track(self._head_of(duration, every * self.dt))
        done = steps
        for k in range(steps):
            self.t = begun + k * self.dt
            self._once()
            if k % every == 0:
                out[:, k // every] = self._volts
                if live is not None:
                    live.frame(self._volts, [self._state_of(i) for i in np.nonzero(self._alive == 0)[0]] if k == 0 else None)
            for r, (gap, rule, name) in enumerate(self._rules):
                if self.t >= due[r]:
                    due[r] = self.t + gap if gap > 0 else np.inf
                    _call(rule, self.t, name)
            if self._stopped:
                done = k + 1
                break
            if progress and k % 200 == 0:
                progress(k / steps)
        self.t = begun + done * self.dt
        if not np.isfinite(self._y).all():
            raise FloatingPointError("The brain blew up with these values. Try less excitation or a smaller coupling.")
        out = out[:, :(done + every - 1) // every]
        said = [[round(t - begun, 1), text] for t, text in self.said[first:]]
        if live is not None:
            live.close(notes=said)
        rs = B.regions()
        changed = bool(self._rules or self._stand_in or not self._sketch or begun or any(np.ptp(self._own[k]) for k in ("excite", "inhibit", "tempo", "noise")))
        return Recording(
            "Whole brain", done * self.dt, traces=[Trace("activity", out, every * self.dt, "mV", [r.title for r in rs])],
            groups=[(side, *B._span(side)) for side in ("left", "right")],
            meta={"kind": "brain", "model": "brain", "preset": self.state, "seed": self.seed, "dt": self.dt, "params": dict(self.params), "pokes": [],
                  "lesions": [rs[i].id for i in np.nonzero(self._alive == 0)[0]], "overexcited": [], "split": False,
                  "wiring": "sketch" if self._sketch else "changed by your script", **({} if self._sketch else {"matrix": B.pack(self.wiring)}),
                  "region_ids": [r.id for r in rs], "reference": B.REFERENCE, "scripted": changed, "said": said,
                  "rules": [name for _, _, name in self._rules]})

    def _state_of(self, i: int) -> int:
        return int(i)

    def _head_of(self, duration: float, step: float) -> Dict[str, Any]:
        links = np.argwhere(self.wiring > 0)
        return {"kind": "brain", "title": f"Brain, {self.state}", "duration": float(duration), "step": float(step), "items": self.n, "low": -12.0, "high": 20.0,
                "off": [int(i) for i in np.nonzero(self._alive == 0)[0]], "params": dict(self.params), "scale": 1.0 / float(self._total),
                "own": {k: np.round(v, 4).tolist() for k, v in self._own.items()},
                "wires": [[int(j), int(i), round(float(self.wiring[i, j]), 4)] for i, j in links], "rules": [name for _, _, name in self._rules]}


def _call(rule: Rule, t: float, name: str) -> None:
    code = getattr(rule, "__code__", None)
    try:
        if code is not None and code.co_argcount - (1 if hasattr(rule, "__self__") else 0) == 0:
            rule()
        else:
            rule(t)
    except Exception as error:
        raise RuntimeError(f"Your rule '{name}' stopped at {t:g} ms: {type(error).__name__}: {error}") from error
