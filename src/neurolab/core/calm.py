"""One thread for linear algebra.

NeuroLab works with small matrices. For those, the threads of the linear algebra library
bring nothing, and on a busy computer they wait for each other: a decoder that takes one
second then takes a minute. So NeuroLab asks for one thread, and only for itself. Programs
that it starts for you get the settings you had.
"""

import os
from typing import Dict, List

KEYS = ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
_set_here: List[str] = []


def one_thread() -> None:
    """Has to be called before NumPy is loaded. Your own settings are left alone."""
    if "OMP_NUM_THREADS" in os.environ:
        return
    for key in KEYS:
        if key not in os.environ:
            os.environ[key] = "1"
            _set_here.append(key)


def your_env() -> Dict[str, str]:
    """The environment as it was before NeuroLab changed it, for your own programs."""
    return {k: v for k, v in os.environ.items() if k not in _set_here}
