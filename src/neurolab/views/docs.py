"""The documentation, as one page that works offline.

The text is Markdown in ``neurolab/docs``. What can go out of date is written
by the program itself: every command with its options, every tool, model and
data set. A few marks go beyond Markdown, each on a line of its own:

    [[figure phase-fire | What to see in it]]      a chart from docs/figures/phase-fire.json
    [[image workbench.webp | Words for a screen reader | What to see in it]]
    [[formula tau*dv/dt = rest - v + R*I | What it says in words]]
    $tau$                                          a formula inside a sentence
    [[commands]]  [[tools]]  [[blocks]]  [[models]]  [[data]]  [[practice]]
    [[answer How would you test that?]] ... [[end]]    text that stays closed until it is asked for
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import __version__

HERE = Path(__file__).parent
FOLDER = HERE.parent / "docs"
CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:\">\n"

#: The order of the pages, in groups.
CONTENTS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Start", ("welcome", "install", "studio", "learning", "dashboard")),
    ("Learn, one step at a time", ("lesson-1", "lesson-2", "lesson-3", "lesson-4", "lesson-5", "lesson-6", "lesson-7", "lesson-8")),
    ("Guides", ("maths", "neuro", "canvas", "python", "neurons", "networks", "own-models", "dynamics", "recordings", "fitting", "trust", "accuracy", "brain", "connectomes", "engineering", "keeping", "extend", "elsewhere")),
    ("Reference", ("tools", "commands", "models", "file-formats", "data", "methods", "words")),
)


@dataclass
class Page:
    id: str
    group: str
    title: str
    lead: str
    html: str
    short: str = ""
    anchors: List[str] = field(default_factory=list)


def names() -> List[str]:
    return [name for _, some in CONTENTS for name in some]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


# -- the parts that the program writes ----------------------------------------------------------------


def _code(text: str, about: str = "", shell: bool = True, language: str = "") -> str:
    rows = []
    for row in text.rstrip("\n").split("\n"):
        code, mark, rest = row.partition("  #") if not row.lstrip().startswith("#") else ("", "#", row.lstrip()[1:])
        rows.append(escape(code) + (f'<span class="cm">{escape(mark + rest)}</span>' if mark else ""))
    try_it = f'<button class="copy try" data-try="{language}">Open in the Station</button>' if language in ("python", "neuro") else ""
    return (f'<div class="code"><div class="bar"><span>{escape(about)}</span>{try_it}<button class="copy"{" data-sh" if shell else ""}>Copy</button></div>'
            f'<pre><code>{chr(10).join(rows)}</code></pre></div>')


def _table(head: List[str], rows: List[List[str]], kind: str = "") -> str:
    """Cells are HTML already. ``kind="opts"`` puts the cells of a row under each other on a narrow screen."""
    top = "<tr>" + "".join(f"<th>{escape(h)}</th>" for h in head) + "</tr>" if any(head) else ""
    return f'<div class="scroll"><table class="{kind}">{top}{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</table></div>'


def _plain(text: str) -> str:
    """One line of help, with `names` as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text, quote=False))


def _help(text: str) -> str:
    out = []
    for part in re.split(r"\n\s*\n", (text or "").strip()):
        if part.lstrip(" ").startswith("\b"):
            lines = part.lstrip(" ")[1:].strip("\n").split("\n")
            out.append(_code("\n".join(re.sub(r"\s{2,}(?=\S)", "  # ", line.strip(), count=1) for line in lines), "Examples"))
        else:
            out.append(f"<p>{_plain(' '.join(part.split()))}</p>")
    return "".join(out)


def every_command() -> List[Tuple[str, List[Tuple[str, Any]]]]:
    """``(section, [(full name, command), ...])`` for everything a person can type."""
    import click

    from ..cli import SECTIONS, main

    ctx = click.Context(main, info_name="lab")

    def walk(name: str, command: Any) -> List[Tuple[str, Any]]:
        rows = [(name, command)]
        if isinstance(command, click.Group):
            for sub in command.list_commands(ctx):
                rows += walk(f"{name} {sub}", command.get_command(ctx, sub))
        return rows

    return [(title, [row for c in some if c in main.commands for row in walk(f"lab {c}", main.commands[c])]) for title, some in SECTIONS]


