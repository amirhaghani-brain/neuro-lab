# The maths you need

Eleven ideas, each with a small project. You need less mathematics for neuroscience than people say, but you need it in your hands. Each idea here has a formula, a few lines of Python and a question. Copy the lines into the [Station](#studio), press Run, then change the numbers.

You do not have to read this from top to bottom. Come here when a lesson uses a word you want to understand better. The projects on the **Learn** page do the same ideas with moving pictures.

## Rates of change

**What it is for.** Every model of a neuron is a rule for how fast something changes. The voltage of the simplest one follows this rule:

[[formula tau*dv/dt = rest - v + R*I | Left: how fast the voltage v moves, times the time constant. Right: the pull back to rest, and the push of the input.]]

$dv/dt$ is read "dee vee dee tee". It is the slope of the voltage: how many millivolts per millisecond. A computer cannot take infinitely small steps, so it takes small ones: slope times step, again and again. That is **Euler's method**, from 1768.

```python Follow the slope
import numpy as np
import neurolab as nl

tau, rest, R, I = 20.0, -65.0, 10.0, 1.2      # ms, mV, megaohm, nA
lines, names = [], []
for step in (10.0, 1.0):                      # a coarse and a fine step, in ms
    t = np.arange(0, 100 + step, step)
    v = np.full(len(t), rest)
    for k in range(len(t) - 1):
        slope = (rest - v[k] + R * I) / tau
        v[k + 1] = v[k] + slope * step
    lines.append((t, v)); names.append(f"steps of {step:g} ms")

exact = rest + R * I * (1 - np.exp(-t / tau))
print(f"largest error with small steps: {np.abs(v - exact).max():.2f} mV")
nl.plot(*lines, (t, exact), names=[*names, "exact"], x="ms", y="mV", title="Three ways to the same curve")
```

[[answer What happens with a step of 45 ms?]]
It overshoots, comes back too far, and swings ever wider. For this rule a step longer than twice the time constant, here 40 ms, never settles. That is why [NeuroLab repeats a run with a finer step](#trust) before it trusts it.
[[end]]

## Exponentials and logarithms

**What they are for.** Whatever loses a fixed share of itself in every moment fades as an **exponential**. Voltages, synapses, drugs in the blood and radioactive atoms all do it.

[[formula v = v_inf + (v_0 - v_inf)*exp(-t/tau) | Start at one value, end at another. After one time constant 37% of the way is left, after two 14%, after three 5%.]]

The **logarithm** asks the question the other way round: how long until? A neuron fires when its voltage reaches the threshold, so the logarithm gives its rate.

[[formula T = tau*ln((v_inf - rest)/(v_inf - thr)) | The time from rest to the threshold.]]

```python How long until it fires?
import numpy as np
import neurolab as nl

tau, rest, thr, R = 20.0, -65.0, -50.0, 10.0
for I in (1.6, 2.0, 3.0):
    end = rest + R * I
    T = tau * np.log((end - rest) / (end - thr))
    run = nl.simulate("lif", 500, params={"I": I, "R": R, "tau_m": tau, "v_rest": rest, "v_reset": rest, "v_th": thr, "t_ref": 0}, dt=0.01)
    print(f"{I} nA: {T:.1f} ms by the formula, {np.diff(run.spike_times).mean():.1f} ms in the simulation")
```

[[answer What does the formula say when the input is too weak?]]
Then `end` lies below the threshold, and you would take the logarithm of a negative number. There is no such time: the neuron never fires. Python answers `nan`, "not a number".
[[end]]

## Resting points and stability

**What they are for.** Where the rate is zero, nothing moves. Such a place is an **equilibrium**. But will it come back after a small push? Look at the slope of the rate there. If it is negative, a push fades: the place is **stable**, like a marble in a bowl. If it is positive, the push grows: a marble on a hill.

[[formula dv/dt = v - v^3/3 + I]]

```python Three resting points
import numpy as np
import neurolab as nl

I = 0.0
rate = lambda v: v - v**3 / 3 + I
places = sorted(r.real for r in np.roots([-1 / 3, 0, 1, I]) if abs(r.imag) < 1e-9)
for v in places:
    slope = 1 - v**2                          # the derivative of the rate
    print(f"v = {v:+.2f}: slope {slope:+.1f}, {'stable' if slope < 0 else 'unstable'}")

v = np.linspace(-2.4, 2.4, 200)
nl.plot((v, rate(v)), (v, 0 * v), names=["rate", "zero"], x="v", y="dv/dt", title="Where the curve crosses zero, nothing moves")
```

Two stable places with a hill between them: this system can remember one of two things. The middle one is a threshold. Set `I = 0.8` and only one place is left.

[[answer How does this become a spike?]]
Add a second, slow variable that pushes `I` up and down. The system then jumps from one stable place to the other and back, for ever. That is the model of FitzHugh and Nagumo. The project "Draw the map a neuron moves on" does it, and [lesson 3](#lesson-3) finds the exact input at which it starts.
[[end]]

## Chance: the mean and the scatter

**What it is for.** Neurons do not repeat themselves. Count the spikes in many equal windows and you get many numbers. Two of them say most: the **mean**, and the **variance**, which is the average squared distance from the mean. Its root is the **standard deviation**.

When events come independently at a steady rate, their number follows **Poisson's** law, and the variance equals the mean.

[[formula p(n) = lambda^n*exp(-lambda)/factorial(n) | The chance of n events when lambda are expected.]]

```python Count and average
import numpy as np

rng = np.random.default_rng(1)
counts = rng.poisson(4, size=100_000)         # spikes in 100 ms at 40 per second
print(f"mean {counts.mean():.2f}, variance {counts.var():.2f}")

for n in (10, 100, 1000):                     # how far is an average of n windows from the truth?
    averages = rng.poisson(4, size=(5000, n)).mean(axis=1)
    print(f"average of {n:4d} windows: off by {averages.std():.3f}, and 2/sqrt(n) is {2 / np.sqrt(n):.3f}")
```

This is the most useful rule in experimental science: the error of an average shrinks with $sqrt(n)$. To halve it you need four times as much data.

[[answer Real neurons often have a variance larger than their mean. What does that mean?]]
Something else changes from window to window, such as attention or sleepiness, and all spikes in a window share it. The ratio of variance to mean is called the **Fano factor**. `lab analyze train` measures it.
[[end]]

## Arrows and the dot product

**What they are for.** A list of numbers is a **vector**. Think of an arrow. The **dot product** of two lists multiplies them place by place and adds up. It is large when the arrows point the same way, zero when they stand at a right angle.

[[formula a·b = sum(a_i*b_i, i) = abs(a)*abs(b)*cos(phi)]]

A neuron does this all day: inputs times synaptic strengths, added up. So does every decoder.

```python Read a direction from forty neurons
import numpy as np

rng = np.random.default_rng(2)
likes = np.linspace(0, 2 * np.pi, 40, endpoint=False)           # the direction each neuron prefers
arrows = np.column_stack([np.cos(likes), np.sin(likes)])

true = np.radians(70)
toward = np.array([np.cos(true), np.sin(true)])
rates = 20 + 15 * arrows @ toward                               # 40 dot products in one go
spikes = rng.poisson(rates * 0.3)                               # 300 ms of listening

guess = (spikes - spikes.mean()) @ arrows                       # add the arrows, each as long as its count
print(f"true 70 degrees, decoded {np.degrees(np.arctan2(guess[1], guess[0])):.0f} degrees")
```

[[answer Listen for 30 ms instead of 300. How much worse is it?]]
Ten times fewer spikes, so the error grows by about $sqrt(10)$, some three times. Chance and vectors meet here. The project "Move a cursor with spikes" lets you steer with this.
[[end]]

## Matrices and their own directions

**What they are for.** A **matrix** is a table of numbers. For a network, row and column say who listens to whom. One line, $input = W*r$, sends the activity of all cells through all synapses at once.

Most vectors come out of a matrix pointing elsewhere. A few keep their direction and only get longer or shorter. They are the **eigenvectors**, and the stretch is the **eigenvalue**. In the network below activity fades at rate 1 and is fed back through $W$. It dies out as long as the largest eigenvalue is below 1.

```python When does a network explode?
import numpy as np
import neurolab as nl

rng = np.random.default_rng(3)
wires = rng.random((50, 50)) * (rng.random((50, 50)) < 0.2)     # who excites whom
largest = np.abs(np.linalg.eigvals(wires)).max()

curves, names = [], []
for gain in (0.8, 0.98, 1.02):
    W = wires * gain / largest
    r = np.ones(50)
    seen = []
    for _ in range(2000):                                       # 200 time constants, in small steps
        r = r + 0.1 * (-r + W @ r)
        seen.append(r.mean())
    curves.append((np.arange(2000) * 0.1, seen)); names.append(f"largest eigenvalue {gain}")
    print(f"{gain}: activity goes from 1 to {seen[-1]:.3g}")
nl.plot(*curves[:2], names=names, x="time", y="activity", title="Close to 1 the network forgets slowly")
```

[[answer Why might a brain want to sit just below 1?]]
There it forgets slowly, so it can hold on to an input for a while and add up evidence. Above 1 it has a seizure. Whether the brain tunes itself to this edge is an open and lively question.
[[end]]

## Going downhill

**What it is for.** To fit a model or train a network, first say how wrong it is with one number, the **loss**. Then change every setting a little in the direction that makes the loss smaller. That direction comes from the **gradient**: the list of all slopes.

[[formula w_new = w - eta*dL/dw | The old value minus the learning rate times the slope of the loss.]]

```python Measure a time constant by walking downhill
import numpy as np

rng = np.random.default_rng(4)
t = np.arange(0, 100.0)
seen = np.exp(-t / 18.0) + rng.normal(0, 0.03, len(t))          # a noisy decay, 18 ms

tau, rate = 5.0, 600.0
for step in range(200):
    model = np.exp(-t / tau)
    error = model - seen
    slope = np.mean(2 * error * model * t / tau**2)             # chain rule: loss, then curve, then tau
    tau -= rate * slope
print(f"found {tau:.1f} ms")
```

The line with `slope` is the **chain rule**: how the loss follows the error, times how the error follows `tau`. In a deep network the same rule runs backwards through every layer. That is all that **backpropagation** is.

[[answer What if the learning rate is far too large?]]
The step jumps over the valley and lands higher on the other side. Try `rate = 60_000`. Too small a rate is safe but slow. The project "Teach networks to read your handwriting" lets you feel both.
[[end]]

## Waves and spectra

**What they are for.** Any signal can be written as a sum of waves. **Fourier's** transform finds how strong each one is. For brain waves this is the first thing to look at: 10 a second at the back of the head with closed eyes, 40 a second in a busy patch of cortex.

```python Find a hidden rhythm
import numpy as np
import neurolab as nl

rng = np.random.default_rng(5)
t = np.arange(0, 20, 1 / 250)                                   # 20 s, 250 samples a second
signal = 0.4 * np.sin(2 * np.pi * 10 * t) + rng.normal(0, 1, len(t))

waves = np.fft.rfft(signal)
power = np.abs(waves) ** 2 / len(t)
hz = np.fft.rfftfreq(len(t), 1 / 250)
print(f"strongest at {hz[1:][power[1:].argmax()]:.1f} Hz")
nl.plot((t[:250], signal[:250]), x="s", title="You cannot see it here")
nl.plot((hz[1:1000], power[1:1000]), x="Hz", y="power", title="And here you cannot miss it")
```

Two rules to remember. The finest detail in frequency is one divided by the length of the recording: 20 s give 0.05 Hz. And nothing faster than half the sampling rate can be seen. It does not vanish but shows up disguised as something slower, which is called **aliasing**.

[[answer A recording has 100 samples a second. A pump hums at 90 Hz. Where will you see it?]]
At 10 Hz, right on top of the alpha rhythm. That is why amplifiers remove fast waves before they take samples.
[[end]]

## Folding one signal into another

**What it is for.** Each spike leaves a small bump of current in the next neuron. Bumps that overlap add up. "Place a copy of the bump at every spike and add" is a **convolution**. Smoothing, filtering and the echo of a room are the same thing.

```python Spikes become a current
import numpy as np
import neurolab as nl

dt, tau = 0.1, 5.0
t = np.arange(0, 200, dt)
spikes = np.zeros(len(t))
for at in (200, 250, 300, 900, 1400, 1420):
    spikes[at] = 1

bump = np.exp(-np.arange(0, 50, dt) / tau)
folded = np.convolve(spikes, bump)[:len(t)]                     # a copy of the bump for every spike

s, stepped = 0.0, []                                            # the same as an equation: ds/dt = -s/tau
for one in spikes:
    s = s * np.exp(-dt / tau) + one
    stepped.append(s)
print(f"largest difference between the two: {np.abs(folded - stepped).max():.1e}")
nl.plot((t, folded), x="ms", y="current", title="Six spikes, one current")
```

Two very different programs, one answer. (The tiny difference is there because the bump was cut off after 50 ms.) The second needs one multiplication per step, however long the bump is. That is how every simulator of large networks does it.

## Curvature and spreading

**What it is for.** The **second derivative** compares a place with the average of its neighbours. If it is lower than they are, something flows in. Heat, ink in water and the voltage along a dendrite all follow this.

[[formula tau*dV/dt = lambda^2*d2V/dx2 - V | Spread along the branch, minus the leak through the membrane.]]

In the end the voltage fades along the branch as an exponential. The distance over which it falls to 37% is the **length constant**.

[[formula lambda = sqrt(d*R_m/(4*R_i)) | Diameter d, resistance of the membrane and of the inside.]]

```python How far does a signal reach?
import numpy as np
import neurolab as nl

d, Rm, Ri = 2e-4, 20_000.0, 150.0                               # cm, ohm cm2, ohm cm: a dendrite 2 um thick
length = np.sqrt(d * Rm / (4 * Ri)) * 1e4                       # in um
print(f"length constant: {length:.0f} um")

dx, dt, tau = 20.0, 0.001, 20.0                                 # um, ms, ms
x = np.arange(0, 4000, dx)
V = np.zeros(len(x))
for _ in range(100_000):                                        # 100 ms
    V[0] = 10.0                                                 # held at 10 mV at one end
    curve = np.zeros(len(x))
    curve[1:-1] = (V[:-2] - 2 * V[1:-1] + V[2:]) / dx**2
    V += dt / tau * (length**2 * curve - V)
V[0] = 10.0
print(f"simulated: down to 37% after {np.interp(-10 / np.e, -V, x):.0f} um")
nl.plot((x, V), (x, 10 * np.exp(-x / length)), names=["simulated", "exponential"], x="um", y="mV", title="The voltage along a dendrite")
```

[[answer A dendrite twice as thick: how much further does the signal reach?]]
$sqrt(2)$, so 1.4 times. The squid went the same way: its axon is up to a millimetre thick because a thick cable is a fast one. Mammals wrap theirs in myelin instead. The project "Wake a nerve from outside" is built on this curvature.
[[end]]

## Is it real or luck?

**What it is for.** Two things rise and fall together a little. Does it mean anything? **Correlation** puts a number between −1 and 1 on it. To find out what luck alone would give, destroy the connection on purpose and measure again, many times.

```python Shuffle it
import numpy as np

rng = np.random.default_rng(6)
n = 30
attention = rng.normal(size=n)
rate = 0.5 * attention + rng.normal(size=n)                     # there is a weak link

found = np.corrcoef(attention, rate)[0, 1]
luck = [np.corrcoef(rng.permutation(attention), rate)[0, 1] for _ in range(5000)]
p = (np.sum(np.abs(luck) >= abs(found)) + 1) / (5000 + 1)
print(f"correlation {found:.2f}, and luck reaches that in {100 * p:.1f}% of all shuffles")
```

That share is the **p-value**. It is not the chance that you are wrong. It says how often luck alone would look at least this good. If you test 20 things, one of them will probably fall below 5% by luck, so say how many you tried.

[[answer The rate is now measured every millisecond, and neighbouring values are nearly the same. Is shuffling still fair?]]
No. Shuffling breaks the smoothness too, so luck looks weaker than it is. Shift one signal against the other in a circle instead. This mistake is common in published work.
[[end]]

## Where to go from here

| You want to | Go to |
| :-- | :-- |
| Do this with moving pictures | The **Learn** page of [the Studio](#studio) |
| Turn an equation into a neuron | [Neuro](#neuro) |
| See when a neuron starts to fire, exactly | [Phase planes and bifurcations](#dynamics) |
| Look up a word | [Words](#words) |

Books that people come back to: Dayan and Abbott, *Theoretical Neuroscience* (2001). Gerstner, Kistler, Naud and Paninski, *Neuronal Dynamics* (2014), free at neuronaldynamics.epfl.ch. Strogatz, *Nonlinear Dynamics and Chaos*.
