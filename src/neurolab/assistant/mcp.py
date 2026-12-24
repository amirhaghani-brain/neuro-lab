"""``lab mcp``: NeuroLab for AI assistants, over the Model Context Protocol.

An assistant that has to answer a question about a neuron tends to guess numbers
or to write a simulator on the spot. With this server it can run the real
engine, read the real recording, and get the checks along with the result.

Every tool is one ``lab`` command with ``--json``, so an assistant can do
nothing that you cannot repeat by hand. Messages are single lines of JSON on
standard input and output. The server speaks both the 2026 protocol, where every
request stands alone, and the older one that starts with a handshake.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, IO, List, Mapping, Optional

import click

from .. import __version__

MODERN = ("2026-07-28",)
CLASSIC = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META = "io.modelcontextprotocol/"
SERVER = {"name": "neurolab", "version": __version__}
CAN = {"tools": {"listChanged": False}}
INSTRUCTIONS = (
    "NeuroLab simulates neurons, networks and a whole brain, opens recordings, fits models to them and checks results. "
    "Call list_models first to learn the presets, parameters and units. Results come with checks: report a warning or a "
    "failure to the person instead of leaving it out. Simulations and fits are saved as runs, which the person can open "
    "with `lab show last --report`. The 'command' in a result repeats it exactly."
)


class BadRequest(Exception):
    def __init__(self, code: int, text: str, data: Any = None) -> None:
        super().__init__(text)
        self.code, self.data = code, data


def _object(properties: Dict[str, Any], required: tuple = ()) -> Dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def _text(about: str, **more: Any) -> Dict[str, Any]:
    return {"type": "string", "description": about, **more}


NUMBERS = {"type": "object", "additionalProperties": {"type": "number"}}
RESULT = "A saved run (its number, part of its name, or 'last'), or the path of a recording file."


def _simulate(a: Mapping[str, Any]) -> List[str]:
    out = ["sim", "--json"]
    for name, value in (a.get("params") or {}).items():
        out += ["-p", f"{name}={value!r}"]
    if a.get("sweep"):
        out += ["--sweep", a["sweep"]]
    for key, option in (("duration_ms", "--time"), ("seed", "--seed"), ("dt_ms", "--dt"), ("stimulus", "--stimulus"), ("noise", "--noise")):
        if a.get(key) is not None:
            out += [option, str(a[key])]
    for region in a.get("silence") or []:
        out += ["--silence", region]
    return [*out, "--check", "--", a["model"], a.get("preset") or ""]


def _fit(a: Mapping[str, Any]) -> List[str]:
    return ["fit", "--json", "--model", a.get("model") or "adex", "--neuron", str(a.get("neuron") or 0), "--", a["recording"]]


class Tool:
    def __init__(self, name: str, title: str, about: str, schema: Dict[str, Any], command: Callable[[Mapping[str, Any]], List[str]],
                 saves: bool = False) -> None:
        self.name, self.schema, self.command = name, schema, command
        self.card = {"name": name, "title": title, "description": about, "inputSchema": schema,
                     "annotations": {"readOnlyHint": not saves, "destructiveHint": False, "openWorldHint": False}}


TOOLS = {tool.name: tool for tool in (
    Tool("list_models", "List models", "What can be simulated: models with their presets, parameters, units and usual ranges. "
         "Name a model to get only that one.", _object({"model": _text("lif, izhikevich, adex, hh, network or brain.")}),
         lambda a: ["models", "--json", "--", *([a["model"]] if a.get("model") else [])]),
    Tool("simulate", "Simulate", "Simulate a neuron, a spiking network or a whole-brain model. Returns firing rates, patterns and "
         "other measurements, with checks that repeat the run on a finer time step. The run is saved.", _object({
             "model": _text("What to simulate.", enum=["lif", "izhikevich", "adex", "hh", "network", "brain"]),
             "preset": _text("A named starting point from list_models, such as chattering."),
             "params": {**NUMBERS, "description": "Parameters to change, in the units given by list_models."},
             "sweep": _text("Try many values of one parameter: I=100:500:9, or I=100,200,400. Single neurons only."),
             "duration_ms": {"type": "number", "exclusiveMinimum": 0, "description": "How long to simulate, in ms."},
             "dt_ms": {"type": "number", "exclusiveMinimum": 0, "description": "Time step in ms. Leave it out for a sensible one."},
             "seed": {"type": "integer", "description": "Starts the random numbers. The same seed gives the same result."},
             "stimulus": _text("Shape of the injected current.", enum=["step", "ramp", "pulses", "sine", "noise"]),
             "noise": {"type": "number", "minimum": 0, "description": "Random current, as its spread over 1 ms."},
             "silence": {"type": "array", "items": {"type": "string"}, "description": "Brain only: regions to switch off."},
         }, ("model",)), _simulate, saves=True),
    Tool("open_recording", "Open a recording", "Read an electrophysiology file (CSV, NumPy, MATLAB, ABF, NWB and other formats that Neo "
         "knows). Returns spikes, rates, patterns and data-quality checks, and says what it had to guess.",
         _object({"file": _text("Path of the file.")}, ("file",)), lambda a: ["open", "--json", "--", a["file"]]),
    Tool("fit_neuron", "Fit a neuron", "Find the model neuron that behaves like a recorded one. With voltage and current, part of the "
         "recording is kept back to test the fit, so the score is honest. Takes up to a minute. The fit is saved. The score judges spike times, not each "
         "value: run check_result on the fit before reporting a value as a measurement.",
         _object({"recording": _text(RESULT), "model": _text("adex by default.", enum=["adex", "lif", "izhikevich", "hh"]),
                  "neuron": {"type": "integer", "minimum": 0, "description": "Which neuron, counting from 0."}}, ("recording",)),
         _fit, saves=True),
    Tool("check_result", "Check a result", "Can this result be trusted? A simulation is repeated with a finer time step and other seeds. "
         "A recording is searched for clipping, mixed units, drift and too few spikes. A fit is put to a parameter "
         "recovery test, which tells which fitted values the recording pins down. That takes up to two minutes.",
         _object({"result": _text(RESULT)}, ("result",)), lambda a: ["check", "--json", "--", a["result"]]),
    Tool("list_runs", "List runs", "Saved runs, newest first.", _object({"search": _text("Only runs with this in their name.")}),
         lambda a: ["results", "--json", "--", *([a["search"]] if a.get("search") else [])]),
    Tool("show_run", "Show a run", "Everything known about a saved run: parameters, measurements, checks, versions and command.",
         _object({"run": _text("Its number, part of its name, or 'last'.")}, ("run",)), lambda a: ["show", "--json", "--", a["run"]]),
    Tool("compare", "Compare two results", "The same measurements for two runs or recordings, side by side, with how far they differ.",
         _object({"first": _text(RESULT), "second": _text(RESULT)}, ("first", "second")),
         lambda a: ["compare", "--json", "--", a["first"], a["second"]]),
)}
KINDS: Dict[str, Any] = {"string": str, "number": (int, float), "integer": int, "object": dict, "array": list}


def check_arguments(schema: Mapping[str, Any], given: Any) -> Dict[str, Any]:
    """Enough of JSON Schema for the tools above, with messages that help."""
    if not isinstance(given, dict):
        raise BadRequest(-32602, "arguments must be an object")
    for name in schema["required"]:
        if name not in given:
            raise BadRequest(-32602, f"missing argument '{name}'")
    for name, value in given.items():
        spec = schema["properties"].get(name)
        if spec is None:
            raise BadRequest(-32602, f"unknown argument '{name}'. Known: {', '.join(schema['properties'])}")
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, KINDS[spec["type"]]):
            raise BadRequest(-32602, f"'{name}' must be of type {spec['type']}")
        if "enum" in spec and value not in spec["enum"]:
            raise BadRequest(-32602, f"'{name}' must be one of: {', '.join(spec['enum'])}")
        inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
        wanted = KINDS[(spec.get("items") or spec.get("additionalProperties") or {"type": "string"})["type"]]
        if any(isinstance(v, bool) or not isinstance(v, wanted) for v in inside):
            raise BadRequest(-32602, f"'{name}' holds a value of the wrong type")
    return given


class Server:
    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace)

    def run(self, args: List[str]) -> Dict[str, Any]:
        """Run one ``lab`` command here, and return what it printed."""
        from ..cli import main

        printed = io.StringIO()
        try:
            # Standard output belongs to the protocol, so nothing else may reach it.
            with contextlib.redirect_stdout(printed):
                main.main(["-w", str(self.workspace), *args], prog_name="lab", standalone_mode=False)
        except click.ClickException as error:
            return {"content": [{"type": "text", "text": error.format_message()}], "isError": True}
        except Exception as error:  # noqa: BLE001 - one failed tool must not end the server
            return {"content": [{"type": "text", "text": f"NeuroLab failed: {type(error).__name__}: {error}"}], "isError": True}
        text = printed.getvalue().strip()
        try:
            value = json.loads(text)
        except ValueError:
            return {"content": [{"type": "text", "text": text}]}
        return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, separators=(",", ":"))}],
                "structuredContent": value if isinstance(value, dict) else {"items": value}}

    def call(self, params: Mapping[str, Any]) -> Dict[str, Any]:
        tool = TOOLS.get(str(params.get("name")))
        if tool is None:
            raise BadRequest(-32602, f"unknown tool '{params.get('name')}'. Known: {', '.join(TOOLS)}")
        return self.run(tool.command(check_arguments(tool.schema, params.get("arguments") or {})))

    def answer(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        version = meta.get(META + "protocolVersion")
        modern = version is not None or method == "server/discover"
        if modern:
            if version is None or not isinstance(meta.get(META + "clientCapabilities"), dict):
                raise BadRequest(-32602, f"_meta needs {META}protocolVersion and {META}clientCapabilities")
            if version not in MODERN:
                raise BadRequest(-32022, "unsupported protocol version", {"supported": list(MODERN), "requested": version})
        cached = {"ttlMs": 3_600_000, "cacheScope": "public"} if modern else {}
        if method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in CLASSIC else CLASSIC[0], "capabilities": CAN, "serverInfo": SERVER,
                    "instructions": INSTRUCTIONS}
        if method == "server/discover":
            result = {"supportedVersions": list(MODERN), "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS, **cached}
        elif method == "tools/list":
            result = {"tools": [tool.card for tool in TOOLS.values()], **cached}
        elif method == "tools/call":
            result = self.call(params)
        elif method == "ping":
            result = {}
        else:
            raise BadRequest(-32601, f"unknown method '{method}'")
        return {"resultType": "complete", **result, "_meta": {META + "serverInfo": SERVER}} if modern else result

    def handle(self, line: str) -> Optional[Dict[str, Any]]:
        """One message in, one out. Notifications get no answer."""
        try:
            message = json.loads(line)
        except ValueError:
            return _failure(None, -32700, "this is not JSON")
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            answered = isinstance(message, dict) and ("result" in message or "error" in message)
            return None if answered else _failure(None, -32600, "this is not a request")
        if "id" not in message:
            return None
        params = message.get("params") or {}
        try:
            if not isinstance(params, dict):
                raise BadRequest(-32602, "params must be an object")
            return {"jsonrpc": "2.0", "id": message["id"], "result": self.answer(message["method"], params)}
        except BadRequest as error:
            return _failure(message["id"], error.code, str(error), error.data)

    def serve(self, source: IO[str], target: IO[str]) -> None:
        for line in source:
            if line.strip():
                reply = self.handle(line)
                if reply is not None:
                    target.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
                    target.flush()


def _failure(identity: Any, code: int, text: str, data: Any = None) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": identity, "error": {"code": code, "message": text, **({"data": data} if data is not None else {})}}


def serve(workspace: Path) -> None:
    source = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
    target = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n")
    with contextlib.suppress(KeyboardInterrupt, BrokenPipeError):
        Server(workspace).serve(source, target)