def _commands() -> str:
    import click

    out = []
    for section, rows in every_command():
        out.append(f'<h2 id="commands-{slug(section)}">{escape(section)}</h2>')
        for name, command in rows:
            usage = [p for p in command.params if isinstance(p, click.Argument)]
            words = " ".join((p.name or "").upper() + ("..." if p.nargs < 0 else "") if p.required else f"[{(p.name or '').upper()}{'...' if p.nargs < 0 else ''}]" for p in usage)
            if isinstance(command, click.Group):
                words = "[COMMAND]" if command.invoke_without_command else "COMMAND"
            options = []
            for p in command.params:
                if not isinstance(p, click.Option) or p.hidden or p.name == "help":
                    continue
                kind = "" if p.is_flag else f" {p.metavar}" if p.metavar else " " + ("|".join(p.type.choices) if isinstance(p.type, click.Choice) else
                                                                                     {"integer": "NUMBER", "float": "NUMBER"}.get(p.type.name.split(" ")[0], p.type.name.upper()))
                options.append([f"<code>{escape(', '.join(p.opts) + kind)}</code>", _plain(p.help or "")])
            head = f'<h3 id="commands-{slug(name[4:])}" data-title="{escape(name)}">{escape(name)} <span style="font-weight:400">{escape(words)}</span></h3>'
            out.append(f'<div class="cmd">{head}{_help(command.help or "")}{_table(["Option", "What it does"], options, "opts") if options else ""}</div>')
    return "".join(out)


def _tools() -> str:
    from ..core.toolbox import LEVELS, groups

    out = []
    titles = {name: read(name)[0] for name in names()}
    for group, tools in groups():
        out.append(f'<h2 id="tools-{slug(group)}">{escape(group)}</h2>')
        for t in tools:
            more = [LEVELS[t.level][0].upper() + LEVELS[t.level][1:]]
            if t.needs:
                more.append("uses open data: " + ", ".join(t.needs.split()))
            guide = f' Read more in <a href="#{t.guide}">{escape(titles[t.guide])}</a>.' if t.guide else ""
            out.append(f'<h3 id="tools-{t.id}">{escape(t.question)}</h3><p><strong>{escape(t.name)}{"" if t.name.endswith("?") else "."}</strong> {escape(t.about)} '
                       f'<span style="color:var(--soft)">({escape("; ".join(more))}.)</span>{guide}</p>{_code(chr(10).join(t.commands))}')
    return "".join(out)


def _models() -> str:
    from ..core import actions

    out = []
    for title, note, kinds in actions.shelves(actions.catalogue(None)):
        out.append(f'<h2 id="models-{slug(title)}">{escape(title)}</h2>' + (f"<p>{_plain(note[0].upper() + note[1:])}.</p>" if note else ""))
        for k in kinds:
            out.append(f'<h3 id="models-{slug(k.id)}" data-title="{escape(k.id)}: {escape(k.name)}">{escape(k.name)} <code>{escape(k.id)}</code></h3><p>{escape(k.summary)}</p>')
            if k.presets:
                out.append(_table(["Preset", "What it is"], [[f"<code>{escape(p.name)}</code>", escape(p.blurb)] for p in k.presets]))
            if k.params:
                out.append(_table(["Parameter", "Default", "Usual range", "Meaning"], [
                    [f"<code>{escape(p.name)}</code>", f"{p.default:g} {escape(p.unit)}", f"{p.low:g} to {p.high:g}", escape(p.help)] for p in k.params]))
            elif k.sort == "circuit":
                out.append(_table(["Change with -p", "Now"], [[f"<code>{escape(n)}</code>", f"{v:g}"] for n, v in list(k.numbers().items())]))
            if k.reference:
                out.append(f'<p style="color:var(--soft)">{escape(k.reference)}</p>')
    return "".join(out)


def _data() -> str:
    from ..engine.files.opendata import DATASETS

    out = []
    for d in DATASETS.values():
        out.append(f'<h3 id="data-{d.name}">{escape(d.title)} <code>{d.name}</code></h3><p>{escape(d.about)}</p>' + _table(["", ""], [
            ["Get it", f"<code>lab data get {d.name}</code>, {d.size / 1e6:.1f} MB"], ["Use it with", escape(d.use)],
            *([["Parts", ", ".join(f"<code>{d.name}/{name}</code>" for name, _ in d.parts)]] if d.parts else
              [["Parts", ", ".join(f"<code>{d.name}/{Path(f.name).stem}</code>" for f in d.files)]] if len(d.files) > 1 else []),
            ["Licence", escape(d.licence)], ["Cite", escape(d.cite)], ["Home", f'<a href="{escape(d.home)}">{escape(d.home)}</a>']]))
    return "".join(out)


