// Build it yourself: one task for every project, from a nearly empty page. A goal instead of steps, and NeuroLab tests what was built.
"use strict";
(NL => {
  const num = NL.num, { near, LEAKY, squid } = NL.teach;
  NL.builds = []; NL.build = B => NL.builds.push(B); NL.buildOf = id => NL.builds.find(B => B.of === id) || null;

  // Pushes of the learner's program, multiplied or replaced, so that a goal can ask what happens without them.
  const pushed = (c, f) => { const p = c.program, out = {}; if (p) for (const [k, row] of Object.entries(p.spec.stimuli || {})) out[`${k}.current`] = f(row.current); return out; };
  const alone = (c, f, more = {}) => { const t = c.trial({ set: pushed(c, f), ms: 1000, ...more }); return t && { ...t, cell: t.names[0], hz: t.hz(t.names[0], 200), v: t.rests(t.names[0]) }; };
  const has = c => Object.keys(c.program ? c.program.spec.stimuli || {} : {}).length > 0;
  const hertz = v => `${num(v, 3)} Hz`;
  const live = (more = {}) => ({ key: "build", neuro: `${LEAKY}cell A\n`, charts: ["volt"], pace: 80, window: 400, ...more });

  NL.build({
    of: "leaky", title: "A neuron to order", text: "Write a leaky neuron from an empty page: its equation, its numbers, when it fires, one cell of it, and a push. You choose the time constant.",
    see: live(), start: "# a neuron, a cell, a push\n",
    goals: [
      ["Left alone, it rests at −70 mV", c => { const t = alone(c, () => 0); return t ? [near(t.v, -70, .5) && !t.times[t.cell].length, t.times[t.cell].length ? "it fires without a push" : `${num(t.v, 3)} mV`] : false; }],
      ["With your push it fires 20 to 30 times per second", c => { const t = has(c) && alone(c, v => v); return t ? [t.hz >= 19.5 && t.hz <= 30.5, hertz(t.hz)] : false; }],
      ["With half of your push it is silent", c => { const t = has(c) && alone(c, v => v / 2); return t ? [!t.times[t.cell].length && alone(c, v => v).hz > 1, t.times[t.cell].length ? hertz(t.hz) : ""] : false; }],
    ],
    hints: ["The voltage is pulled back to rest, and the input pushes it up. Both together are divided by the time constant.", "The shape of the page: `neuron leaky`, and under it, two spaces in, the equation `v' = …`, the numbers `rest = …, R = …, tau = …`, and `fire when … , then …`. Then `cell A` and `push A with …`.", "The push alone reaches rest + R·I. Half of it has to stay below the threshold, all of it has to go beyond."],
    answer: "neuron leaky\n  v' = (rest - v + R*I) / tau\n  rest = -70 mV, R = 10, tau = 20 ms\n  fire when v > -54, then v = rest\n\ncell A\npush A with 1.9\n",
    then: "You wrote it without a guide. Countless models of networks are built from exactly this neuron.",
  });

  NL.build({
    of: "answers", title: "An answer sheet to order", text: "Shape the answer of a neuron. It has to ignore a push of 2, answer clearly to 3, and never run wild, however hard it is pushed. Think before you try numbers: which part of the neuron decides each of the three?",
    see: live(), start: `neuron mine\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 20 ms\n  fire when v > -50, then v = rest\n\ncell A\npush A with 3\n`,
    goals: [
      ["Silent at a push of 2", c => { const t = has(c) && alone(c, () => 2); return t ? [!t.times[t.cell].length, t.times[t.cell].length ? hertz(t.hz) : ""] : false; }],
      ["At least 50 spikes per second at a push of 3", c => { const t = has(c) && alone(c, () => 3); return t ? [t.hz >= 50, hertz(t.hz)] : false; }],
      ["Never more than 150 per second, even at a push of 100", c => { const t = has(c) && alone(c, () => 100); return t ? [t.hz > 0 && t.hz <= 150, hertz(t.hz)] : false; }],
    ],
    hints: ["A push of 2 lifts this neuron by R · 2 = 20 mV in the end. The threshold must be further away than that.", "After the threshold is right, the speed of the climb is set by the time constant.", "What limits a neuron that is pushed very hard is the pause after each spike. 150 per second is one spike every 6.7 ms."],
    answer: "neuron mine\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 8 ms\n  fire when v > -43, then v = rest, pause 7 ms\n\ncell A\npush A with 3\n",
    then: "Threshold, time constant and pause: three numbers, three jobs. When you fit a model to a real recording, these are the numbers that you look for.",
  });

  NL.build({
    of: "gates", title: "The currents of a spike", text: ["The four equations for the gates are there. The two currents that make the spike are missing: **Na** and **K**. Write both from memory.", "Sodium stops flowing at 50 mV, potassium at −77 mV. The channels are gNa and gK."],
    see: { key: "build-gates", neuro: squid("push A with 10", "0").replace("Na = gNa*m^3*h*(v - 50)", "Na = 0"), charts: ["volt"], pace: 14, window: 120 }, start: squid("push A with 10", "0").replace("Na = gNa*m^3*h*(v - 50)", "Na = 0"),
    goals: [
      ["Without a push it rests, close to −65 mV", c => { const t = alone(c, () => 0, { ms: 300, from: 200 }); return t ? [near(t.v, -65, 1.5) && t.times[t.cell].length < 2, `${num(t.v, 3)} mV`] : false; }],
      ["Pushed, it fires again and again", c => { const t = alone(c, v => v, { ms: 300 }); return t ? [t.times[t.cell].filter(x => x > 100).length >= 8, `${t.times[t.cell].length} spikes in 0.3 s`] : false; }],
      ["Each spike rises above 30 mV, and falls below −70 mV", c => { const t = alone(c, v => v, { ms: 300, from: 100 }), q = t && t.seen[t.cell]; return t ? [q.high > 30 && q.low < -70, `from ${num(q.low, 3)} to ${num(q.high, 3)} mV`] : false; }],
    ],
    hints: ["Every current here is built the same way: how many channels, times the share that is open, times the distance to the voltage at which it stops.", "The sodium channel opens when three m gates and one h gate are open. The potassium channel needs four n gates.", "Chances that do not care about each other are multiplied: `m^3*h`, and `n^4`."],
    answer: squid("push A with 10"),
    then: "These two lines are the heart of the paper of 1952. Look at the leak line below them: the same form, with a share that never changes.",
  });

  NL.build({
    of: "plane", title: "A neuron that speaks in groups", text: ["The voltage has its equation. Give the neuron a second variable **u** that tires it, and say what happens after a spike.", "It should fire in groups: several quick spikes, then a clear pause."],
    see: live({ key: "build-plane", window: 500 }), start: "neuron mine\n  v' = 0.04*v^2 + 5*v + 140 - u + I\n  # how u changes, and what a spike does\n\n\ncell A\npush A with 10\n",
    goals: [
      ["u is pulled towards the voltage, slowly", c => { const p = c.program; if (!p) return false; const row = Object.values(p.equations)[0].find(r => r.name === "u" && r.kind !== "fire" && r.kind !== "helper"); return !!row && /\bv\b/.test(row.text) && /\bu\b/.test(row.text); }],
      ["The long pauses are at least 4 times as long as the short ones", c => { const t = alone(c, v => v, { ms: 2000 }); if (!t) return false; const p = NL.teach.gaps(t.times[t.cell].filter(x => x > 500)); return p.length > 8 ? [Math.max(...p) >= 4 * Math.min(...p), `${num(Math.min(...p), 2)} and ${num(Math.max(...p), 2)} ms`] : [false, "too few spikes"]; }],
      ["At least 3 spikes in every group", c => { const t = alone(c, v => v, { ms: 2000 }); if (!t) return false; const n = NL.teach.groups(t.times[t.cell].filter(x => x > 500)); return n.length > 2 ? [Math.min(...n.slice(1, -1)) >= 3, `groups of ${Math.min(...n.slice(1, -1))}`] : false; }],
    ],
    hints: ["Something that is pulled towards a goal: speed × (goal − now). Here the goal is b·v, and a says how fast.", "The usual numbers: a = 0.02, b = 0.2. It fires when v > 30. Start at v = −65, u = −13.", "After a spike, two things happen: v lands somewhere, and u grows a little. If v lands high, the next spike comes at once."],
    answer: "neuron mine\n  v' = 0.04*v^2 + 5*v + 140 - u + I\n  u' = a*(b*v - u)\n  a = 0.02, b = 0.2\n  fire when v > 30, then v = -50, u += 2\n  start v = -65, u = -13\n\ncell A\npush A with 10\n",
    then: "A burst from two equations. Open its map with the tool “phase plane” and find the hill that it goes around.",
  });

  const HEAR = lines => `${LEAKY}
cell A, B, stop, C
# A alone, B alone, both together, 30 ms apart, and both with a stop before
push A with 40 from 50 to 52 ms
push B with 40 from 150 to 152 ms
push A with 40 from 250 to 252 ms
push B with 40 from 250 to 252 ms
push A with 40 from 350 to 352 ms
push B with 40 from 380 to 382 ms
push stop with 40 from 496 to 498 ms
push A with 40 from 500 to 502 ms
push B with 40 from 500 to 502 ms

# who speaks to C, and how strongly?
${lines}
`, heard = (c, a, b) => { const t = c.trial({ ms: 600 }); return t && t.times.C ? t.times.C.filter(x => x > a && x < b).length : NaN; };
  NL.build({
    of: "synapse", title: "A neuron that hears “at the same time”", text: "C should fire only when A and B speak together. One alone is not enough, and neither are two that come far apart. And a fourth neuron, stop, can forbid it. The pushes are already there: you write the connections.",
    see: live({ key: "build-synapse", neuro: HEAR(""), ready: S => { S.bench.live.choose(3); }, window: 600, pace: 90 }), start: HEAR(""),
    goals: [
      ["C is silent when A or B speaks alone", c => { const n = heard(c, 40, 240); return [n === 0 && c.trial({ ms: 600 }).times.A.length > 0, n ? "it fires" : ""]; }],
      ["C fires when both speak together", c => heard(c, 250, 300) > 0],
      ["C is silent when they come 30 ms apart", c => { const n = heard(c, 340, 480); return [n === 0 && heard(c, 250, 300) > 0, n ? "it fires" : ""]; }],
      ["C is silent when stop speaks first", c => { const n = heard(c, 490, 600); return [n === 0 && heard(c, 250, 300) > 0, n ? "it fires" : ""]; }],
    ],
    hints: ["From rest to the threshold it is 15 mV. One bump has to be smaller than that, two together larger.", "Connections: `A -> C  strength 5 mV` lifts C, `stop -| C  strength 5 mV` lowers it. The numbers are yours to find.", "The bump of stop has faded a little when A and B arrive 4 ms later. Two bumps minus what is left of it have to stay below 15 mV."],
    answer: HEAR("A -> C  strength 10 mV\nB -> C  strength 10 mV\nstop -| C  strength 12 mV"),
    then: "You built a logic gate out of cells: A and B, but not stop. Neurons in the brain stem of the barn owl compare the two ears in a similar way, to hear where a sound comes from.",
  });

  const CROWD = lines => `neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 ± 1, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell E[80], I[20]
rain on E at 2400 Hz strength 0.5 mV
rain on I at 600 Hz strength 0.5 mV

# close the loop
${lines}
`, beat = c => { const t = c.trial({ ms: 2200 }); if (!t || !t.times.E) return null; if (t.beat === undefined) { const r = NL.teach.listen({ time: 2200, spikes: t.spikes }), k = NL.teach.period(t.times.E, 200, 2200); t.beat = r && { together: r.together > 3.2 && k.clear > .12, hz: k.hz }; } return t.beat; };
  NL.build({
    of: "rhythm", title: "A slower drum", text: "Eighty excitatory neurons and twenty inhibitory ones, and nobody speaks to anybody yet. Close the loop, so that they beat together. But not in gamma: 18 to 25 times per second, which is called beta.",
    see: live({ key: "build-rhythm", neuro: CROWD(""), charts: ["dots"], pace: 220, window: 500 }), start: CROWD(""),
    goals: [
      ["The crowd beats together", c => { const r = beat(c); return !!r && r.together; }],
      ["Between 18 and 25 times per second", c => { const r = beat(c); return r && r.together ? [r.hz >= 18 && r.hz <= 25, hertz(r.hz)] : false; }],
      ["Both groups fire", c => { const t = c.trial({ ms: 2200 }); return !!t && !!t.times.I && t.hz("E") > 1 && t.hz("I") > 1; }],
    ],
    hints: ["E wakes I, and I holds E back. You need one line for each direction.", "`E -> I  strength 1 mV  chance 50%` and `I -| E  strength …  fade … ms`.", "Each wave waits until the inhibition has faded. In the project, a fade of 5 ms gave 40 waves per second. Here it has to hold for longer."],
    answer: CROWD("E -> I  strength 1 mV  chance 50%\nI -| E  strength 4.5  fade 15 ms"),
    then: "You did not set the speed anywhere. You set how long the inhibition holds, and the rhythm followed.",
  });

  // -- in Python: the learner's part, and below it the test, which prints one line for every goal ------------------------------
  const said = n => c => { const m = new RegExp(`^${n} (yes|no)(?:, (.*))?$`, "m").exec(c.out || ""); return m ? [m[1] === "yes", m[2] || ""] : false; };
  const TEST = lines => `

# ---- NeuroLab tests your work here ----
def _tell(n, ok, more=""):
    print(f"{n} {'yes' if ok else 'no'}{', ' + more if more else ''}")

${lines}`;
  NL.build({
    of: "digits", title: "The whole learning loop", text: "Here are pictures of numbers, 64 values each. Write everything that is needed to find the threes: the weights, the answer, the miss, the step. No library for learning.",
    see: { key: "build-digits", script: true, wait: "Press Run. Your loop learns, and then the exam is written." }, lang: "python",
    start: "import numpy as np\nimport neurolab as nl\n\nx, y, new_x, new_y = nl.digits(8)    # pictures and what they show, then the exam\nis_three = (y == 3).astype(float)    # 1 for a three, 0 for the rest\n\nw = np.zeros(64)                     # 64 weights\nb = 0.0                              # and one number that is always added\n\n# learn w and b from x and is_three\n",
    test: TEST("_said, _is = new_x @ w + b > 0, new_y == 3\n_wrong, _found = 100 * np.mean(_said != _is), 100 * np.mean(_said[_is])\n_tell(1, bool(np.any(w)), 'the weights are still 0' if not np.any(w) else '')\n_tell(2, _wrong < 3, f'{_wrong:.1f}%')\n_tell(3, _found >= 80, f'{_found:.0f}%')\n"),
    goals: [["The weights have changed", said(1)], ["Fewer than 3% wrong in the exam", said(2)], ["It finds at least 80% of the threes", said(3)]],
    hints: ["Four things in a loop of some 300 steps: how sure it is, how far that misses, the slope, one step downhill.", "How sure: `1 / (1 + np.exp(-(x @ w + b)))`. The miss is that minus `is_three`.", "The slope for all weights at once: `x.T @ miss / len(x)`. For b it is `miss.mean()`. A learning rate of 3 works."],
    answer: "import numpy as np\nimport neurolab as nl\n\nx, y, new_x, new_y = nl.digits(8)    # pictures and what they show, then the exam\nis_three = (y == 3).astype(float)    # 1 for a three, 0 for the rest\n\nw = np.zeros(64)                     # 64 weights\nb = 0.0                              # and one number that is always added\n\nfor step in range(400):\n    sure = 1 / (1 + np.exp(-(x @ w + b)))\n    miss = sure - is_three\n    w = w - 3 * x.T @ miss / len(x)\n    b = b - 3 * miss.mean()\n",
    then: "The third goal is there for a reason. Nine in ten pictures are no three, so a network that always says no is wrong in only 10%, and has learned nothing.",
  });
  NL.build({
    of: "sorting", title: "A spike detector", text: ["Write a function that gets a noisy voltage and gives back where the spikes are: the numbers of the samples, one for each spike. Spikes point down.", "Careful: a spike stays below your line for several samples, and it must still count once."],
    see: { key: "build-sorting", script: true, wait: "Press Run. Your detector listens to ten seconds that nobody has seen." }, lang: "python",
    start: "import numpy as np\n\ndef find_spikes(v, rate):\n    \"\"\"v: voltages in microvolts. rate: samples per second. Returns the sample numbers of the spikes.\"\"\"\n    return []\n",
    test: TEST("_r = np.random.default_rng(4)\nfor _loud in (5.0, 12.0):\n    _v = _loud * _r.normal(size=200_000)\n    _at = np.cumsum(_r.integers(400, 2400, 140))\n    _at = _at[_at < 199_900]\n    _shape = -9.5 * _loud * np.exp(-0.5 * ((np.arange(30) - 10) / 3.2) ** 2)\n    for _k in _at:\n        _v[_k:_k + 30] += _shape\n    _got = np.asarray(find_spikes(_v, 20_000), float).ravel()\n    _hit = [np.sum(np.abs(_got - (_k + 10)) < 14) for _k in _at]\n    _seen, _twice, _false = np.mean(np.array(_hit) > 0), np.sum(np.array(_hit) > 1), len(_got) - np.sum(_hit)\n    if _loud == 5.0:\n        _tell(1, _seen >= 0.95, f'{100 * _seen:.0f}%')\n        _tell(2, len(_got) > 0 and _twice == 0, f'{_twice} counted more than once')\n        _tell(3, len(_got) > 0 and _false <= 10, f'{_false} in ten seconds')\n    else:\n        _tell(4, _seen >= 0.95 and _false <= 10, f'{100 * _seen:.0f}% found, {_false} false')\n"),
    goals: [["It finds at least 95% of the spikes", said(1)], ["It counts none of them twice", said(2)], ["At most one false alarm per second", said(3)], ["It still works when the noise is much louder", said(4)]],
    hints: ["The line has to follow the noise: so many σ below zero. Measure σ from v itself.", "`np.std(v)` works here. `np.median(np.abs(v)) / 0.6745` is better, because the spikes hardly disturb it. A line at −4.5 σ is a good start.", "Find where v goes from above the line to below it, and skip everything within 1 ms, which is `rate // 1000` samples, of the last spike you kept."],
    answer: "import numpy as np\n\ndef find_spikes(v, rate):\n    \"\"\"v: voltages in microvolts. rate: samples per second. Returns the sample numbers of the spikes.\"\"\"\n    sigma = np.median(np.abs(v)) / 0.6745\n    below = v < -4.5 * sigma\n    starts = np.flatnonzero(below[1:] & ~below[:-1]) + 1\n    kept = []\n    for k in starts:\n        if not kept or k - kept[-1] > rate // 1000:\n            kept.append(k)\n    return kept\n",
    then: "Many spike sorters begin like this. The fourth goal shows why they measure the noise first, and do not write a number of microvolts into the program.",
  });
  NL.build({
    of: "decode", title: "Where does the hand go?", text: ["Sixty neurons, and each has a favourite direction. You get how often each one fired in this movement, how often it usually fires, and what it likes. Say where the hand goes.", "All directions are angles in degrees, from 0 to 360."],
    see: { key: "build-decode", script: true, wait: "Press Run. Your function reads 300 movements." }, lang: "python",
    start: "import numpy as np\n\ndef direction(rates, usual, favourite):\n    \"\"\"Three lists with one number for each neuron. Returns the angle of the movement, in degrees.\"\"\"\n    return 0\n",
    test: TEST("_r = np.random.default_rng(2)\ndef _score(n, moves=300):\n    like, base, miss = _r.uniform(0, 360, n), _r.uniform(8, 25, n), []\n    for way in _r.uniform(0, 360, moves):\n        rates = _r.poisson(base * (1 + 0.8 * np.cos(np.radians(way - like))) * 0.1) / 0.1\n        miss.append(abs((float(direction(rates, base, like)) - way + 180) % 360 - 180))\n    return np.median(miss), 100 * np.mean(np.array(miss) > 90)\n_miss, _far = _score(60)\n_tell(1, _miss < 12, f'{_miss:.1f} degrees')\n_tell(2, _far < 2, f'{_far:.0f}%')\n_more = _score(240)[0]\n_tell(3, _miss < 12 and _more < 0.7 * _miss, f'{_more:.1f} degrees')\n"),
    goals: [["Usually off by less than 12°", said(1)], ["Hardly ever in the wrong half: under 2%", said(2)], ["Clearly better with 240 neurons", said(3)]],
    hints: ["Let them vote. Every neuron pulls towards what it likes, as strongly as it fires above its usual rate.", "An arrow with the angle a has the parts cos a and sin a. Add up all first parts, and all second parts. NumPy wants angles in radians: `np.radians(favourite)`.", "From the two sums back to an angle: `np.degrees(np.arctan2(up, right))`."],
    answer: "import numpy as np\n\ndef direction(rates, usual, favourite):\n    \"\"\"Three lists with one number for each neuron. Returns the angle of the movement, in degrees.\"\"\"\n    votes = np.asarray(rates) - np.asarray(usual)\n    angle = np.radians(favourite)\n    return np.degrees(np.arctan2(np.sum(votes * np.sin(angle)), np.sum(votes * np.cos(angle)))) % 360\n",
    then: "With four times as many neurons the miss shrinks towards half: the root again. You wrote the population vector, with which Apostolos Georgopoulos and colleagues read movements out of the motor cortex in the 1980s.",
  });
  NL.build({
    of: "nerve", title: "A pulse for an implant", text: ["You measured this fibre: its rheobase is 0.5 mA, its chronaxie 0.2 ms. Design a pulse with two halves that wakes it and is safe.", "Write each half as (mA, ms). Negative current wakes the fibre. The second half goes the other way."],
    see: { key: "build-nerve", script: true, wait: "Press Run. Your pulse is measured." }, lang: "python",
    start: "first = (0, 0.1)       # (mA, ms)\nsecond = (0, 0.1)\n",
    test: TEST("_a, _b = first, second\n_need = 0.5 * (1 + 0.2 / _a[1])\n_tell(1, _a[0] < 0 and abs(_a[0]) >= _need * 0.999, f'needs {_need:.2f} mA, has {abs(_a[0]):.2f}')\n_q1, _q2 = _a[0] * _a[1], _b[0] * _b[1]\n_tell(2, abs(_q1 + _q2) < 0.002 and _q2 > 0, f'{1000 * (_q1 + _q2):.0f} nC stay behind')\n_tell(3, abs(_q1) <= 0.1301 and abs(_q1) > 0, f'{1000 * abs(_q1):.0f} nC')\n_tell(4, 0 < _b[0] <= 0.3, f'{abs(_b[0]):.2f} mA')\n_tell(5, _a[1] + _b[1] <= 0.6, f'{_a[1] + _b[1]:.2f} ms')\n"),
    goals: [["The first half wakes the fibre", said(1)], ["No charge stays behind", said(2)], ["At most 130 nC in each half, to save the battery", said(3)], ["The second half stays at 0.3 mA or less", said(4)], ["The whole pulse is over within 0.6 ms", said(5)]],
    hints: ["The strength that is needed: rheobase × (1 + chronaxie / width). Charge is strength × width.", "Put the first into the second: the charge that is needed is rheobase × (width + chronaxie). So a shorter pulse needs less charge.", "0.5 × (width + 0.2) must not be more than 0.13. After that, the second half has to carry the same charge at 0.3 mA."],
    answer: "first = (-2.5, 0.05)       # (mA, ms)\nsecond = (0.25, 0.5)\n",
    then: "Engineers of implants argue about exactly these five numbers. The order in which you solved them, threshold first, then charge, then the second half, is theirs too.",
  });
  NL.build({
    of: "brain", title: "A guardian of your own", text: ["At 1.5 seconds this brain slides into a seizure. Write something that watches it, stays quiet while all is well, and ends the seizure when it comes.", "`place.recent(400)` gives the last 400 ms of one region. In the healthy brain it swings by about 4, in the seizure by about 25. Setting the excitation back to 3.25 ends it."],
    see: { key: "build-brain", script: true, wait: "Press Run. The brain runs for five seconds of its life." }, lang: "python",
    start: "import neurolab as nl\n\nbrain = nl.Brain(\"rest\", drive=80, back=0)\nplace = brain[\"precentral left\"]\nacted = []                       # put the time here when you act: acted.append(brain.t)\n\ndef excitation(value):\n    for region in brain:\n        region.excite = value\n\n@brain.at(1500)\ndef seizure():\n    excitation(5)\n\n# your guardian\n",
    test: TEST("brain.run(5000)\n_w = place.recent(1000)\n_swing = _w.max() - _w.min()\n_tell(1, not [t for t in acted if t < 1500], 'it acted at %.0f ms' % acted[0] if acted and acted[0] < 1500 else '')\n_tell(2, any(1500 <= t <= 3000 for t in acted), 'it acted at %.0f ms' % acted[0] if acted else 'it never acted')\n_tell(3, _swing < 10, f'it swings by {_swing:.0f}')\n"),
    goals: [["It leaves the healthy brain alone", said(1)], ["It acts within 1.5 s of the seizure", said(2)], ["At the end the brain is calm", said(3)]],
    hints: ["Something has to look again and again: a function under `@brain.every(100)` is called every 100 ms.", "Inside: take the last 400 ms, and how far it swings, which is the largest value minus the smallest.", "If the swing is above a limit between 4 and 25, call `excitation(3.25)` and write down the time."],
    answer: "import neurolab as nl\n\nbrain = nl.Brain(\"rest\", drive=80, back=0)\nplace = brain[\"precentral left\"]\nacted = []                       # put the time here when you act: acted.append(brain.t)\n\ndef excitation(value):\n    for region in brain:\n        region.excite = value\n\n@brain.at(1500)\ndef seizure():\n    excitation(5)\n\n@brain.every(100)\ndef guard():\n    wave = place.recent(400)\n    if not acted and wave.max() - wave.min() > 12:\n        excitation(3.25)\n        acted.append(brain.t)\n",
    then: "Measure, decide, act: you wrote all three. Devices that work in this way are implanted in people with epilepsy today, and they too have to live with false alarms.",
  });
})(globalThis.NL || (globalThis.NL = {}));
