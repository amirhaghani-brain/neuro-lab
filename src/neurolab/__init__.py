"""NeuroLab: simulate, record, fit and check neurons from the terminal."""

from typing import Any

__version__ = "0.5.0b2"

_API = ("Brain", "Cell", "connectome", "Flow", "Network", "Recording", "Run", "Stimulus", "Trace", "Shape", "decode", "digits", "export", "grow", "neuro", "open_model", "open_recording", "plot",
        "practice", "read_swc", "recording", "save", "show", "simulate", "sort")


def __getattr__(name: str) -> Any:
    # Loaded on first use, so that `lab --help` does not wait for numpy.
    if name in _API:
        from . import api

        return getattr(api, name)
    raise AttributeError(f"module 'neurolab' has no attribute '{name}'")


def __dir__() -> list:
    return sorted([*globals(), *_API])