def _practice() -> str:
    from ..engine.files.practice import PRACTICE

    return _table(["Recording", "What it is", "Try"], [[f"<code>practice/{name}</code>", escape(about), f"<code>{escape(command)}</code>"]
                                                       for name, (about, command, _) in PRACTICE.items()])


def _blocks() -> str:
    from ..flow import KINDS

    out = []
    for group in dict.fromkeys(k.group for k in KINDS.values()):
        rows = [k for k in KINDS.values() if k.group == group]
        out.append(f'<h3 id="blocks-{slug(group)}">{escape(group)}</h3>' + _table(["Block", "What it does"], [
            [f"<b>{escape(k.name)}</b><br><code>{escape(k.key)}</code>", escape(k.about) + (f"<br>{escape(k.more)}" if k.more else "")] for k in rows]))
    return "".join(out)


MADE: Dict[str, Callable[[], str]] = {"blocks": _blocks, "commands": _commands, "tools": _tools, "models": _models, "data": _data, "practice": _practice}


# -- Markdown to a page -------------------------------------------------------------------------------


def read(name: str) -> Tuple[str, str]:
    """The title and the text of a page."""
    text = (FOLDER / f"{name}.md").read_text(encoding="utf-8")
    first, _, rest = text.partition("\n")
    return first.lstrip("# ").strip(), rest.strip()


def _figure(name: str, caption: str) -> str:
    if not (FOLDER / "figures" / f"{name}.json").is_file():
        raise ValueError(f"There is no figure called {name}")
    return f'<figure data-fig="{escape(name)}"><figcaption>{_plain(caption)}</figcaption></figure>'


def _image(name: str, words: str, caption: str) -> str:
    data = base64.b64encode((FOLDER / "figures" / name).read_bytes()).decode()
    return f'<figure><img src="data:image/{Path(name).suffix[1:]};base64,{data}" alt="{escape(words)}"><figcaption>{_plain(caption)}</figcaption></figure>'


def _formula(text: str, words: str = "") -> str:
    """The page turns it into mathematics when it opens. Without JavaScript the plain formula stays."""
    return f'<div class="formula"><span data-m="{escape(text)}" data-block>{escape(text)}</span>{f"<p>{_plain(words)}</p>" if words else ""}</div>'


def _inline_maths(text: str) -> str:
    """$formulas$ in sentences, but never inside code."""
    parts = re.split(r"(^```.*?^```|`[^`\n]+`)", text, flags=re.M | re.S)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"\$([^$\n]+)\$", lambda m: f'<span data-m="{escape(m.group(1))}">{escape(m.group(1)).replace("*", "&#42;").replace("_", "&#95;")}</span>', parts[i])
    return "".join(parts)


def render_page(name: str, group: str) -> Page:
    from markdown_it import MarkdownIt

    title, text = read(name)
    kept: List[str] = []

    def keep(html: str) -> str:
        kept.append(html)
        return f"\n\nKEPT{len(kept) - 1}KEPT\n\n"

    def mark(m: Any) -> str:
        what, _, rest = m.group(1).partition(" ")
        rest = [part.strip() for part in rest.split(" | ")]
        if what == "figure":
            return keep(_figure(rest[0], rest[1] if len(rest) > 1 else ""))
        if what == "image":
            return keep(_image(*rest))
        if what == "formula":
            return keep(_formula(*rest))
        if what == "answer":
            return keep(f"<details><summary>{_plain(rest[0])}</summary>")
        if what == "end":
            return keep("</details>")
        return keep(MADE[what]())

    text = _inline_maths(re.sub(r"^\[\[(.+)\]\]$", mark, text, flags=re.M))
    md = MarkdownIt("commonmark").enable("table")
    page = Page(name, group, title, "", "")

    def fence(tokens: Any, i: int, *_: Any) -> str:
        kind, _, about = tokens[i].info.strip().partition(" ")
        return _code(tokens[i].content, about or {"sh": "In a terminal", "toml": "A model file", "neuro": "Neuro", "python": "Python"}.get(kind, ""), kind == "sh", kind)

    def heading(tokens: Any, i: int, *_: Any) -> str:
        words = tokens[i + 1].content.replace("`", "")
        anchor = f"{name}-{slug(words)}"
        page.anchors.append(anchor)
        tokens[i + 1].children[-1].meta["anchor"] = anchor
        return f'<{tokens[i].tag} id="{anchor}" data-title="{escape(words)}">'

    def heading_end(tokens: Any, i: int, *_: Any) -> str:
        return f'<a class="at" href="#{page.anchors[-1]}" aria-label="Link to this part">#</a></{tokens[i].tag}>\n'

    md.renderer.rules.update({"fence": fence, "heading_open": heading, "heading_close": heading_end,
                              "table_open": lambda *_: '<div class="scroll"><table>', "table_close": lambda *_: "</table></div>"})
    html = md.render(text)
    html = re.sub(r"<p>KEPT(\d+)KEPT</p>\n?", lambda m: kept[int(m.group(1))], html)
    page.anchors += re.findall(r'<h[23] id="([^"]+)"', "".join(kept))
    page.html = html
    page.lead = re.sub(r"<[^>]+>", "", html.partition("</p>")[0])
    page.short = title.partition(":")[2].strip() or title
    page.short = page.short[0].upper() + page.short[1:]
    return page


