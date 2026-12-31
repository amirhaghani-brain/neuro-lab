"""The small web server behind the Studio. It answers this computer only, and only the window that `lab studio` opened.

The window can run commands and scripts, so nobody else may reach it. Four things
see to that. The server listens on 127.0.0.1, which other computers cannot
reach. Every request must carry a random key, which the first page keeps in a
cookie that scripts cannot read and other websites cannot send. Requests that
name another host are refused, which stops a website that points its own name at
this address. And whatever changes something must come from the Studio's own
page. Reports and other pages are shown in frames that cannot reach the Studio.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import traceback
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic, time
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .. import __version__
from ..core.package import WINDOWS
from ..core.packs import homes, trust, use
from ..core.workspace import _settings_file, ensure_workspace_dirs
from .exports import Exports, imported
from .flows import Canvases
from .jobs import Jobs
from .recordings import Recordings, shelf
from .shares import LARGEST as LARGEST_PACK
from .shares import Shares
from .wiring import Wiring

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
FONTS = HERE.parent / "views" / "fonts"
LARGEST_BODY = 4_000_000
LARGEST_UPLOAD = 2_000_000_000
OWN = {".py": "scripts", ".neuro": "models", ".toml": "models", ".flow": "flows"}
PAGE = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
        "frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
# A framed page may run its own scripts, but it is a stranger to the Studio: no cookie, no requests, no way to its parent.
FRAME = ("sandbox allow-scripts allow-downloads allow-popups; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; "
         "font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")


class Refused(Exception):
    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status, self.text = status, text


class Studio:
    """What the server knows: the workspace, the jobs, the programs that were read."""

    def __init__(self, workspace: Path, key: str = ""):
        self.workspace = Path(workspace).resolve()
        use(self.workspace)
        self.key = key or secrets.token_urlsafe(32)
        self.tickets: Dict[str, float] = {}
        self.jobs = Jobs(self.workspace)
        self.canvases = Canvases(self.workspace, self.jobs.scratch)
        self.wiring = Wiring(self.workspace)
        self.recordings = Recordings(self.workspace)
        self.shares = Shares(self.workspace, self.jobs.scratch)
        self.exports = Exports(self.workspace, self.run)
        self.live: Dict[str, str] = {}
        self.lock = threading.RLock()
        self.seen = monotonic()                            # when a page last asked for something

    def ticket(self) -> str:
        """A key that opens the window once, within two minutes. Other people on this computer can see how a browser
        was started, so what they see there must be worth nothing."""
        ticket = secrets.token_urlsafe(24)
        self.tickets[ticket] = time() + 120
        return ticket

    def lets_in(self, key: str) -> bool:
        if hmac.compare_digest(key.encode(), self.key.encode()):
            return True
        with self.lock:
            return self.tickets.pop(key, 0.0) > time()

    # -- files ---------------------------------------------------------------------------------------------

    def inside(self, name: str, *, folder: str = "") -> Path:
        """A path in the workspace. Anything that leads out of it is refused."""
        base = (self.workspace / folder).resolve() if folder else self.workspace
        path = (base / name).resolve()
        if path != base and base not in path.parents:
            raise Refused(HTTPStatus.FORBIDDEN, "That is outside the workspace.")
        return path

    def files(self) -> Dict[str, Any]:
        from ..engine.files.importer import list_recordings
        from ..engine.language.library import what_is

        def row(p: Path, **more: Any) -> Dict[str, Any]:
            stat = p.stat()
            return {"path": p.relative_to(self.workspace).as_posix(), "name": p.name, "size": stat.st_size, "time": stat.st_mtime, **more}

        def visible(p: Path) -> bool:
            if not p.is_relative_to(self.workspace):             # it came with a Python package
                return False
            parts = p.relative_to(self.workspace).parts
            return not any(x.startswith((".", "__")) or x in ("node_modules", "venv", "site-packages") for x in parts)

        scripts = [p for folder in (*(self.workspace / f for f in ("scripts", "analysis", "models")), *(h for f in ("tools", "blocks", "readers") for h in homes(self.workspace, f))) for p in folder.rglob("*.py")] if self.workspace.is_dir() else []
        scripts += list(self.workspace.glob("*.py"))
        packed = homes(self.workspace, "models")
        programs = [p for folder in (self.workspace / "scripts", *packed) for p in folder.rglob("*.neuro")] + list(self.workspace.glob("*.neuro"))
        models = [p for folder in packed for p in folder.rglob("*.toml")]
        flows = [p for folder in (*homes(self.workspace, "flows"), self.workspace / "models") for p in folder.rglob("*.flow")] + list(self.workspace.glob("*.flow"))
        out = {"scripts": [row(p) for p in sorted(set(scripts)) if visible(p)][:400], "programs": [row(p) for p in sorted(set(programs)) if visible(p)][:400],
               "models": [row(p, what=what_is(p)) for p in sorted(models) if visible(p)][:400], "flows": [row(p) for p in sorted(set(flows)) if visible(p)][:400]}
        try:
            out["recordings"] = [row(p) for p in list_recordings(self.workspace)][:400]
        except OSError:
            out["recordings"] = []
        return {**out, "data": shelf()}

    def read_file(self, name: str) -> Dict[str, Any]:
        path = self.inside(name)
        if path.suffix not in OWN or not path.is_file():
            raise Refused(HTTPStatus.NOT_FOUND, f"There is no script or model called {name}.")
        if path.stat().st_size > LARGEST_BODY:
            raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"{path.name} is too long to edit here.")
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"path": path.relative_to(self.workspace).as_posix(), "text": text, "stamp": _stamp(text)}

    def save_file(self, name: str, text: str, stamp: str) -> Dict[str, Any]:
        """Save a script or a model. A file that changed outside, or that was there before, is not overwritten in silence."""
        path = self.inside(name)
        if path.suffix not in OWN:
            raise Refused(HTTPStatus.BAD_REQUEST, "The Studio saves .neuro, .py, .toml and .flow files.")
        parts = path.relative_to(self.workspace).parts
        if any(p.startswith(".") for p in parts) or parts[0] in ("results", "data"):
            raise Refused(HTTPStatus.FORBIDDEN, "Scripts and models do not go there.")
        if path.exists():
            here = _stamp(path.read_text(encoding="utf-8", errors="replace"))
            if stamp != here:
                raise Refused(HTTPStatus.CONFLICT, f"{path.name} already exists." if not stamp else f"{path.name} was changed by another program.")
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
        fresh.write_text(text, encoding="utf-8")
        fresh.replace(path)
        if parts[0] in ("blocks", "readers"):                    # it was written here, so its Python may run when it is needed
            trust(path)
        return {"path": path.relative_to(self.workspace).as_posix(), "stamp": _stamp(text)}

    # -- programs ------------------------------------------------------------------------------------------

    def compile(self, text: str) -> Dict[str, Any]:
        """Read a program in Neuro, and make its neurons ready to run in the page."""
        from ..engine.language.neuro import NeuroError, compile_text

        try:
            program = compile_text(text, "Program", self.workspace / "models")
        except NeuroError as error:
            return {"error": {"line": error.line, "message": error.message, "part": error.part}}
        return {"program": self.ready(program.told())}

    def ready(self, told: Dict[str, Any]) -> Dict[str, Any]:
        """The program with its own kinds of neuron translated for the page, each as a small script."""
        from ..engine.language.custom import CustomModel, from_text
        from ..engine.translate.to_js import cell_script

        scripts = []
        told = {**told, "spec": {**told["spec"], "groups": {k: dict(g) for k, g in told["spec"]["groups"].items()}}}
        for name, source in (told["spec"].get("neurons") or {}).items():
            if not isinstance(source, str):
                continue
            mark = hashlib.sha256(source.encode()).hexdigest()[:20]
            with self.lock:
                if mark not in self.live:
                    model = from_text(source, Path(name).stem)
                    assert isinstance(model, CustomModel)
                    self.live[mark] = f"\"use strict\";(F=>{{NL.cells[{json.dumps('live:' + mark)}]={cell_script(name, None, model)};}})(NL.F);\n"
                    for old in list(self.live)[:-300]:
                        del self.live[old]
            scripts.append(f"/live/{mark}.js")
            for g in told["spec"]["groups"].values():
                if g["neuron"] == name:
                    g["model"] = "live:" + mark
        told["scripts"] = scripts
        told["spec"].pop("neurons", None)
        return told

    def model(self, name: str) -> Dict[str, Any]:
        from .models import one

        found = one(self.workspace, name)
        found["program"] = self.ready(found["program"])
        return found

    # -- runs ----------------------------------------------------------------------------------------------

    def runs(self) -> List[Dict[str, Any]]:
        from ..engine.runs import list_runs

        out = []
        for run in list_runs(self.workspace / "results"):
            i = run.info
            out.append({"id": run.folder.name, "title": run.title, "when": i.get("when", ""), "kind": i.get("kind", ""), "model": i.get("model", ""), "preset": i.get("preset", ""),
                        "duration": i.get("duration_ms"), "summary": _first(i.get("summary")), "command": i.get("command", ""), "numbers": _few(i.get("numbers") or {}),
                        "params": i.get("params") or {}, "seed": i.get("seed"), "source": i.get("source"), "picture": i.get("kind") in ("shape", "brain", "circuit", "network"), "data": run.holds_data,
                        "inputs": [str(q.get("path", "")) for q in i.get("inputs") or [] if isinstance(q, dict)],
                        "trust": sorted({str(c.get("status", "")) for c in i.get("checks") or [] if isinstance(c, dict)})})
        return out

    def run(self, id: str) -> Any:
        from ..engine.runs import find_run

        folder = self.inside(id, folder="results")
        if folder.parent != (self.workspace / "results").resolve() or not (folder / "run.json").is_file():
            raise Refused(HTTPStatus.NOT_FOUND, "There is no such run.")
        return find_run(self.workspace / "results", str(folder))

    def remove_run(self, id: str) -> Dict[str, Any]:
        """Set a run aside in results/.removed, from where it can come back."""
        run = self.run(id)
        aside = self.workspace / "results" / ".removed"
        aside.mkdir(exist_ok=True)
        target, k = aside / run.folder.name, 2
        while target.exists():
            target, k = aside / f"{run.folder.name}-{k}", k + 1
        run.folder.rename(target)
        return {"removed": target.name}

    def restore_run(self, name: str) -> Dict[str, Any]:
        source = self.inside(name, folder="results/.removed")
        target = self.workspace / "results" / source.name
        if not (source / "run.json").is_file() or target.exists():
            raise Refused(HTTPStatus.NOT_FOUND, "That run cannot be brought back.")
        source.rename(target)
        return {"id": target.name}

    def history(self, what: str, run: str, file: str) -> Dict[str, Any]:
        """How a result was made: told, or as a script, or that script kept in exports/."""
        from . import history

        try:
            return getattr(history, what)(self.workspace, run=run, file=file)
        except PermissionError as error:
            raise Refused(HTTPStatus.FORBIDDEN, str(error)) from None
        except LookupError as error:
            raise Refused(HTTPStatus.NOT_FOUND, str(error.args[0] if error.args else error)) from None

    def recording(self, name: str, begin: Optional[float], end: Optional[float], points: int) -> Dict[str, Any]:
        try:
            return self.recordings.piece(name, begin, end, points)
        except PermissionError as error:
            raise Refused(HTTPStatus.FORBIDDEN, str(error)) from None

    # -- the desk -------------------------------------------------------------------------------------------

    @property
    def memory(self) -> Path:
        return _settings_file().with_name("studio.json")

    def desk(self) -> Dict[str, Any]:
        try:
            found = json.loads(self.memory.read_text(encoding="utf-8"))
            return found if isinstance(found, dict) else {}
        except (OSError, ValueError):
            return {}

    def keep_desk(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            desk = {**self.desk(), **changes}
            text = json.dumps(desk, ensure_ascii=False)
            if len(text) > 2_000_000:
                raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "There is too much to remember.")
            self.memory.parent.mkdir(parents=True, exist_ok=True)
            fresh = self.memory.with_suffix(".part")
            fresh.write_text(text, encoding="utf-8")
            fresh.replace(self.memory)
        return {"kept": True}


def _sized(css: str) -> str:
    """Every text size follows the size that was chosen in the window (--t, 1 to 1.3). Large headings follow half as much."""
    css = re.sub(r"font-size:([\d.]+)px", r"font-size:calc(\1px*var(--t))", css)
    css = re.sub(r"font-size:(clamp\([^()]*\))", r"font-size:calc(\1*var(--th))", css)
    css = re.sub(r"(font:[\w ]*?)([\d.]+)px/([\d.]+)px", r"\1calc(\2px*var(--t))/calc(\3px*var(--t))", css)
    return re.sub(r"(font:[\w ]*?)([\d.]+)px(?=/)", r"\1calc(\2px*var(--t))", css)


def _stamp(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _whole(value: Any) -> Any:
    """Numbers that JSON does not have, such as "not a number", become null."""
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if isinstance(value, dict):
        return {str(k): _whole(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_whole(v) for v in value]
    return value


def _first(text: Any) -> str:
    return str((text or [""])[0] if isinstance(text, list) else text or "")


def _few(numbers: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in numbers.items() if isinstance(v, (int, float, str)) and not isinstance(v, bool)}


def split_command(text: str) -> List[str]:
    """The words after ``lab``. Only NeuroLab's own commands run here, never a shell."""
    from ..tui.bench import split_command as split

    try:
        words = split(text)
        if words[0] == "studio":
            raise ValueError("You are in it.")
    except ValueError as error:
        raise Refused(HTTPStatus.BAD_REQUEST, str(error)) from None
    return words


