"""Runs one script for the Studio: shows its figures, and says plainly where it stopped."""

from __future__ import annotations

import os
import runpy
import sys
import traceback
from pathlib import Path
from typing import Any


def _keep_figures(folder: Path) -> None:
    """Whatever matplotlib would show goes to the Studio as a picture. Nothing happens for scripts that do not use it."""
    import importlib.abc
    import importlib.util

    class Finder(importlib.abc.MetaPathFinder):
        busy = False

        def find_spec(self, name: str, path: Any, target: Any = None) -> Any:
            if name != "matplotlib.pyplot" or Finder.busy:
                return None
            Finder.busy = True
            try:
                spec = importlib.util.find_spec(name)
            finally:
                Finder.busy = False
            if spec is None or spec.loader is None:
                return spec
            loader, load = spec.loader, spec.loader.exec_module

            def exec_module(module: Any) -> None:
                load(module)
                module.show = lambda *a, **k: save_all(module)

            loader.exec_module = exec_module  # type: ignore[method-assign]
            return spec

    def save_all(plt: Any) -> None:
        for number in plt.get_fignums():
            count = len(list(folder.glob("figure-*.png"))) + 1
            fresh = folder / f"figure-{count:03d}.part"
            plt.figure(number).savefig(fresh, dpi=150, bbox_inches="tight", format="png")
            fresh.replace(folder / f"figure-{count:03d}.png")
            plt.close(number)

    _keep_figures.save = save_all  # type: ignore[attr-defined]
    sys.meta_path.insert(0, Finder())


def main() -> int:
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script)]
    sys.path[0] = str(script.parent)
    folder = Path(os.environ.get("NEUROLAB_STAGE") or ".")
    _keep_figures(folder)
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else (1 if stop.code else 0)
    except KeyboardInterrupt:
        return 130
    except BaseException as error:  # noqa: B036  whatever a script raises, its author wants to see it
        _tell(error, script)
        return 1
    finally:
        if "matplotlib.pyplot" in sys.modules:
            _keep_figures.save(sys.modules["matplotlib.pyplot"])  # type: ignore[attr-defined]
        sys.stdout.flush()
    return 0


def _tell(error: BaseException, script: Path) -> None:
    """The mistake first, then only the lines of the script itself."""
    line = 0
    if isinstance(error, SyntaxError) and error.filename and Path(error.filename) == script:
        line = error.lineno or 0
    places = [f for f in traceback.extract_tb(error.__traceback__) if Path(f.filename) == script]
    if places:
        line = places[-1].lineno or 0
    text = str(error.args[0]) if isinstance(error, KeyError) and error.args else str(error)
    print(f"\n{type(error).__name__}: {text}", file=sys.stderr)
    for place in places:
        print(f"  line {place.lineno}: {place.line}", file=sys.stderr)
    if line:
        print(f"\x1eLINE {line}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    sys.exit(main())
