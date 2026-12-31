"""What a person is learning in the projects of the Studio, and how an assistant may help with it.

The Studio keeps on this computer which tasks were solved by oneself, which ideas
come back when, and which step is open. ``lab learning`` shows it, and the server
for AI assistants hands it on together with the rules below.

The rules are the ones that the better studies of AI tutors have in common. An
assistant that simply gives answers made people solve more exercises and then do
worse in the exam without it (Bastani et al. 2025). See docs/learning.md.
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List

from ..core.workspace import _settings_file

RULES = (
    "Ask first what the person has tried or expects, and wait for the answer. Do not explain before that.",
    "One short step for each message, and one question at its end. Plain words. Explain a new term when it first comes up.",
    "Give the smallest hint that lets them go on. Use the hints of the step in their order.",
    "'solution' is for you, so that you know where this leads. Do not show it, and do not write the code or the number for them. "
    "If they ask for it outright after a real try, explain it, and then give them a similar case with other numbers to solve alone.",
    "Do not guess numbers. Let the person say what they expect, then run it with the tools of this server, and compare.",
    "If 'here' says that it is a review, do not help before they have answered. It tests what they still know.",
    "At the end let them say in their own words why it works. Correct what is wrong, plainly and without praise for nothing.",
)


def progress() -> Dict[str, Any]:
    """What the Studio last wrote down about the projects."""
    try:
        desk = json.loads(_settings_file().with_name("studio.json").read_text(encoding="utf-8"))
        kept = desk.get("learning") if isinstance(desk, dict) else None
    except (OSError, ValueError):
        kept = None
    if not isinstance(kept, dict) or not isinstance(kept.get("projects"), list):
        return {"projects": [], "note": "Nothing yet. The projects are in the Studio: lab studio --at learn"}
    now = 1000 * time.time()
    ideas: List[Dict[str, Any]] = [i for i in kept.get("ideas") or [] if isinstance(i, dict)]
    waiting = [i for i in ideas if isinstance(i.get("due"), (int, float)) and i["due"] <= now]
    found = {"here": kept.get("here"), "projects": kept["projects"], "waiting": len(waiting), "ideas": [
        {"idea": i.get("name"), "project": i.get("project"), "right in a row": i.get("n", 0), "last time": i.get("last") or "not asked yet",
         "comes back in days": max(0, round((i["due"] - now) / 864e5)) if isinstance(i.get("due"), (int, float)) else None} for i in ideas]}
    hours = (now - float(kept.get("at") or now)) / 36e5
    if hours > 2:
        found["note"] = f"Written down {round(hours) if hours < 48 else round(hours / 24)} {'hours' if hours < 48 else 'days'} ago. Ask whether this is still where they are."
    return found


def lesson() -> Dict[str, Any]:
    """The same for an assistant, with the rules in front."""
    return {"rules for you, the tutor": list(RULES), **progress()}


def request(about: str = "") -> str:
    """What the person says by choosing "Teach me" in their assistant."""
    topic = f"I want to understand this: {about.strip()}. " if about.strip() else "Start where I am. "
    return (f"Be my tutor for NeuroLab. {topic}First call the tool `learning`. It says what I have done, which step is open and what I "
            "forgot. Then follow these rules:\n" + "\n".join(f"{n}. {rule}" for n, rule in enumerate(RULES, 1)))
