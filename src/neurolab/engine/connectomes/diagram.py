"""One wiring diagram: a list of neurons, and a list of who joins whom.

A connection has a sender, a receiver and a number of synapses. Neurons carry
labels (a name, a type, a class, a side, a transmitter), a sign (+1 excites,
-1 holds back, 0 when nobody knows) and, where it was measured, a place.

A diagram is never changed. Every edit gives a new one that remembers in its
``notes`` what was done, so a result can always be traced to its source.

Ids are text from beginning to end. Those of the fly have 18 digits, more than
a number in JSON, JavaScript or a spreadsheet can hold.
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from ..language.formula import closest

CHEMICAL, ELECTRICAL = "chemical", "electrical"
LARGEST = 300_000                # neurons
MOST = 40_000_000                # connections
SIGNS = {1: "excites", -1: "holds back", 0: "unknown"}
#: Transmitters that hold the listener back in most animals. Everything else counts as exciting unless a source says more.
CALMING = ("gaba", "glycine")
Who = Union[str, int, Sequence[int], np.ndarray]


@dataclass(frozen=True)
class Labels:
    """One label for every neuron, kept as a short list of words and a number for each neuron."""

    words: Tuple[str, ...]
    codes: np.ndarray

    @classmethod
    def of(cls, values: Iterable[Any]) -> "Labels":
        seen: Dict[str, int] = {}
        codes = np.fromiter((seen.setdefault("" if v is None else str(v).strip(), len(seen)) for v in values), dtype=np.int32)
        return cls(tuple(seen), codes)

    def __getitem__(self, who: Any) -> Any:
        got = self.codes[who]
        return self.words[int(got)] if np.ndim(got) == 0 else [self.words[k] for k in got]

    def take(self, who: np.ndarray) -> "Labels":
        used, codes = np.unique(self.codes[who], return_inverse=True)
        return Labels(tuple(self.words[k] for k in used), codes.astype(np.int32))

    def where(self, test: Any) -> np.ndarray:
        return np.isin(self.codes, [k for k, w in enumerate(self.words) if test(w)])

    def counts(self) -> List[Tuple[str, int]]:
        many = np.bincount(self.codes, minlength=len(self.words))
        return sorted(((w, int(c)) for w, c in zip(self.words, many) if c), key=lambda r: -r[1])


@dataclass(frozen=True)
class Links:
    """Connections of one kind, sorted by sender. An electrical one is listed once, from the lower to the higher neuron."""

    pre: np.ndarray
    post: np.ndarray
    count: np.ndarray

    @classmethod
    def of(cls, pre: Any, post: Any, count: Any = None, size: int = 0, both: bool = False) -> "Links":
        """Pairs that appear more than once are added up."""
        a, b = np.asarray(pre, dtype=np.int64).ravel(), np.asarray(post, dtype=np.int64).ravel()
        c = np.ones(a.size) if count is None else np.asarray(count, dtype=float).ravel()
        if not a.size == b.size == c.size:
            raise ValueError("every connection needs a sender, a receiver and a number")
        if a.size and (min(a.min(), b.min()) < 0 or max(a.max(), b.max()) >= size):
            raise ValueError("a connection names a neuron that is not in the list")
        if both:
            a, b = np.minimum(a, b), np.maximum(a, b)
            away = a != b                                  # a junction of a cell with itself carries no current
            a, b, c = a[away], b[away], c[away]
        used = np.isfinite(c) & (c > 0)
        key = a[used] * max(size, 1) + b[used]
        order = np.argsort(key, kind="stable")
        key, c = key[order], c[used][order]
        first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if key.size else np.zeros(0, dtype=int)
        total = np.add.reduceat(c, first) if key.size else c
        return cls((key[first] // max(size, 1)).astype(np.int32), (key[first] % max(size, 1)).astype(np.int32), total.astype(np.float32))

    @property
    def size(self) -> int:
        return int(self.pre.size)

    def only(self, those: np.ndarray) -> "Links":
        return Links(self.pre[those], self.post[those], self.count[those])


def _none() -> Links:
    return Links(np.zeros(0, np.int32), np.zeros(0, np.int32), np.zeros(0, np.float32))


@dataclass(frozen=True)
class Connectome:
    name: str
    ids: np.ndarray
    labels: Mapping[str, Labels]
    sign: np.ndarray
    chemical: Links
    electrical: Links = field(default_factory=_none)
    place: Optional[np.ndarray] = None                     # micrometres, one row for each neuron
    sets: Mapping[str, np.ndarray] = field(default_factory=dict)    # neurons somebody gave a name to
    about: str = ""
    source: str = ""
    licence: str = ""
    home: str = ""
    counted: str = "synapses"                              # what the numbers of the connections count
    notes: Tuple[str, ...] = ()
    threads: Optional[Tuple[np.ndarray, np.ndarray]] = None    # the branches of the neurons: pieces from x y z to x y z, and whose they are

    # -- making one ----------------------------------------------------------------------------------------

    @classmethod
    def made(cls, name: str, ids: Sequence[Any], chemical: Tuple[Any, ...] = (), electrical: Tuple[Any, ...] = (), *, labels: Optional[Mapping[str, Any]] = None,
             sign: Any = None, place: Any = None, **more: Any) -> "Connectome":
        """Put a diagram together. Connections are (senders, receivers, synapses), as positions in the list of neurons."""
        ids = np.array([str(i) for i in ids])
        n = ids.size
        if not 0 < n <= LARGEST:
            raise ValueError(f"a wiring diagram has 1 to {LARGEST:,} neurons, not {n:,}")
        if np.unique(ids).size != n:
            twice, many = np.unique(ids, return_counts=True)
            raise ValueError(f"the neuron {twice[many.argmax()]} is in the list twice")
        labels = {k: v if isinstance(v, Labels) else Labels.of(v) for k, v in (labels or {}).items()}
        labels.setdefault("name", Labels.of(ids))
        for key, column in labels.items():
            if column.codes.size != n:
                raise ValueError(f"'{key}' has {column.codes.size:,} entries for {n:,} neurons")
        if sign is None:
            sent = labels.get("transmitter")
            sign = np.zeros(n) if sent is None else np.where(sent.where(lambda w: w == ""), 0, np.where(sent.where(is_calming), -1, 1))
        sign = np.sign(np.nan_to_num(np.asarray(sign, dtype=float))).astype(np.int8)
        if sign.size != n:
            raise ValueError(f"there are {sign.size:,} signs for {n:,} neurons")
        if place is not None:
            place = np.asarray(place, dtype=np.float32)
            if place.shape != (n, 3):
                raise ValueError("a place is three numbers for every neuron")
            if not np.isfinite(place).all():
                place = None if not np.isfinite(place).all(1).any() else place
        links = [Links.of(*part, size=n, both=both) if part else _none() for part, both in ((chemical, False), (electrical, True))]
        if sum(x.size for x in links) > MOST:
            raise ValueError(f"that is over {MOST // 1_000_000} million connections")
        return cls(name, ids, labels, sign, links[0], links[1], place, **more)

    def _with(self, note: str, **changes: Any) -> "Connectome":
        return replace(self, notes=(*self.notes, note), **changes)

    # -- what is in it -------------------------------------------------------------------------------------

    def __len__(self) -> int:
        return int(self.ids.size)

    def __repr__(self) -> str:
        return f"<{self.name}: {len(self):,} neurons, {self.chemical.size:,} connections>"

    def names(self, who: Any) -> Any:
        return self.labels["name"][who]

    @property
    def groups(self) -> str:
        """The label that sorts the neurons into a handful of groups, for colours and tables."""
        return next((k for k in ("class", "type", "side") if k in self.labels and 1 < len(self.labels[k].words) <= 24), "name")

    def find(self, wanted: Who) -> np.ndarray:
        """The neurons that a text means, as positions in the list.

        ``AVAL``, ``AVAL, AVAR``, ``MN*``, ``class=motor side=left``, an id, or the name of a set.
        All words separated by spaces have to hold; a comma starts another selection.
        """
        if not isinstance(wanted, str):
            who = np.unique(np.atleast_1d(np.asarray(wanted, dtype=np.int64)))
            if who.size and (who[0] < 0 or who[-1] >= len(self)):
                raise KeyError(f"{self.name} has {len(self):,} neurons, so there is no neuron number {who[-1] + 1}")
            return who
        out: List[np.ndarray] = []
        for part in wanted.split(","):
            if part.strip():
                out.append(self._one(part.strip()))
        if not out:
            raise KeyError("Say which neurons, such as a name, a type or class=motor")
        return np.unique(np.concatenate(out))

    def _one(self, text: str) -> np.ndarray:
        if text in self.sets:
            return np.asarray(self.sets[text], dtype=np.int64)
        if text.lower() == "all":
            return np.arange(len(self))
        whole = self._word(text)                           # a type may have a space in it
        if whole is not None:
            return whole
        these = np.ones(len(self), dtype=bool)
        for word in re.findall(r'[\w -]+?=(?:"[^"]*"|\S+)|\S+', text):
            key, given, value = word.partition("=")
            if given:
                key = key.strip().lower()
                if key not in self.labels:
                    raise KeyError(f"The neurons of {self.name} have no '{key}'.{closest(key, self.labels)} They have: {', '.join(self.labels)}")
                got = self._match(self.labels[key], value.strip('"'))
                if not got.any():
                    raise KeyError(f"No neuron of {self.name} has {key}={value}.{closest(value, [w for w in self.labels[key].words if w][:4000])}")
            else:
                found = self._word(word)
                if found is None:
                    raise KeyError(f"I do not know '{word}' in {self.name}.{closest(word, self._words())}")
                got = np.zeros(len(self), dtype=bool)
                got[found] = True
            these &= got
        if not these.any():
            raise KeyError(f"No neuron of {self.name} is all of this at once: {text}")
        return np.flatnonzero(these)

    def _word(self, word: str) -> Optional[np.ndarray]:
        if word in self.sets:
            return np.asarray(self.sets[word], dtype=np.int64)
        if re.fullmatch(r"\d{5,}", word):
            at = np.flatnonzero(self.ids == word)
            return at if at.size else None
        order = ["name", *[k for k in self.labels if k != "name"]]
        for key in order:
            got = self._match(self.labels[key], word)
            if got.any():
                return np.flatnonzero(got)
        return None

    @staticmethod
    def _match(column: Labels, value: str) -> np.ndarray:
        low = value.lower()
        if any(c in low for c in "*?"):
            rule = re.compile(fnmatch.translate(low))
            return column.where(lambda w: bool(w) and rule.match(w.lower()) is not None)
        return column.where(lambda w: w.lower() == low)

    def _words(self) -> List[str]:
        out = list(self.sets)
        for column in self.labels.values():
            out += [w for w in column.words if w]
            if len(out) > 20_000:
                break
        return out[:20_000]

    def told(self, who: Any) -> List[Dict[str, Any]]:
        """Everything known about some neurons, a row for each."""
        who = np.atleast_1d(np.asarray(who, dtype=np.int64))
        columns = {k: v[who] for k, v in self.labels.items()}
        sent, got = self.strength()
        rows = []
        for i, w in enumerate(who):
            rows.append({"at": int(w), "id": str(self.ids[w]), **{k: c[i] for k, c in columns.items()}, "sign": int(self.sign[w]), "out": int(sent[w]), "in": int(got[w])})
        return rows

    # -- who joins whom ------------------------------------------------------------------------------------

    def strength(self) -> Tuple[np.ndarray, np.ndarray]:
        """How many chemical synapses every neuron makes, and how many it gets."""
        x, n = self.chemical, len(self)
        return np.bincount(x.pre, x.count, n), np.bincount(x.post, x.count, n)

    def degree(self) -> Tuple[np.ndarray, np.ndarray]:
        """How many neurons every neuron sends to, and how many send to it."""
        return np.bincount(self.chemical.pre, minlength=len(self)), np.bincount(self.chemical.post, minlength=len(self))

    def partners(self, who: Who, direction: str = "to", kind: str = CHEMICAL) -> List[Tuple[int, float, float]]:
        """Whom these neurons send ``to``, or whom they hear ``from``: (neuron, synapses, share), the strongest first.

        The share is the part of all synapses that the listener gets. A neuron with few inputs feels each of them more.
        """
        if direction not in ("to", "from"):
            raise ValueError("the direction is 'to' or 'from'")
        who = self.find(who)
        x = self.chemical if kind == CHEMICAL else self.electrical
        total = np.bincount(x.post, x.count, len(self)) + (np.bincount(x.pre, x.count, len(self)) if kind == ELECTRICAL else 0)
        mine = np.zeros(len(self), dtype=bool)
        mine[who] = True
        near, far = (x.pre, x.post) if direction == "to" else (x.post, x.pre)
        many = np.bincount(far[mine[near]], x.count[mine[near]], len(self))
        if kind == ELECTRICAL:
            many += np.bincount(near[mine[far]], x.count[mine[far]], len(self))
        those = np.flatnonzero(many)
        those = those[np.argsort(-many[those], kind="stable")]
        below = total[those] if direction == "to" or kind == ELECTRICAL else np.full(those.size, total[who].sum())
        return [(int(i), float(many[i]), float(many[i] / b) if b else 0.0) for i, b in zip(those, below)]

    def path(self, a: Who, b: Who, steps: int = 8) -> List[Tuple[int, float, float]]:
        """The strongest way from one neuron to another: (neuron, synapses into it, share of its input).

        The strength of a way is the product of the shares along it, so a short way through strong connections wins.
        """
        start, goal = self.find(a), self.find(b)
        x, n = self.chemical, len(self)
        got = np.bincount(x.post, x.count, n)
        share = np.log(x.count / got[x.post])
        best = np.full(n, -np.inf)
        best[start] = 0.0
        layers = [best]
        for _ in range(steps):
            value = best[x.pre] + share
            better = np.full(n, -np.inf)
            np.maximum.at(better, x.post, value)
            new = np.maximum(best, better)
            layers.append(new)
            if np.array_equal(new, best):
                break
            best = new
        end = int(goal[np.argmax(best[goal])])
        if not np.isfinite(best[end]):
            return []
        # Back from the goal, each time to the sender that gave this value.
        order = np.argsort(x.post, kind="stable")
        first = np.searchsorted(x.post[order], np.arange(n + 1))
        way: List[Tuple[int, float, float]] = []
        at = end
        for layer in range(len(layers) - 1, 0, -1):
            if layers[layer][at] == layers[layer - 1][at]:
                continue
            into = order[first[at]:first[at + 1]]
            k = into[np.argmax(layers[layer - 1][x.pre[into]] + share[into])]
            way.append((at, float(x.count[k]), float(np.exp(share[k]))))
            at = int(x.pre[k])
        way.append((at, 0.0, 1.0))
        return way[::-1]

    def reach(self, who: Who, steps: int = 1, direction: str = "to", least: float = 1) -> np.ndarray:
        """How many steps away every neuron is, or -1 where nothing arrives. ``direction`` may be 'to', 'from' or 'both'."""
        x = self.chemical
        strong = x.count >= least
        pre, post = x.pre[strong], x.post[strong]
        away = np.full(len(self), -1, dtype=np.int32)
        away[self.find(who)] = 0
        for k in range(steps):
            new = np.zeros(len(self), dtype=bool)
            if direction in ("to", "both"):
                new[post[away[pre] == k]] = True
            if direction in ("from", "both"):
                new[pre[away[post] == k]] = True
            new &= away < 0
            if not new.any():
                break
            away[new] = k + 1
        return away

    # -- making another out of it ----------------------------------------------------------------------------

    def keep(self, who: Who, name: str = "", note: str = "") -> "Connectome":
        """Only these neurons, and the connections between them."""
        who = self.find(who)
        new = np.full(len(self), -1, dtype=np.int64)
        new[who] = np.arange(who.size)
        parts = []
        for x in (self.chemical, self.electrical):
            y = x.only((new[x.pre] >= 0) & (new[x.post] >= 0))
            parts.append(Links(new[y.pre].astype(np.int32), new[y.post].astype(np.int32), y.count))
        sets = {k: new[v][new[v] >= 0] for k, v in self.sets.items()}
        threads = self.threads
        if threads is not None:
            left = new[threads[1]] >= 0
            threads = (threads[0][left], new[threads[1][left]].astype(np.int32))
        return self._with(note or f"kept {who.size:,} of {len(self):,} neurons", name=name or self.name, ids=self.ids[who], labels={k: v.take(who) for k, v in self.labels.items()},
                          sign=self.sign[who], chemical=parts[0], electrical=parts[1], place=None if self.place is None else self.place[who],
                          sets={k: v for k, v in sets.items() if v.size}, threads=threads)

    def without(self, who: Who, name: str = "") -> "Connectome":
        """Take neurons out, with everything they send and receive."""
        gone = self.find(who)
        left = np.setdiff1d(np.arange(len(self)), gone)
        if not left.size:
            raise ValueError("that would take out every neuron")
        some = ", ".join(self.names(gone[:4])) + (" ..." if gone.size > 4 else "")
        return self.keep(left, name, f"took out {gone.size:,} neuron{'s' * (gone.size != 1)}: {some}")

    def around(self, who: Who, steps: int = 1, direction: str = "both", least: float = 1, most: int = 0, name: str = "") -> "Connectome":
        """The circuit around some neurons. ``most`` keeps only the ones that are joined to the rest the strongest."""
        centre = self.find(who)
        away = self.reach(centre, steps, direction, least)
        those = np.flatnonzero(away >= 0)
        if most and those.size > most:
            x = self.chemical
            inside = (away[x.pre] >= 0) & (away[x.post] >= 0)
            weight = np.bincount(x.pre[inside], x.count[inside], len(self)) + np.bincount(x.post[inside], x.count[inside], len(self))
            order = those[np.lexsort((-weight[those], away[those]))]
            those = np.union1d(order[: max(most, centre.size)], centre)
        note = f"kept the {those.size:,} neurons within {steps} step{'s' * (steps != 1)} of {_some(self, centre)}" + (f", over connections of {least:g} synapses or more" if least > 1 else "")
        return self.keep(those, name, note)

    def strong(self, least: float) -> "Connectome":
        """Only connections with at least this many synapses. Weak ones are more often mistakes of the reconstruction."""
        x = self.chemical.only(self.chemical.count >= least)
        return self._with(f"left out connections of fewer than {least:g} synapses ({self.chemical.size - x.size:,} of {self.chemical.size:,})", chemical=x)

    def join(self, a: Who, b: Who, count: float, kind: str = CHEMICAL) -> "Connectome":
        """Set how many synapses lead from ``a`` to ``b``. Zero takes the connection out."""
        if not (np.isfinite(count) and count >= 0):
            raise ValueError("the number of synapses has to be zero or more")
        if kind not in (CHEMICAL, ELECTRICAL):
            raise ValueError("a connection is chemical or electrical")
        one, two = self.find(a), self.find(b)
        if one.size * two.size > 2_000_000:
            raise ValueError("that is over two million connections at once")
        x = getattr(self, kind)
        p, q = (g.ravel() for g in np.meshgrid(one, two, indexing="ij"))
        apart = p != q
        p, q = p[apart], q[apart]
        old = np.isin(x.pre.astype(np.int64) * len(self) + x.post, np.r_[p * len(self) + q, q * len(self) + p] if kind == ELECTRICAL else p * len(self) + q)
        new = Links.of(np.r_[x.pre[~old], p], np.r_[x.post[~old], q], np.r_[x.count[~old], np.full(p.size, float(count))], len(self), kind == ELECTRICAL)
        arrow = "--" if kind == ELECTRICAL else "->"
        return self._with(f"set {_some(self, one)} {arrow} {_some(self, two)} to {count:g} synapses", **{kind: new})

    def scaled(self, a: Who, b: Who, factor: float) -> "Connectome":
        """Make every connection from ``a`` to ``b`` stronger or weaker."""
        if not (np.isfinite(factor) and factor >= 0):
            raise ValueError("the factor has to be zero or more")
        one, two = np.zeros(len(self), dtype=bool), np.zeros(len(self), dtype=bool)
        one[self.find(a)] = two[self.find(b)] = True
        x = self.chemical
        count = np.where(one[x.pre] & two[x.post], x.count * factor, x.count).astype(np.float32)
        return self._with(f"multiplied {_some(self, np.flatnonzero(one))} -> {_some(self, np.flatnonzero(two))} by {factor:g}", chemical=Links(x.pre, x.post, count).only(count > 0))

    def add(self, name: str, sign: int = 1, place: Optional[Sequence[float]] = None, **labels: str) -> "Connectome":
        """A new neuron, without connections yet."""
        if (self.ids == name).any() or name in self.labels["name"].words:
            raise ValueError(f"{self.name} already has a neuron called {name}")
        if not re.fullmatch(r"[\w.+-][\w .+-]{0,39}", name):
            raise ValueError("a name has up to 40 letters, digits, dots and spaces")
        columns = {k: Labels.of([*v[np.arange(len(self))], {"name": name, **labels}.get(k, "")]) for k, v in self.labels.items()}
        where = None if self.place is None else np.vstack([self.place, np.asarray(place if place is not None else np.nanmean(self.place, 0), dtype=np.float32)])
        return self._with(f"added the neuron {name}", ids=np.append(self.ids, name), labels=columns, sign=np.append(self.sign, np.int8(np.sign(sign))), place=where)

    def signed(self, who: Who, sign: int) -> "Connectome":
        """Say that neurons excite (1), hold back (-1) or that nobody knows (0)."""
        new = self.sign.copy()
        who = self.find(who)
        new[who] = np.sign(sign)
        return self._with(f"{_some(self, who)}: {SIGNS[int(np.sign(sign))]}", sign=new)

    def called(self, name: str, who: Who) -> "Connectome":
        """Give some neurons a name of their own, to use later."""
        if not re.fullmatch(r"[A-Za-z][\w-]{0,39}", name):
            raise ValueError("a set is called something like taste or my-cells")
        return replace(self, sets={**self.sets, name: self.find(who)})

    def scrambled(self, seed: int = 1) -> "Connectome":
        """The same neurons with the same numbers of connections, joined at random: the control for "is it the wiring?"

        Every neuron keeps how many neurons it sends to and hears from, up to the few pairs that fall together.
        """
        rng = np.random.default_rng(seed)
        x, n = self.chemical, len(self)
        post = rng.permutation(x.post)
        for _ in range(20):                                # a neuron does not send to itself, and joins another once
            key = x.pre.astype(np.int64) * n + post
            order = np.argsort(key, kind="stable")
            twice = np.zeros(key.size, dtype=bool)
            twice[order[1:]] = key[order[1:]] == key[order[:-1]]
            bad = np.flatnonzero(twice | (x.pre == post))
            if not bad.size:
                break
            other = rng.integers(0, post.size, bad.size)
            for i, j in zip(bad, other):
                post[i], post[j] = post[j], post[i]
        e = self.electrical
        gaps = Links.of(e.pre, rng.permutation(e.post), e.count, n, True) if e.size else e
        return self._with(f"joined at random, with the same number of connections for every neuron (seed {seed})", name=f"{self.name}-scrambled",
                          chemical=Links.of(x.pre, post, x.count, n), electrical=gaps)

    # -- for scripts: everything the commands do ---------------------------------------------------------------

    def edit(self, *sentences: str) -> "Connectome":
        """Change it with sentences, such as ``edit("around MN9, 2 steps, from", "remove AVAL")``."""
        from .edits import change

        return change(self, *sentences)

    def look(self, who: Who = "", chance: int = 0) -> Any:
        """The whole diagram, or some neurons and their partners, as a report you can :func:`neurolab.show`."""
        from .findings import card, overview

        return overview(self, chance) if isinstance(who, str) and not who else card(self, who)

    def run(self, drive: Any, *, silent: Who = "", watch: str = "", ms: float = 1000.0, **more: Any) -> Any:
        """Drive neurons and see who answers: ``run({"sugar-shiu": 100}, watch="MN9")``. Gives a recording."""
        from .findings import outcome
        from .run import let_run

        answer = let_run(self, drive, silent=silent, ms=ms, **more)
        return outcome(answer, let_run(self, drive, ms=ms, **more) if answer.silent.size else None, watch)

    def needs(self, drive: Any, watch: str, **more: Any) -> Any:
        """Silence one neuron after another: whom does the answer of ``watch`` need?"""
        from .findings import needed

        return needed(self, drive, watch, **more)

    def keep_as(self, name: str, workspace: Optional[Path] = None, force: bool = False) -> Path:
        """Keep it as a diagram of your project, for every tool."""
        from .shelf import keep_own

        from ...core.workspace import find_workspace

        return keep_own(self, name, workspace or find_workspace().path, force)

    # -- on disk ---------------------------------------------------------------------------------------------

    def save(self, path: Path) -> Path:
        """Keep it in one file. Open lists of numbers and text, nothing that could run."""
        path = Path(path)
        head = {k: getattr(self, k) for k in ("name", "about", "source", "licence", "home", "counted")}
        head.update(notes=list(self.notes), words={k: list(v.words) for k, v in self.labels.items()}, sets=list(self.sets), format=1)
        parts: Dict[str, np.ndarray] = {"head": np.frombuffer(json.dumps(head, ensure_ascii=False).encode(), dtype=np.uint8), "ids": self.ids, "sign": self.sign}
        parts.update({f"label {k}": v.codes for k, v in self.labels.items()})
        parts.update({f"set {k}": np.asarray(v, dtype=np.int32) for k, v in enumerate(self.sets.values())})
        for kind in (CHEMICAL, ELECTRICAL):
            x: Links = getattr(self, kind)
            whole = x.size == 0 or (x.count.max() < 65_536 and bool(np.all(x.count == np.rint(x.count))))
            parts.update({f"{kind} pre": x.pre, f"{kind} post": x.post, f"{kind} count": x.count.astype(np.uint16) if whole else x.count})
        if self.place is not None:
            parts["place"] = self.place
        if self.threads is not None:
            parts["threads"], parts["threads of"] = self.threads
        path.parent.mkdir(parents=True, exist_ok=True)
        rough = path.with_name(path.name + ".part")
        with open(rough, "wb") as out:
            (np.savez if self.chemical.size > 3_000_000 else np.savez_compressed)(out, **parts)
        rough.replace(path)
        return path

    @classmethod
    def load(cls, path: Path) -> "Connectome":
        with np.load(path, allow_pickle=False) as got:
            try:
                head = json.loads(bytes(got["head"]).decode())
                n = got["ids"].size
                links = []
                for kind in (CHEMICAL, ELECTRICAL):
                    pre, post, count = (got[f"{kind} {k}"] for k in ("pre", "post", "count"))
                    if not pre.size == post.size == count.size or (pre.size and not (0 <= min(pre.min(), post.min()) and max(pre.max(), post.max()) < n)):
                        raise ValueError("its connections do not fit its neurons")
                    links.append(Links(pre.astype(np.int32, copy=False), post.astype(np.int32, copy=False), count.astype(np.float32, copy=False)))
                labels = {}
                for key, words in head["words"].items():
                    codes = got[f"label {key}"]
                    if codes.size != n or (n and not 0 <= codes.min() <= codes.max() < len(words)):
                        raise ValueError(f"its labels '{key}' do not fit its neurons")
                    labels[key] = Labels(tuple(str(w) for w in words), codes)
                sets = {name: got[f"set {k}"] for k, name in enumerate(head["sets"])}
                if any(v.size and not 0 <= v.min() <= v.max() < n for v in sets.values()) or got["sign"].size != n:
                    raise ValueError("its lists have different lengths")
                place = got["place"] if "place" in got.files else None
                if place is not None and place.shape != (n, 3):
                    raise ValueError("its places do not fit its neurons")
                threads = (got["threads"], got["threads of"]) if "threads" in got.files else None
                if threads is not None and (threads[0].shape != (threads[1].size, 6) or (threads[1].size and not 0 <= threads[1].min() <= threads[1].max() < n)):
                    raise ValueError("its branches do not fit its neurons")
                return cls(str(head["name"]), got["ids"], labels, got["sign"], links[0], links[1], place, sets, *[str(head.get(k, "")) for k in ("about", "source", "licence", "home")],
                           str(head.get("counted") or "synapses"), tuple(str(x) for x in head.get("notes", ())), threads)
            except KeyError as error:
                raise ValueError(f"{Path(path).name} is not a wiring diagram of NeuroLab ({error.args[0]})") from None


def _some(c: Connectome, who: np.ndarray) -> str:
    """A few words for a selection."""
    if who.size == len(c):
        return "all neurons"
    for key, those in c.sets.items():
        if who.size > 1 and np.array_equal(np.sort(those), who):
            return key
    names = c.names(who[:3])
    return ", ".join(names) + (f" and {who.size - 3:,} more" if who.size > 3 else "")


def is_calming(transmitter: str) -> bool:
    return any(word in transmitter.lower() for word in CALMING)


__all__ = ["CHEMICAL", "ELECTRICAL", "LARGEST", "Connectome", "Labels", "Links", "SIGNS", "is_calming"]
