"""Grow a wiring diagram from a rule, to ask what a rule can explain.

``space``    neurons lie in a ball and join their neighbours more often than far ones
``chance``   every pair is joined with the same chance
``layers``   groups in a row, each joined to the next, as from the senses to the muscles
``ring``     neurons on a circle excite their neighbours and hold back the far side: a compass
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np

from .diagram import Connectome

RULES = ("space", "chance", "layers", "ring")


GROWN = {"space": "Grown: near neurons are joined more often than far ones", "ring": "Grown: a ring whose neighbours excite each other", "layers": "Grown: groups in a row, from the senses to the muscles",
         "chance": "Grown: every pair is joined with the same chance"}


def grow(name: str, rule: str = "space", neurons: int = 200, *, partners: float = 12, calming: float = 0.2, synapses: float = 20, reach: float = 40.0, layers: int = 4,
         seed: int = 1) -> Connectome:
    """``partners`` is how many neurons each one sends to on average, ``calming`` the share that holds others back.

    Synapses per connection are drawn from a lognormal distribution with the mean ``synapses``: a few connections are far
    stronger than most, as in every brain that was measured. ``reach`` is in micrometres, for ``space``.
    """
    if rule not in RULES:
        raise ValueError(f"the rule should be one of {', '.join(RULES)}")
    if not 2 <= neurons <= 20_000:
        raise ValueError("grow 2 to 20,000 neurons")
    if not 0 < partners < neurons:
        raise ValueError(f"every neuron can join between 1 and {neurons - 1} others")
    if not 0 <= calming <= 1:
        raise ValueError("the share that holds others back goes from 0 to 1")
    if not (synapses >= 1 and reach > 0 and 2 <= layers <= 50):
        raise ValueError("give at least 1 synapse for each connection, a reach above 0 and 2 to 50 layers")
    rng = np.random.default_rng(seed)
    n = int(neurons)
    sign = np.where(rng.random(n) < calming, -1, 1)
    labels: Dict[str, Any] = {}
    if rule == "ring":
        round_ = 2 * np.pi * np.arange(n) / n
        place = np.c_[100 * np.cos(round_), 100 * np.sin(round_), rng.normal(0, 4, n)]
        half = max(1, int(round(n * calming)))
        sign = np.ones(n, dtype=int)
        sign[np.linspace(0, n - 1, half).astype(int)] = -1
        away = np.abs(round_[:, None] - round_[None])
        away = np.minimum(away, 2 * np.pi - away)
        shape = np.where(sign[:, None] > 0, np.exp(-0.5 * (away / 0.5) ** 2), 1 - np.exp(-0.5 * (away / 1.2) ** 2))
    elif rule == "layers":
        layer = np.sort(np.arange(n) % layers)
        place = np.c_[(layer - (layers - 1) / 2) * 60 + rng.normal(0, 6, n), rng.normal(0, 45, (n, 2))]
        shape = np.where(layer[None] == layer[:, None] + 1, 1.0, np.where(layer[None] == layer[:, None], 0.15, 0.02))
        labels["class"] = ["input" if k == 0 else "output" if k == layers - 1 else f"layer {k + 1}" for k in layer]
    else:
        spot = rng.normal(size=(n, 3))
        place = spot / np.linalg.norm(spot, axis=1, keepdims=True) * 100 * rng.random((n, 1)) ** (1 / 3)
        shape = np.ones((n, n))
        if rule == "space":
            away = np.sqrt(((place[:, None] - place[None]) ** 2).sum(-1)) if n <= 3000 else np.array([np.sqrt(((place - p) ** 2).sum(-1)) for p in place], dtype=np.float32)
            shape = np.exp(-away / reach)
    np.fill_diagonal(shape, 0.0)
    chance = np.minimum(1.0, shape * partners * n / shape.sum())
    pre, post = np.nonzero(rng.random((n, n)) < chance)
    width = 0.9
    count = np.maximum(1, np.rint(rng.lognormal(np.log(synapses) - width ** 2 / 2, width, pre.size)))
    labels.setdefault("class", ["exciting" if s > 0 else "calming" for s in sign])
    names = [f"n{k + 1}" for k in range(n)]
    return Connectome.made(name, names, (pre, post, count), sign=sign, place=place, labels={"name": names, **labels}, about=GROWN[rule],
                           notes=(f"grown by the rule '{rule}': {n} neurons, {partners:g} partners each, {calming:.0%} calming, {synapses:g} synapses for each connection"
                                  + (f", reach {reach:g} micrometres" if rule == "space" else f", {layers} layers" if rule == "layers" else "") + f", seed {seed}",))


__all__ = ["RULES", "grow"]
