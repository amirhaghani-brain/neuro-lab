// Project 2: functions, slopes and logarithms, by measuring how a neuron answers its input.
"use strict";
(NL => {
  const num = NL.num, clamp = NL.clamp, { near, curve, frame, put, station, key, squid } = NL.teach;
  const NEURON = "neuron leaky\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 20 ms\n  fire when v > -50, then v = rest, pause 2 ms\n\ncell A\npush A with 2\n";
  const rate = I => { const x = 10 * I; return x <= 15 ? 0 : 1000 / (2 + 20 * Math.log(x / (x - 15))); };
  const bench = { neuro: NEURON, charts: ["volt", "rate"], pace: 100, knobs: { I: { label: "Input", path: "push_1.current", low: 0, high: 5, value: 2, step: .01 } }, rate: { low: 0, high: 5 } };
  const answer = { ...bench, key: "answer" }, curveBench = { ...bench, key: "curve", charts: ["rate", "volt"] };
  const old = { key: "squid", neuro: squid("push A with 4"), charts: ["rate", "volt"], pace: 100, knobs: { I: { label: "Input", path: "push_1.current", low: 0, high: 20, value: 4, step: .1 } }, rate: { low: 0, high: 20 } };

  // The f-I curve with a line through two of its points: from a difference to a slope.
  NL.plays.slope = ui => {
    const s = ui.s; if (!("I" in s)) s.I = 2.6; if (!("d" in s)) s.d = 1.4; const slope = () => (rate(s.I + s.d) - rate(s.I)) / s.d;
    ui.chart((g, w, h, c) => {
      const C = NL.C, b = c.box = { x: 52, y: 38, w: w - 68, h: h - 70 }, [px, py] = NL.axes(g, b, [1, 5], [0, 115], { xlabel: "input", ylabel: "spikes per second" }), x0 = s.I, x1 = s.I + s.d, y0 = rate(x0), y1 = rate(x1), k = slope();
      NL.clip(g, b, () => { NL.line(g, curve(rate, 1.5001, 5, 400).map(([x, y]) => [px(x), py(y)]), C.a, 3); NL.line(g, [[px(1), py(y0 - k * (x0 - 1))], [px(5), py(y0 + k * (5 - x0))]], C.b, 1.8); if (s.d > .25) { NL.line(g, [[px(x0), py(y0)], [px(x1), py(y0)]], C.soft, 1.5, [4, 4]); NL.line(g, [[px(x1), py(y0)], [px(x1), py(y1)]], C.soft, 1.5, [4, 4]); } });
      if (s.d > .25) { NL.tag(g, `${num(s.d, 2)} more input`, (px(x0) + px(x1)) / 2, py(y0) + 16, { align: "center" }); NL.tag(g, `${num(y1 - y0, 3)} Hz more`, px(x1) + 10, (py(y0) + py(y1)) / 2); } NL.dot(g, px(x1), py(y1), 6, C.b, C.panel, 2); NL.dot(g, px(x0), py(y0), 9, C.a, C.panel, 3); key(g, [["the neuron", C.a], [`a line with slope ${num(k, 3)}`, C.b]], b.x);
    }, { label: "How often the neuron fires for every input, with a line that shows its slope", cursor: "ew-resize", drag: ([u]) => ui.scene.set("I", clamp(+(1 + u * 4).toFixed(2), 1.52, 4.4)) });
    return { knobs: { I: { label: "Input", low: 1.52, high: 4.4, value: s.I, step: .01 }, d: { label: "Distance to the second point", low: .01, high: 1.6, value: s.d, step: .01 } }, get slope() { return slope(); } };
  };
  // One climb from rest to the threshold, and how long it takes.
  NL.plays.climb = ui => {
    const s = ui.s; if (!("I" in s)) s.I = 3; const tau = s.tau || 20, end = 3 * tau, when = () => tau * Math.log(10 * s.I / (10 * s.I - 15));
    ui.chart((g, w, h, c) => { const C = NL.C, b = c.box = { x: 50, y: 46, w: w - 66, h: h - 78 }, [px, py] = NL.axes(g, b, [0, end], [0, 52], { xlabel: "ms", ylabel: "mV above rest" }), f = t => 10 * s.I * (1 - Math.exp(-t / tau)), t = when(); NL.clip(g, b, () => { NL.line(g, curve(f, 0, end).map(([x, y]) => [px(x), py(y)]), C.edge, 2, [5, 5]); NL.line(g, curve(f, 0, t).map(([x, y]) => [px(x), py(y)]), C.a, 3); NL.line(g, [[px(0), py(15)], [px(end), py(15)]], C.c, 1.6); NL.line(g, [[px(t), py(15)], [px(t), py(0)]], C.soft, 1.5, [4, 4]); }); NL.dot(g, px(t), py(15), 8, C.a, C.panel, 3); NL.tag(g, `fires after ${num(t, 3)} ms`, px(t) + 14, py(15) + 18); key(g, [["voltage", C.a], ["threshold", C.c], ["where it was heading", C.edge]], b.x); }, { label: "The climb to the threshold" });
    return { knobs: { I: { label: "Input", low: 1.55, high: 5, value: s.I, step: .05 } }, get when() { return when(); } };
  };

  const SCRIPT = line => `import math
import neurolab as nl

tau, R, height, pause = 20, 10, 15, 2    # ms, MOhm, mV, ms

def rate(I):
    """Spikes per second of a leaky neuron, without simulating it."""
    if R * I <= height:
        return 0
    climb = ${line}
    return 1000 / (pause + climb)

program = """
neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 20 ms
  fire when v > -50, then v = rest, pause 2 ms
cell A
push A with %s
"""

pushes = [1, 1.6, 2, 2.5, 3, 4, 5]
counted = [len(nl.neuro(program % I, 1000).spike_times) for I in pushes]
formula = [rate(I) for I in pushes]

nl.plot((pushes, counted), (pushes, formula), names=["simulated", "your formula"],
        x="input", y="Hz", title="One second of simulation against one line of maths")
print("Largest difference:", round(max(abs(a - b) for a, b in zip(counted, formula)), 1), "Hz")
`;

  NL.lesson({
    id: "answers", title: "Measure how a neuron answers", make: "The answer sheet of a neuron: its f-I curve", maths: "Functions, slopes, logarithms", words: ["firate", "rheobase", "ficurve", "gain", "refractory", "class2"],
    picture: (g, w, h, C) => { const b = frame(w, h); put(g, b, curve(rate, 1.5001, 5, 300), [1, 5], [0, 112], C.a, 2.2); put(g, b, [[1, 0], [1.5, 0]], [1, 5], [0, 112], C.a, 2.2); const k = 30; put(g, b, [[1.6, rate(2.4) - k * .8], [4, rate(2.4) + k * 1.6]], [1, 5], [0, 112], C.b, 1.5); },
    steps: [
      { say: "Twice the push. Twice the spikes?", see: answer, set: { I: 2 }, chart: "volt", big: { get: c => [num(Math.round(c.fires())), "Hz"], label: "spikes per second at an input of 2" }, ask: "It fires 34 times per second at an input of 2. What will happen at 4?", guess: [["Exactly double, 68", "That would be a straight line through zero. Neurons are not that simple. Think of the part of the push that only fills the leak."], ["More than double", "Yes, about 88. Much of the first 2 was spent on the leak. Of the next 2, all goes into firing.", true], ["Less than double", "Later, at very high rates, that is true. Not here."]], then: "Try it: pull the input to 4 in the next step." },
      { say: "How weak may the push be?", see: answer, chart: "volt", knobs: ["I"], ask: "Find the weakest push that still makes it fire.", now: c => c.fires() ? `At ${num(c.s.I)} it fires ${num(c.fires(), 2)} times per second.` : `At ${num(c.s.I)} it is silent.`, check: c => c.s.I <= 1.56 && c.s.I > 1.49 && c.hold(c.live.time - c.live.last[0] < 400, 400), hint: "You worked it out in project 1: which input just reaches −50 mV?", show: { I: 1.54 }, then: "This weakest push is called the [[rheobase]]. Here it is 1.5, exactly what $rest + R*I = -50$ says." },
      { word: "ficurve", see: curveBench, chart: "rate", set: { I: 2 }, text: "On the right NeuroLab measures it for you: one simulation for every point. A curve like this is a **function**: put in a number, get out exactly one number.", ask: "Click the place on the curve where it fires 60 times per second.", knobs: ["I"], enter: c => { c.bench.onPick = v => c.scene.set("I", v); }, now: c => `${num(c.s.I)} gives ${num(c.fires(), 2)} Hz.`, check: c => near(rate(c.s.I), 60, 4), show: { I: 2.89 }, then: "You have read a function backwards: from the answer to the input. Neuroengineers do this when they ask how strongly to stimulate." },
      { say: "How steep is it?", see: { key: "slope", play: "slope", s: { I: 2.6, d: 1.4 } }, text: "Take two points of the curve. How much higher is the second, for each unit further to the right? That is the slope.", sum: c => ["slope = (f_2 - f_1) / d", { f_2: rate(c.s.I + c.s.d), f_1: rate(c.s.I), d: c.s.d, slope: c.made.slope }], ask: "Bring the second point so close that the line only touches the curve.", knobs: ["d"], check: c => c.s.d <= .04, show: { d: .01 }, then: "That is a **derivative**: the slope at one point. You take a difference and let the distance shrink. The $v'$ of project 1 is the same thing, with time to the right." },
      { word: "gain", see: { key: "gain", play: "slope", s: { I: 3.6, d: .01 } }, ask: "Find the place where one unit more input would give 30 more spikes per second.", knobs: ["I"], now: c => `The gain here is ${num(c.made.slope, 3)} Hz per unit.`, check: c => c.hold(near(c.made.slope, 30, .8), 500), show: { I: 2.36 }, then: "Near the threshold the curve is steepest. A neuron that sits just below it reacts to the smallest change. The brain uses this to turn its own sensitivity up and down." },
      { say: "How long does one climb take?", see: { key: "climb", play: "climb" }, text: ["The rate follows from the time between two spikes. So ask: when does the curve reach the threshold, 15 mV above rest?", "To get $t$ out of the exponent you need a **logarithm**. $ln(x)$ answers the question: e to which power gives x?"], formula: "t = tau * ln(R*I / (R*I - 15))", ask: "R·I is 30, τ is 20 ms, and ln 2 is 0.69. After how many ms does it fire?", number: { is: 13.86, within: .35, unit: "ms", wrong: v => near(v, .69, .02) ? "Now multiply it by the time constant." : near(v, 6.9, .3) ? "The time constant is 20, not 10." : "" }, hint: "30 / (30 − 15) = 2. Then 20 × ln 2.", then: "Compare it with the point on the right. The maths and the picture agree to the last digit." },
      { say: "Replace the simulation by one line.", see: { key: "script", script: true, wait: "Press Run. It simulates seven neurons and compares them with your formula." }, text: "Now in Python. The function `rate` should give the firing rate without simulating anything. One line is missing: the time of the climb.", ask: "Write the line and run it. The two curves should lie on top of each other.", write: { lang: "python", text: SCRIPT("0                    # <- the time to reach the threshold, in ms"), answer: SCRIPT("tau * math.log(R * I / (R * I - height))") }, now: c => { const m = /Largest difference: ([\d.]+)/.exec(c.out); return m ? `Largest difference: ${m[1]} Hz.` : ""; }, check: c => { const m = /Largest difference: ([\d.]+)/.exec(c.out); return m && +m[1] <= 2; }, hint: "In Python ln is called `math.log`. So: `tau * math.log(R * I / (R * I - height))`.", then: "Seven seconds of simulated life, replaced by one line. That is what theory is for. The last hertz of difference comes from counting whole spikes." },
      { expect: { ask: "You will raise the input slowly. How will this neuron begin to fire?", options: ["With a jump, from silence to many spikes per second", "Very slowly at first, and then faster", "With one spike, and then never again"], right: 0 }, say: "Real neurons can be stubborn.", see: old, set: { I: 4 }, chart: "rate", text: "This is the giant axon of a squid, with the equations that Hodgkin and Huxley published in 1952.", ask: "Raise the input slowly until it fires and goes on firing.", knobs: ["I"], now: c => `Now ${num(Math.round(c.fires()))} spikes per second.`, enter: c => { c.bench.onPick = v => c.scene.set("I", v); }, check: c => c.hold(c.fires() > 30 && c.live.time > 120, 900), show: { I: 10.5 }, then: ["It jumps from silence to about 70 per second. There is nothing in between. Such a neuron is of [[class 2|class2]], and our leaky one is of class 1.", "Now lower the input again. It goes on firing far below the place where it began. Why it does that is the story of project 4."] },
      { end: true, say: "You can read a neuron’s answer sheet.", see: curveBench, chart: "rate", text: "You measured a function, found its slope, and replaced a simulation by a formula. Laboratories draw this curve for nearly every neuron they record." },
    ],
    go: [["Draw the f-I curve of any model", p => p.ctx.open("models", { model: "adex" })], ["Fit a model to a real recording", p => p.ctx.open("tools", { tool: "fit" })], ["Open the squid axon in the Station", station(squid("push A with 7"), "squid.neuro")]],
  });
})(globalThis.NL || (globalThis.NL = {}));
