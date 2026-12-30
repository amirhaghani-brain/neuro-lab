"""Run many simulations at once, one on each processor."""

from __future__ import annotations

import multiprocessing
import os
import threading
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from typing import Any, Callable, List, Optional, Sequence


def run_all(work: Callable[[Any], Any], jobs: Sequence[Any], progress: Optional[Callable[[float], None]] = None) -> List[Any]:
    """The result of ``work(job)`` for every job, in order. ``work`` has to be a function of a module."""
    workers = min(len(jobs), os.cpu_count() or 1)
    if workers > 1:
        # Copying a program while it has several threads can freeze the copy, so a dashboard starts clean ones.
        known = multiprocessing.get_all_start_methods()
        way = "fork" if "fork" in known and threading.active_count() == 1 else "forkserver" if "forkserver" in known else "spawn"
        try:
            out: List[Any] = [None] * len(jobs)
            with warnings.catch_warnings(), ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context(way)) as pool:
                warnings.filterwarnings("ignore", message=".*multi-threaded, use of fork.*", category=DeprecationWarning)
                asked = {pool.submit(work, job): k for k, job in enumerate(jobs)}
                try:
                    for n, done in enumerate(as_completed(asked), 1):
                        out[asked[done]] = done.result()
                        if progress:
                            progress(n / len(jobs))
                except BaseException:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
            return out
        except (BrokenProcessPool, PermissionError, NotImplementedError):
            pass  # no processes allowed here, so do them one after the other
    out = []
    for n, job in enumerate(jobs, 1):
        out.append(work(job))
        if progress:
            progress(n / len(jobs))
    return out