def pages() -> List[Page]:
    return [render_page(name, group) for group, some in CONTENTS for name in some]


def render_docs(csp: bool = True) -> str:
    """The whole documentation as one HTML page. ``csp=False`` leaves out the rule that forbids any network use."""
    from .look import dressed
    from .report import embed

    every = pages()
    nav, body = [], []
    for group, some in CONTENTS:
        nav.append(f"<h2>{escape(group)}</h2>" + "".join(f'<a href="#{p.id}">{escape(p.short if not p.id.startswith("lesson") else p.title)}</a>' for p in every if p.id in some))
    for k, p in enumerate(every):
        turn = []
        if k:
            turn.append(f'<a href="#{every[k - 1].id}"><small>Before</small>{escape(every[k - 1].title)}</a>')
        if k + 1 < len(every):
            turn.append(f'<a href="#{every[k + 1].id}"><small>Next</small>{escape(every[k + 1].title)}</a>')
        body.append(f'<article id="{p.id}"><h1>{escape(p.title)}</h1>\n{p.html}<div class="turn">{"".join(turn)}</div></article>')
    figures = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((FOLDER / "figures").glob("*.json"))}
    used = set(re.findall(r'data-fig="([^"]+)"', "".join(body)))
    page = dressed((HERE / "docs.html").read_text(encoding="utf-8"), maths=True)
    for old, new in (("__CSP__", CSP if csp else ""), ("__VERSION__", escape(__version__)), ("__FIRST__", every[0].id), ("__NAV__", "".join(nav)),
                     ("__PLOT__", (HERE / "plot.js").read_text(encoding="utf-8")), ("__PANELS__", (HERE / "panels.js").read_text(encoding="utf-8")),
                     ("__MATH__", (HERE.parent / "studio" / "static" / "core" / "math.js").read_text(encoding="utf-8").replace('"use strict";', "")),
                     ("__PAGES__", "\n".join(body)), ("__FIGURES__", embed({k: v for k, v in figures.items() if k in used}))):
        page = page.replace(old, new)
    return page


def place(text: str) -> str:
    """Where in the documentation to look for a word: a page, a command, a tool or a model."""
    word = " ".join(text.lower().replace("lab ", " ").split())
    if word in names():
        return word
    html = render_docs()
    for start in ("commands-", "tools-", "models-", "data-", "words-"):
        if f'id="{start}{slug(word)}"' in html:
            return start + slug(word)
    from ..engine.language.formula import closest

    raise ValueError(f"The documentation has no page called '{text}'.{closest(word, names())} There is: {', '.join(names())}")


def write_docs(path: Optional[Path] = None, start: str = "") -> Path:
    """Write the page where a browser can open it. It opens at ``start``, because file addresses often lose what follows a #."""
    from ..engine.files.opendata import folder

    path = Path(path) if path else folder().parent / "docs.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    page = render_docs()
    path.write_text(page.replace('<html lang="en">', f'<html lang="en" data-start="{escape(start)}">', 1) if start else page, encoding="utf-8")
    return path


def shell_examples() -> List[Tuple[str, str]]:
    """``(page, command)`` for every ``lab`` command that the written pages show."""
    out = []
    for name in names():
        for block in re.findall(r"^```sh[^\n]*\n(.*?)^```", read(name)[1], flags=re.M | re.S):
            for row in block.split("\n"):
                row = re.sub(r"\s+#.*$", "", row).strip()
                if row.startswith("lab"):
                    out.append((name, row))
    return out
