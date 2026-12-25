"""One look for every page that NeuroLab makes: the same colours and the same letters."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONTS = {"__SANS__": "plex-sans.woff2", "__MONO__": "plex-mono.woff2", "__MATH__": "stix-math.woff2"}
MARK = "/*__LOOK__*/"


@lru_cache(maxsize=4)
def look(folder: str = "", maths: bool = True) -> str:
    """The shared style sheet. The fonts are inside it, unless FOLDER says where a page can fetch them."""
    css = (HERE / "look.css").read_text(encoding="utf-8")
    if not maths:
        css = css[: css.index("/*MATH*/")] + css[css.index("/*END*/") + 7:]
    for mark, name in FONTS.items():
        if mark not in css:
            continue
        inside = "data:font/woff2;base64," + base64.b64encode((HERE / "fonts" / name).read_bytes()).decode("ascii")
        css = css.replace(mark, f"{folder}{name}" if folder else inside)
    return css


def dressed(page: str, maths: bool = False) -> str:
    """PAGE with the shared style where it asks for it. MATHS adds the letters that equations need."""
    return page.replace(MARK, look("", maths))
