"""The server for AI assistants: the protocol, old and new, and the tools behind it."""

import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

from neurolab.assistant.mcp import META, MODERN, TOOLS, Server

NEW = {"_meta": {META + "protocolVersion": MODERN[0], META + "clientCapabilities": {}}}


def ask(server: Server, method: str, **params: Any) -> Dict[str, Any]:
    reply = server.handle(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
    assert reply is not None and reply["id"] == 1
    return reply


@pytest.fixture
def server(workspace: Path) -> Server:
    return Server(workspace)


def test_the_older_handshake(server: Server) -> None:
    hello = ask(server, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "x", "version": "1"})["result"]
    assert hello["protocolVersion"] == "2025-06-18" and hello["serverInfo"]["name"] == "neurolab"
    assert ask(server, "initialize", protocolVersion="1999-01-01")["result"]["protocolVersion"] == "2025-11-25"
    assert server.handle('{"jsonrpc":"2.0","method":"notifications/initialized"}') is None
    assert ask(server, "ping")["result"] == {}
    assert "ttlMs" not in ask(server, "tools/list")["result"]


def test_the_2026_protocol_without_a_handshake(server: Server) -> None:
    found = ask(server, "server/discover", **NEW)["result"]
    assert found["supportedVersions"] == list(MODERN) and found["resultType"] == "complete"
    listed = ask(server, "tools/list", **NEW)["result"]
    assert len(listed["tools"]) == len(TOOLS) and listed["cacheScope"] == "public"
    wrong = {"_meta": {**NEW["_meta"], META + "protocolVersion": "2031-01-01"}}
    assert ask(server, "tools/list", **wrong)["error"]["code"] == -32022
    assert ask(server, "server/discover")["error"]["code"] == -32602


def test_broken_messages_do_not_end_the_server(server: Server) -> None:
    replies = io.StringIO()
    server.serve(io.StringIO('nonsense\n[]\n\n{"jsonrpc":"2.0","id":7,"method":"nope"}\n{"jsonrpc":"2.0","id":8,"method":"ping"}\n'), replies)
    codes = [json.loads(line).get("error", {}).get("code") for line in replies.getvalue().splitlines()]
    assert codes == [-32700, -32600, -32601, None]


def test_an_assistant_can_simulate_and_see_the_checks(server: Server) -> None:
    result = ask(server, "tools/call", name="simulate", arguments={"model": "lif", "params": {"I": 300}, "duration_ms": 100})["result"]
    said = result["structuredContent"]
    assert said["numbers"]["neurons"][0]["spikes"] > 0 and {c["result"] for c in said["checks"]} == {"pass"}
    assert said["command"] == "lab sim lif -p I=300 --time 100"
    assert ask(server, "tools/call", name="list_runs", arguments={})["result"]["structuredContent"]["items"]


def test_mistakes_come_back_as_words(server: Server) -> None:
    result = ask(server, "tools/call", name="simulate", arguments={"model": "lif", "preset": "nope"})["result"]
    assert result["isError"] and "It has: " in result["content"][0]["text"]
    cat = ask(server, "tools/call", name="simulate", arguments={"model": "cat"})["result"]
    assert cat["isError"] and "izhikevich" in cat["content"][0]["text"]  # files of the person count too, so the list is open
    for arguments in ({}, {"model": "lif", "extra": 1}, {"model": "lif", "seed": True}, {"model": "lif", "params": {"I": "x"}}):
        assert ask(server, "tools/call", name="simulate", arguments=arguments)["error"]["code"] == -32602, arguments


def test_an_argument_cannot_become_an_option(server: Server, workspace: Path) -> None:
    result = ask(server, "tools/call", name="open_recording", arguments={"file": "--help"})["result"]
    assert result["isError"] and "--help" in result["content"][0]["text"]


def test_every_tool_builds_a_command_that_exists() -> None:
    from neurolab.cli import main

    full = {"model": "lif", "file": "f", "recording": "r", "result": "x", "run": "1", "first": "1", "second": "2", "params": {"I": 5}, "seed": 3, "duration_ms": 10,
            "against": "o", "between": "a,b", "area_mm2": 6, "fibre_um": 10, "regions": ["left thalamus"]}
    cases = []
    for tool in TOOLS.values():
        choices = [(k, v) for k, q in tool.schema["properties"].items() if k in ("tool", "analysis", "action") for v in q["enum"]]
        cases += [(tool, dict([c])) for c in choices] or [(tool, {})]
    for tool, choice in cases:
        given = {k: v for k, v in full.items() if k in tool.schema["properties"] and not (k == "against" and choice.get("analysis") != "rhythm")}
        args = tool.command({**given, **choice})
        command = main.commands[args[0]]
        while hasattr(command, "commands") and len(args) > 1 and args[1] in command.commands:
            args = args[1:]
            command = command.commands[args[0]]
        options = {o for p in command.params for o in getattr(p, "opts", [])}
        assert {a for a in args if a.startswith("--") and a != "--"} <= options, tool.name


def test_nothing_but_the_protocol_reaches_standard_output(workspace: Path) -> None:
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "simulate", "arguments": {"model": "hh", "duration_ms": 20}}}]
    done = subprocess.run([sys.executable, "-c", "from neurolab.cli import main; main()", "-w", str(workspace), "mcp"], text=True,
                          input="".join(json.dumps(line) + "\n" for line in lines), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert [json.loads(line)["id"] for line in done.stdout.splitlines()] == [1]