@lru_cache(maxsize=64)
def _shape(name: str, seed: int) -> bytes:
    """A grown neuron, for the picture."""
    from ..engine.neurons.morph import grow

    s = grow(name, seed)
    return json.dumps({"x": s.points.round(1).tolist(), "r": s.radius.round(2).tolist(), "up": s.parent.tolist(), "part": s.part.tolist(),
                       "path": s.path.round(1).tolist()}, separators=(",", ":")).encode()


@lru_cache(maxsize=1)
def _library() -> bytes:
    from ..engine.translate.to_js import library_script

    return library_script().encode()


@lru_cache(maxsize=1)
def _brain_head() -> bytes:
    from ..views.alone import brain_head

    return json.dumps(brain_head(), separators=(",", ":"), ensure_ascii=False).encode()


@lru_cache(maxsize=1)
def _brain_model() -> bytes:
    from ..views.alone import brain_model

    return json.dumps(brain_model(), separators=(",", ":"), ensure_ascii=False).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "NeuroLab"
    sys_version = ""
    studio: Studio

    def log_message(self, *_: Any) -> None:
        pass

    # -- who is asking ---------------------------------------------------------------------------------------

    @property
    def port(self) -> int:
        return int(self.server.server_address[1])

    def _guard(self, changes: bool) -> None:
        hosts = (f"127.0.0.1:{self.port}", f"localhost:{self.port}")
        if self.headers.get("Host", "") not in hosts:
            raise Refused(HTTPStatus.FORBIDDEN, "This address is not the Studio.")
        origin = self.headers.get("Origin")
        if origin is not None and origin not in tuple(f"http://{h}" for h in hosts):
            raise Refused(HTTPStatus.FORBIDDEN, "Only the Studio's own page may ask this.")
        site = self.headers.get("Sec-Fetch-Site")
        if site not in (None, "same-origin", "none"):
            raise Refused(HTTPStatus.FORBIDDEN, "Only the Studio's own page may ask this.")
        if changes and self.headers.get("X-NeuroLab") != "1":
            raise Refused(HTTPStatus.FORBIDDEN, "Only the Studio's own page may change something.")
        if not self._known():
            raise Refused(HTTPStatus.UNAUTHORIZED, "Open the Studio with: lab studio")

    def _known(self) -> bool:
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == f"neurolab_{self.port}" and hmac.compare_digest(value.encode(), self.studio.key.encode()):
                self.studio.seen = monotonic()
                return True
        return False

    # -- answering ---------------------------------------------------------------------------------------------

    def _send(self, body: bytes, kind: str = "application/json", status: int = 200, policy: str = "default-src 'none'; frame-ancestors 'none'",
              keep: bool = False, more: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        text = kind.startswith("text/") or kind.endswith(("json", "javascript"))
        self.send_header("Content-Type", kind + ("; charset=utf-8" if text else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=86400, immutable" if keep else "no-store")
        self.send_header("Content-Security-Policy", policy)
        for name, value in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"),
                            ("Cross-Origin-Opener-Policy", "same-origin"), *(more or {}).items()):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, value: Any, status: int = 200) -> None:
        self._send(json.dumps(_whole(value), ensure_ascii=False, separators=(",", ":"), default=str).encode(), status=status)

    def _refuse(self, error: Refused) -> None:
        self.close_connection = True
        if self.path.startswith("/api") or self.command == "POST":
            self._json({"error": error.text}, error.status)
        else:
            self._send(f"{error.text}\n".encode(), "text/plain", error.status)

    def do_GET(self) -> None:
        self._answer(self._get)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        self._answer(self._post)

    def _answer(self, work: Callable[[str, Dict[str, List[str]]], None]) -> None:
        url = urlsplit(self.path)
        try:
            work(unquote(url.path), parse_qs(url.query))
        except Refused as error:
            self._refuse(error)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, KeyError, LookupError, OSError) as error:
            text = error.args[0] if isinstance(error, KeyError) and error.args else error
            self._refuse(Refused(HTTPStatus.BAD_REQUEST, str(text)))
        except Exception as error:                                          # a mistake in NeuroLab: say so, and keep the window alive
            traceback.print_exc()
            self._refuse(Refused(HTTPStatus.INTERNAL_SERVER_ERROR, f"Something in NeuroLab went wrong here: {type(error).__name__}. The terminal shows where."))

    # -- reading -----------------------------------------------------------------------------------------------

    def _get(self, path: str, ask: Dict[str, List[str]]) -> None:
        if path == "/" and "key" in ask:
            if self.headers.get("Host", "") not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}") or not self.studio.lets_in(ask["key"][0]):
                raise Refused(HTTPStatus.UNAUTHORIZED, "This link is not valid any more. Open the Studio with: lab studio")
            where = "/#" + re.sub(r"[^\w/?:.=&%,-]", "", ask["at"][0]) if ask.get("at") else "/"
            self._send(b"", "text/plain", HTTPStatus.SEE_OTHER, more={"Location": where, "Set-Cookie": f"neurolab_{self.port}={self.studio.key}; HttpOnly; SameSite=Strict; Path=/"})
            return
        self._guard(False)
        studio, first = self.studio, (path.split("/") + [""])[1]
        if path == "/":
            self._send((STATIC / "index.html").read_bytes(), "text/html", policy=PAGE)
        elif first == "static":
            self._static(path)
        elif path == "/cells.js":
            self._send(_library(), "text/javascript")
        elif first == "live":
            body = studio.live.get(Path(path).stem)
            if body is None:
                raise Refused(HTTPStatus.NOT_FOUND, "This model is gone. Change the program once and it comes back.")
            self._send(body.encode(), "text/javascript", keep=True)
        elif first == "brain":
            self._brain(path)
        elif first == "shape":
            _, _, name, seed = path.split("/")
            self._send(_shape(name[:40], max(1, min(99, int(seed)))), keep=True)
        elif first == "docs":
            from ..views.docs import render_docs

            self._send(render_docs().encode(), "text/html", policy=FRAME)
        elif first == "run":
            self._run(path, ask)
        elif first == "job":
            self._job_file(path)
        elif first == "canvas":
            self._canvas_file(path, ask)
        elif first == "api":
            self._api(path[5:], ask)
        else:
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")

    def _static(self, path: str) -> None:
        name = path[len("/static/"):]
        base = FONTS if name.startswith("fonts/") else STATIC
        file = (base / name[len("fonts/"):] if base is FONTS else base / name).resolve()
        if base.resolve() not in file.parents or not file.is_file():
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")
        if name == "look.css":
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")
        kind = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        body = file.read_bytes()
        if file.name == "studio.css":
            from ..views.look import look

            body = (look("/static/fonts/") + "\n").encode() + body
        if file.suffix == ".css":
            body = _sized(body.decode()).encode()
        self._send(body, kind, keep=file.suffix == ".woff2")

    def _brain(self, path: str) -> None:
        from ..engine.brains.brain import DATA

        if path == "/brain/head.json":
            self._send(_brain_head())
        elif path == "/brain/model.json":
            self._send(_brain_model())
        elif path in ("/brain/mesh", "/brain/scan"):
            self._send((DATA / f"brain.{path.rsplit('/', 1)[1]}.gz").read_bytes(), "application/octet-stream", keep=True)
        else:
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")

    def _run(self, path: str, ask: Dict[str, List[str]]) -> None:
        parts = path.split("/")
        run = self.studio.run(parts[2])
        what = parts[3] if len(parts) > 3 else ""
        if what == "":
            from ..views.report import render_report

            self._send(render_report(run.load(), run.info, inside=True, theme=(ask.get("theme") or [""])[0]).encode(), "text/html", policy=FRAME)
        elif what in ("scene.json", "scene.bin", "scene.end"):
            from ..engine import stage

            head, frames, tail = stage.scene(run.load())
            if what == "scene.bin":
                begin = max(0, int((ask.get("from") or ["0"])[0]))
                self._send(frames[begin:begin + 8_000_000], "application/octet-stream")
            else:
                self._send(stage._text(head if what == "scene.json" else tail).encode())
        elif what == "thumb.svg":
            from ..views.thumb import thumbnail

            self._send(thumbnail(run.load()).encode(), "image/svg+xml")
        elif what in ("report.html", "recording.npz", "run.json"):
            file = run.folder / what
            if not file.is_file():
                raise Refused(HTTPStatus.NOT_FOUND, "This run has no such file.")
            self._send(file.read_bytes(), "application/octet-stream", more={"Content-Disposition": f'attachment; filename="{re.sub(r"[^A-Za-z0-9_.-]", "_", run.folder.name)}-{what}"'})
        else:
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")

    def _job(self, id: str) -> Any:
        job = self.studio.jobs.all.get(id)
        if job is None:
            raise Refused(HTTPStatus.NOT_FOUND, "This job is not remembered any more.")
        return job

    def _job_file(self, path: str) -> None:
        """Pages, figures and moving pictures that a job made."""
        _, _, id, what, *rest = path.split("/") + ["", ""]
        job = self._job(id)
        if what == "page":
            page = Path(job.pages[int(rest[0] or 0)])
            if page.suffix != ".html" or page.stat().st_size > 200_000_000:
                raise Refused(HTTPStatus.NOT_FOUND, "That is not a page.")
            self._send(page.read_bytes(), "text/html", policy=FRAME)
            return
        if not re.fullmatch(r"(\d{3}\.(json|bin|end)|figure-\d{3}\.png|charts\.jsonl)", what):
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")
        file = job.stage / what
        if not file.is_file():
            raise Refused(HTTPStatus.NOT_FOUND, "Not yet.")
        begin = int((parse_qs(urlsplit(self.path).query).get("from") or ["0"])[0])
        with open(file, "rb") as source:
            source.seek(max(0, begin))
            body = source.read(8_000_000)
        self._send(body, {"json": "application/json", "end": "application/json", "png": "image/png"}.get(file.suffix[1:], "application/octet-stream"))

    def _canvas_file(self, path: str, ask: Dict[str, List[str]]) -> None:
        """Moving pictures of a block, and its result as a table."""
        _, _, name, what, *_ = path.split("/") + ["", ""]
        canvas = self.studio.canvases.get(name)
        if what == "table.csv":
            block, out = (ask.get("block") or [""])[0], (ask.get("out") or [""])[0]
            text = canvas.ask(do="table", block=block, out=out)["text"]
            title = re.sub(r"[^A-Za-z0-9_.-]+", "-", (ask.get("title") or ["result"])[0]).strip("-")[:60] or "result"
            self._send(text.encode(), "text/csv", more={"Content-Disposition": f'attachment; filename="{title}.csv"'})
            return
        if not re.fullmatch(r"[\w-]+\.(json|bin|end)", what) or not (canvas.folder / what).is_file():
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")
        with open(canvas.folder / what, "rb") as source:
            source.seek(max(0, int((ask.get("from") or ["0"])[0])))
            self._send(source.read(8_000_000), "application/octet-stream" if what.endswith(".bin") else "application/json")

    def _api(self, what: str, ask: Dict[str, List[str]]) -> None:
        studio = self.studio
        if what == "state":
            from ..core.package import packed
            from .app import in_menu
            from .forms import all_tools, own_tools

            self._json({"packed": bool(packed()), "in_menu": in_menu(), "version": __version__, "workspace": str(studio.workspace), "name": studio.workspace.name, "at_once": studio.jobs.at_once, "tools": [*all_tools(), *own_tools(studio.workspace)],
                        "desk": studio.desk(), "python": sys.version.split()[0]})
        elif what == "files":
            self._json(studio.files())
        elif what == "tools":
            from .forms import all_tools, own_tools

            self._json({"tools": [*all_tools(), *own_tools(studio.workspace)]})
        elif what == "packs":
            self._json(studio.shares.shelf())
        elif what == "packs/text":
            self._json(studio.shares.text((ask.get("token") or [""])[0], (ask.get("file") or [""])[0]))
        elif what == "packs/file":
            path = studio.shares.file((ask.get("name") or [""])[0])
            self._send(path.read_bytes(), "application/zip", more={"Content-Disposition": f'attachment; filename="{re.sub(r"[^A-Za-z0-9_.-]", "_", path.name)}"'})
        elif what == "file":
            self._json(studio.read_file((ask.get("path") or [""])[0]))
        elif what == "runs":
            self._json({"runs": studio.runs()})
        elif what == "recording":
            begin, end = (float(ask[k][0]) if ask.get(k) else None for k in ("from", "till"))
            self._json(studio.recording((ask.get("path") or [""])[0], begin, end, int((ask.get("points") or ["1600"])[0])))
        elif what in ("history", "history/script"):
            self._json(studio.history("told" if what == "history" else "script", (ask.get("run") or [""])[0], (ask.get("file") or [""])[0]))
        elif what == "models":
            from .models import listing

            self._json({"models": listing(studio.workspace)})
        elif what == "model":
            self._json(studio.model((ask.get("name") or [""])[0]))
        elif what == "jobs":
            since = json.loads((ask.get("since") or ["{}"])[0])
            with studio.jobs.lock:
                rows = [j.told(int(since.get(j.id, 0))) for j in studio.jobs.all.values()]
            for row in rows:
                row["stage"] = _on_stage(studio.jobs.all.get(row["id"]))
            self._json({"jobs": rows})
        elif what == "digits":
            from ..flow.pictures import small_digits

            self._send(small_digits(), "application/json", keep=True)
        elif what == "form":
            from .forms import form

            self._json(form((ask.get("command") or [""])[0]))
        elif what == "kinds":
            from ..flow import Runner

            self._json({"kinds": Runner(studio.workspace).told(), "examples": _examples()})
        elif what == "flow":
            self._json(studio.canvases.get((ask.get("canvas") or [""])[0]).since(int((ask.get("since") or ["0"])[0])))
        elif what == "wiring/played":
            run = (ask.get("run") or [""])[0]
            self._send(studio.wiring.played(studio.run(run).load(), run), "application/octet-stream")
        elif what in ("wiring/picture", "wiring/card", "wiring/find"):
            self._send(getattr(studio.wiring, what[7:])(ask), "application/octet-stream")
        elif what in ("wiring/shelf", "wiring/one", "wiring/way"):
            self._json(studio.wiring.shelf() if what == "wiring/shelf" else getattr(studio.wiring, what[7:])(ask))
        elif what in ("flow/panels", "flow/scene"):
            self._json(studio.canvases.get((ask.get("canvas") or [""])[0]).ask(do=what[5:], block=(ask.get("block") or [""])[0]))
        else:
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")

    # -- changing ------------------------------------------------------------------------------------------------

    def _body(self, most: int = LARGEST_BODY) -> bytes:
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise Refused(HTTPStatus.BAD_REQUEST, "How long is it?") from None
        if not 0 <= size <= most:
            raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "That is too large.")
        return self.rfile.read(size)

    def _post(self, path: str, ask: Dict[str, List[str]]) -> None:
        self._guard(True)
        studio = self.studio
        if path == "/api/upload":
            self._upload((ask.get("name") or [""])[0])
            return
        if path == "/api/packs/look":
            place = studio.shares.place()
            self._take(place, LARGEST_PACK)
            self._json(studio.shares.arrived(place))
            return
        if path == "/api/ticket":                                   # NeuroLab was started a second time: it opens another window here
            self._json({"ticket": studio.ticket()})
            return
        if path == "/api/menu":
            from .app import add_to_menu

            self._json({"made": [str(p) for p in add_to_menu()]})
            return
        given = json.loads(self._body() or b"{}")
        if not isinstance(given, dict):
            raise Refused(HTTPStatus.BAD_REQUEST, "I cannot read that.")
        if path == "/api/neuro":
            self._json(studio.compile(str(given.get("text", ""))))
        elif path == "/api/command":
            job = studio.jobs.command(split_command(str(given.get("command", ""))), str(given.get("tag", ""))[:80])
            self._json(job.told())
        elif path == "/api/script":
            self._json(self._script(given).told())
        elif path == "/api/flow":
            self._json(studio.canvases.get(str(given.get("canvas", "")), make=True).run(given.get("flow"), bool(given.get("scripts"))))
        elif path == "/api/flow/stop":
            studio.canvases.get(str(given.get("canvas", ""))).stop()
            self._json({"stopped": True})
        elif path == "/api/flow/close":
            studio.canvases.close(str(given.get("canvas", "")) or "-")
            self._json({"closed": True})
        elif path == "/api/stop":
            self._json({"stopped": studio.jobs.stop(str(given.get("id", "")))})
        elif path == "/api/file":
            self._json(studio.save_file(str(given.get("path", "")), str(given.get("text", "")), str(given.get("stamp", ""))))
        elif path == "/api/export":
            self._json(studio.exports(given))
        elif path == "/api/import":
            self._json(imported(given))
        elif path == "/api/export/save":
            self._json(studio.exports.save(str(given.get("file", "")), str(given.get("text", ""))))
        elif path == "/api/history/keep":
            self._json(studio.history("keep", str(given.get("run", "")), str(given.get("file", ""))))
        elif path == "/api/packs":
            self._json(studio.shares.do(given))
        elif path == "/api/desk":
            self._json(studio.keep_desk(given))
        elif path == "/api/remove-run":
            self._json(studio.remove_run(str(given.get("id", ""))))
        elif path == "/api/restore-run":
            self._json(studio.restore_run(str(given.get("id", ""))))
        else:
            raise Refused(HTTPStatus.NOT_FOUND, "There is nothing here.")

    def _script(self, given: Dict[str, Any]) -> Any:
        """Run the text of the editor. It is kept beside the job, so that running never changes a file of yours."""
        from ..core.launcher import python_for
        from ..engine.owntools import is_tool

        studio, text = self.studio, str(given.get("text", ""))
        name = re.sub(r"[^\w.-]", "_", Path(str(given.get("name") or "script.py")).name)[:60]
        kind = ".neuro" if name.endswith(".neuro") else ".py"
        folder = studio.jobs.scratch / f"script-{secrets.token_hex(6)}"
        folder.mkdir()
        file = folder / (name if name.endswith(kind) else name + kind)
        file.write_text(text, encoding="utf-8")
        tag = str(given.get("tag", ""))[:80]
        if kind == ".neuro":
            job = studio.jobs.command(["sim", str(file), *(["--title", str(given["title"])[:80]] if given.get("title") else [])], tag)
            job.title = name
            return job
        if is_tool(file):                                           # it only says what it can do, so it is used once
            job = studio.jobs.command(["tool", str(file)], tag)
            job.title = name
            return job
        home = studio.workspace / "scripts" / "_"
        python = python_for(home, studio.workspace)
        return studio.jobs.script(file, name, tag, python if _has_numpy(python) else sys.executable)

    def _upload(self, name: str) -> None:
        """A recording that was dropped on the window. It goes to data/ and never replaces anything."""
        clean = re.sub(r"[^\w .()+-]", "_", Path(name).name).strip(". ")[:120]
        if not clean:
            raise Refused(HTTPStatus.BAD_REQUEST, "The file needs a name.")
        folder = self.studio.workspace / "data"
        folder.mkdir(parents=True, exist_ok=True)
        stem, dot, end = clean.rpartition(".")
        target, k = folder / clean, 2
        while target.exists():
            target, k = folder / (f"{stem}-{k}.{end}" if dot else f"{clean}-{k}"), k + 1
        self._take(target, LARGEST_UPLOAD)
        self._json({"path": target.relative_to(self.studio.workspace).as_posix()})

    def _take(self, target: Path, most: int) -> None:
        """Write what is sent into a file. Half a file never stays."""
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= most:
            raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "That file is empty or too large. Put it in the data folder yourself.")
        fresh = target.with_name(f".{secrets.token_hex(6)}.part")
        try:
            with open(fresh, "wb") as out:
                left = size
                while left > 0:
                    block = self.rfile.read(min(left, 1 << 20))
                    if not block:
                        raise Refused(HTTPStatus.BAD_REQUEST, "The file did not arrive in full.")
                    out.write(block)
                    left -= len(block)
            fresh.replace(target)
        finally:
            fresh.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def _examples() -> List[Dict[str, Any]]:
    """Flows to begin with, which come with NeuroLab."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE.parent / "data" / "flows").glob("*.flow"))]


@lru_cache(maxsize=8)
def _has_numpy(python: str) -> bool:
    import subprocess

    try:
        return subprocess.run([python, "-c", "import numpy"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _on_stage(job: Any) -> Dict[str, Any]:
    """Which pictures a job has made so far."""
    if job is None or job.stage is None or not job.stage.is_dir():
        return {}
    names = sorted(os.listdir(job.stage))
    tracks = [{"n": n[:3], "size": (job.stage / (n[:3] + ".bin")).stat().st_size, "done": n[:3] + ".end" in names} for n in names if n.endswith(".json")]
    charts = (job.stage / "charts.jsonl").stat().st_size if "charts.jsonl" in names else 0
    return {"tracks": tracks, "figures": [n for n in names if n.endswith(".png")], "charts": charts}


class _Server(ThreadingHTTPServer):
    allow_reuse_address = not WINDOWS                       # there it would let another program take the same port
    daemon_threads = True


def serve(workspace: Path, port: int = 0, key: str = "") -> Tuple[ThreadingHTTPServer, Studio]:
    """A server that is ready to run. Port 0 takes any free one."""
    ensure_workspace_dirs(workspace)
    studio = Studio(workspace, key)
    handler = type("StudioHandler", (Handler,), {"studio": studio})
    server = _Server(("127.0.0.1", port), handler)
    return server, studio


def address(server: ThreadingHTTPServer, studio: Studio, at: str = "", once: bool = False) -> str:
    """The link that opens the window. ONCE makes one that works a single time."""
    return f"http://127.0.0.1:{server.server_address[1]}/?key={studio.ticket() if once else studio.key}" + (f"&at={quote(at, safe='/?=&')}" if at else "")


def run_studio(workspace: Path, port: int = 0, browser: bool = True, at: str = "") -> None:
    """Start the server, open the window, and wait until somebody stops it."""
    import webbrowser

    server, studio = serve(workspace, port)
    link = address(server, studio, at)
    print(f"NeuroLab Studio is open for {workspace}")
    print(f"  {link}")
    print("This address works on this computer only. Press Ctrl C to stop.", flush=True)
    if browser:
        try:
            webbrowser.open(address(server, studio, at, once=True))
        except webbrowser.Error:
            print("No browser could be opened. Copy the address above into one.")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\nThe Studio has stopped.")
    finally:
        server.server_close()
        studio.canvases.close()
        studio.jobs.close()


__all__ = ["Studio", "address", "run_studio", "serve"]
