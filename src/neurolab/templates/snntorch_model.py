#!/usr/bin/env python3
"""Train a spiking network with snnTorch to tell two kinds of input apart.

Each example is a set of 20 noisy firing rates. In one kind the first ten
inputs are a little more active, in the other kind the last ten.
"""

import snntorch as snn
import torch
from snntorch import surrogate
from torch import nn

import neurolab

torch.manual_seed(1)
STEPS = 25  # how many moments the network looks at each example


class SpikingNet(nn.Module):
    def __init__(self, inputs=20, hidden=32, outputs=2, beta=0.9):
        super().__init__()
        # A spike has no slope to learn from, so training uses a smooth stand-in.
        slope = surrogate.fast_sigmoid(slope=25)
        self.first, self.first_cells = nn.Linear(inputs, hidden), snn.Leaky(beta=beta, spike_grad=slope)
        self.second, self.second_cells = nn.Linear(hidden, outputs), snn.Leaky(beta=beta, spike_grad=slope)

    def forward(self, rates):
        first, second = self.first_cells.init_leaky(), self.second_cells.init_leaky()
        hidden_spikes, output_spikes = [], []
        for _ in range(STEPS):
            incoming = (torch.rand_like(rates) < rates).float()  # rates become spikes
            spikes, first = self.first_cells(self.first(incoming), first)
            hidden_spikes.append(spikes)
            spikes, second = self.second_cells(self.second(spikes), second)
            output_spikes.append(spikes)
        return torch.stack(hidden_spikes), torch.stack(output_spikes)


def examples(count):
    kind = torch.randint(0, 2, (count,))
    rates = 0.25 + 0.1 * torch.randn(count, 20)
    rates[:, :10] += 0.12 * (kind == 0)[:, None]
    rates[:, 10:] += 0.12 * (kind == 1)[:, None]
    return rates.clamp(0, 1), kind


def accuracy(net):
    rates, kind = examples(1000)
    with torch.no_grad():
        return (net(rates)[1].sum(0).argmax(1) == kind).float().mean().item()


if __name__ == "__main__":
    net = SpikingNet()
    print(f"Before training: {accuracy(net):.0%} right (50% is guessing)")
    learn = torch.optim.Adam(net.parameters(), lr=5e-3)
    for step in range(150):
        rates, kind = examples(128)
        votes = net(rates)[1].sum(0)  # the output that spikes most wins
        loss = nn.functional.cross_entropy(votes, kind)
        learn.zero_grad()
        loss.backward()
        learn.step()
    print(f"After training:  {accuracy(net):.0%} right")

    # Keep the hidden layer's answer to one example: `lab show last --report` opens it.
    with torch.no_grad():
        hidden, _ = net(examples(1)[0])
    print(f"Saved in {neurolab.save(hidden[:, 0], dt=1.0, title='Hidden layer (snnTorch)').folder}")
