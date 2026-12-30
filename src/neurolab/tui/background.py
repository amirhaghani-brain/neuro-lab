"""Slow work beside the dashboard, which stops at once when the dashboard closes."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from textual import work
from textual.app import App
from textual.css.query import NoMatches
from textual.worker import get_current_worker


class Stopped(Exception):
    """The dashboard closed, or newer work took the place of this one."""


def aside(group: str, replace: bool = True) -> Callable[..., Any]:
    """Run a method in its own thread. With ``replace``, a new call stops the one before it."""

    def wrap(method: Callable[..., None]) -> Callable[..., Any]:
        @wraps(method)
        def run(self: Any, *args: Any) -> None:
            try:
                method(self, *args)
            except Stopped:
                pass

        return work(thread=True, exclusive=replace, group=group)(run)

    return wrap


def keep_going(*_: Any) -> None:
    """Call this now and then from slow work, for instance as its progress callback."""
    if get_current_worker().is_cancelled:
        raise Stopped


def tell(app: App[Any], what: Callable[..., Any], *args: Any) -> None:
    """Do something on the screen, from a thread."""
    keep_going()
    try:
        app.call_from_thread(what, *args)
    except (NoMatches, RuntimeError):
        if app.is_running and not get_current_worker().is_cancelled:
            raise
        raise Stopped from None
